"""텍스트 채널 모델 등록부: 임베더 넷과 리랭커 둘의 저장소·개정·접두어·받을 파일, 그리고 키로 만드는 함수."""
import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

MAX_TOKENS = 512
BATCH = 32
ONNX_BATCH = 16
# pickle 가중치(*.bin 등)는 받지 않는다. safetensors만
ST_FILES: tuple[str, ...] = ("*.json", "*.txt", "model.safetensors")
ST_SKIP: tuple[str, ...] = ("onnx/*", "openvino/*", ".eval_results/*")


@dataclass(frozen=True)
class EmbedderSpec:
    key: str
    repo: str
    revision: str            # 40자 커밋 해시
    backend: str             # "st" | "onnx"
    dim: int
    query_prefix: str
    passage_prefix: str
    files: tuple[str, ...]   # snapshot_download의 allow_patterns
    skip: tuple[str, ...]    # ignore_patterns


@dataclass(frozen=True)
class RerankerSpec:
    key: str
    repo: str
    revision: str
    files: tuple[str, ...]
    skip: tuple[str, ...]


EMBEDDERS: dict[str, EmbedderSpec] = {s.key: s for s in (
    EmbedderSpec("e5-small", "intfloat/multilingual-e5-small", "614241f622f53c4eeff9890bdc4f31cfecc418b3",
                 "st", 384, "query: ", "passage: ", ST_FILES, ST_SKIP),
    EmbedderSpec("bge-m3", "BAAI/bge-m3", "5617a9f61b028005a4858fdac845db406aefb181", "onnx", 1024, "", "",
                 ("onnx/model.onnx", "onnx/model.onnx_data", "onnx/Constant_7_attr__value", "tokenizer.json"), ()),
    EmbedderSpec("arctic-l-v2", "Snowflake/snowflake-arctic-embed-l-v2.0", "ac6544c8a46e00af67e330e85a9028c66b8cfd9a",
                 "st", 1024, "query: ", "", ST_FILES, ST_SKIP),
    # 모델 카드 형식: "Query:" 뒤에 공백 없이 질의가 붙는다
    EmbedderSpec("qwen3-emb-0.6b", "Qwen/Qwen3-Embedding-0.6B", "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3", "st", 1024,
                 "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:", "",
                 ST_FILES, ST_SKIP),
)}

RERANKERS: dict[str, RerankerSpec] = {s.key: s for s in (
    RerankerSpec("ms-marco-minilm", "cross-encoder/ms-marco-MiniLM-L6-v2", "233902d25c440f23af6f7d6e94d2946bac0bee0a",
                 ST_FILES, ST_SKIP),
    RerankerSpec("bge-reranker-v2-m3", "BAAI/bge-reranker-v2-m3", "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
                 ST_FILES, ST_SKIP),
)}

# check용 고정 문장
Q_KO = "회전하는 축을 받쳐 마찰을 줄이는 부품"
P_EN = "A rolling-element bearing supports a rotating shaft and reduces friction."
P_OTHER = "A recipe for baking apple pie with cinnamon and butter."
LONG = " ".join([P_EN] * 40)


def spec_for(key: str) -> EmbedderSpec | RerankerSpec:
    if key in EMBEDDERS:
        return EMBEDDERS[key]
    if key in RERANKERS:
        return RERANKERS[key]
    raise KeyError(f"{key}: 모르는 키. 아는 키: {sorted([*EMBEDDERS, *RERANKERS])}")


def describe(key: str) -> str:
    s = spec_for(key)
    return f"{s.repo}@{s.revision[:8]}"


def _download(key: str, **extra) -> Path:
    from huggingface_hub import snapshot_download

    s = spec_for(key)
    return Path(snapshot_download(s.repo, revision=s.revision, allow_patterns=list(s.files),
                                  ignore_patterns=list(s.skip), **extra))


def fetch(key: str) -> Path:
    return _download(key)


def local_dir(key: str) -> Path:
    try:
        return _download(key, local_files_only=True)
    except Exception as e:
        raise RuntimeError(f"{key}: 받은 파일이 없다. 먼저: python -m evalkit.text_models --fetch {key}") from e


def _device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def _l2(a: np.ndarray) -> np.ndarray:
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)


class _StEmbedder:
    def __init__(self, spec: EmbedderSpec) -> None:
        from sentence_transformers import SentenceTransformer

        self.spec = spec
        device = _device()
        self.model = SentenceTransformer(str(local_dir(spec.key)), device=device)
        self.model.max_seq_length = MAX_TOKENS
        # 저장소 설정에 기본 프롬프트가 있으면 라이브러리가 접두어를 한 번 더 붙인다. 접두어는 등록부 값만 쓴다
        self.model.default_prompt_name = None
        self.info = {"backend": "st", "device": device}

    def _encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.encode(texts, normalize_embeddings=True, batch_size=BATCH,
                                            show_progress_bar=False), dtype=np.float32)

    def embed_queries(self, texts: list[str]) -> np.ndarray:
        return self._encode([self.spec.query_prefix + t for t in texts])

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._encode([self.spec.passage_prefix + t for t in texts])


class _OnnxEmbedder:
    def __init__(self, spec: EmbedderSpec) -> None:
        from onnxruntime import InferenceSession
        from tokenizers import Tokenizer

        self.spec = spec
        d = local_dir(spec.key)
        self.tok = Tokenizer.from_file(str(d / "tokenizer.json"))
        self.tok.enable_truncation(max_length=MAX_TOKENS)
        self.tok.enable_padding(pad_id=1, pad_token="<pad>")
        self.sess = InferenceSession(str(d / "onnx" / "model.onnx"), providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.sess.get_inputs()}
        self.output, self.cls = self._pick_output()
        self.info = {"backend": "onnx", "device": "cpu", "output": self.output}

    def _pick_output(self) -> tuple[str, bool]:
        shapes = {o.name: o.shape for o in self.sess.get_outputs()}
        for name in ("sentence_embedding", "dense_vecs"):
            shp = shapes.get(name)
            if shp is not None and len(shp) == 2 and shp[-1] == self.spec.dim:
                return name, False
        # pooler_output 등은 폭이 맞아도 쓰지 않는다. 이 모델의 문장 벡터는 CLS이고 pooler 층은 그 용도로 학습되지 않았다
        for name in ("last_hidden_state", "token_embeddings"):
            if name in shapes:
                return name, True
        raise RuntimeError(f"{self.spec.key}: 쓸 출력이 없다. 세션 출력: {sorted(shapes)}")

    def _encode(self, texts: list[str]) -> np.ndarray:
        rows = []
        for i in range(0, len(texts), ONNX_BATCH):
            enc = self.tok.encode_batch(texts[i:i + ONNX_BATCH])
            feed = {"input_ids": np.array([e.ids for e in enc], dtype=np.int64),
                    "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64)}
            if "token_type_ids" in self.inputs:
                feed["token_type_ids"] = np.zeros_like(feed["input_ids"])
            out = np.asarray(self.sess.run([self.output], {k: v for k, v in feed.items() if k in self.inputs})[0])
            rows.append(out[:, 0, :] if self.cls else out)
        if not rows:
            return np.zeros((0, self.spec.dim), dtype=np.float32)
        return _l2(np.concatenate(rows).astype(np.float32))

    def embed_queries(self, texts: list[str]) -> np.ndarray:
        return self._encode([self.spec.query_prefix + t for t in texts])

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._encode([self.spec.passage_prefix + t for t in texts])


def make_embedder(key: str):
    s = spec_for(key)
    if not isinstance(s, EmbedderSpec):
        raise KeyError(f"{key}: 임베더가 아니다. 임베더 키: {sorted(EMBEDDERS)}")
    return _OnnxEmbedder(s) if s.backend == "onnx" else _StEmbedder(s)


def _load_cross_encoder(key: str):
    from sentence_transformers import CrossEncoder

    return CrossEncoder(str(local_dir(key)), max_length=MAX_TOKENS, device=_device())


def make_reranker(key: str) -> Callable[[str, list[str]], np.ndarray]:
    import torch

    if key not in RERANKERS:
        raise KeyError(f"{key}: 리랭커가 아니다. 리랭커 키: {sorted(RERANKERS)}")
    model = _load_cross_encoder(key)

    def rerank(query: str, docs: list[str]) -> np.ndarray:
        # 원점수를 받아 시그모이드를 여기서 한 번만 건다. 라이브러리 기본 활성화에 기대면 모델마다 다르다
        raw = model.predict([(query, d) for d in docs], activation_fct=torch.nn.Identity(), batch_size=BATCH)
        return 1 / (1 + np.exp(-np.asarray(raw, dtype=np.float64)))

    return rerank


def _cos(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def _check_embedder(spec: EmbedderSpec) -> tuple[bool, str]:
    e = make_embedder(spec.key)
    q = e.embed_queries([Q_KO])[0]
    ps = e.embed_passages([P_EN, LONG, P_OTHER])
    alone = e.embed_passages([P_EN])[0]
    dim_ok = q.shape == (spec.dim,) and ps.shape == (3, spec.dim)
    pair, other, same = _cos(q, ps[0]), _cos(q, ps[2]), _cos(ps[0], alone)
    out = e.info.get("output")
    desc = (f"{spec.key}: dim {q.shape[0]}, 짝 {pair:.3f} > 무관 {other:.3f}, 배치·단독 {same:.5f}, "
            f"{'출력 ' + out if out else '장치 ' + e.info['device']}")
    return dim_ok and pair > other and same >= 0.999, desc


def _check_reranker(spec: RerankerSpec) -> tuple[bool, str]:
    import torch

    model = _load_cross_encoder(spec.key)
    pairs = [(Q_KO, P_EN)]
    d = float(np.asarray(model.predict(pairs), dtype=np.float64)[0])
    r = float(np.asarray(model.predict(pairs, activation_fct=torch.nn.Identity()), dtype=np.float64)[0])
    s = float(make_reranker(spec.key)(Q_KO, [P_EN])[0])
    sig = 1 / (1 + np.exp(-r))
    if abs(d - r) < 1e-5:
        kind = "기본값이 원점수"
    elif abs(d - sig) < 1e-5:
        kind = "기본값이 시그모이드"
    else:
        kind = "기본값을 알 수 없음"
    ok = abs(s - sig) < 1e-5 and kind != "기본값을 알 수 없음"
    return ok, f"{spec.key}: 원점수 {r:.4f}, 우리 값 {s:.4f}, {kind}"


def check(key: str) -> tuple[bool, str]:
    s = spec_for(key)
    return _check_embedder(s) if isinstance(s, EmbedderSpec) else _check_reranker(s)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evalkit.text_models", description=__doc__)
    ap.add_argument("--list", action="store_true", help="키, 저장소@개정, 종류를 한 줄씩")
    ap.add_argument("--fetch", nargs="+", metavar="KEY", help="받고 폴더와 바이트 합계를 찍는다")
    ap.add_argument("--check", nargs="+", metavar="KEY", help="진짜 모델을 읽어 점검한다. 하나라도 실패면 1")
    args = ap.parse_args(argv)
    if sum([args.list, bool(args.fetch), bool(args.check)]) != 1:
        ap.error("--list, --fetch, --check 중 하나만 고른다")
    if args.list:
        for k in [*EMBEDDERS, *RERANKERS]:
            print(f"{k}\t{describe(k)}\t{'임베더' if k in EMBEDDERS else '리랭커'}")
        return 0
    if args.fetch:
        for k in args.fetch:
            p = fetch(k)
            print(f"{k}: {p} {sum(f.stat().st_size for f in p.rglob('*') if f.is_file())} B")
        return 0
    results = [check(k) for k in args.check]
    for _, msg in results:
        print(msg)
    return 0 if all(ok for ok, _ in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
