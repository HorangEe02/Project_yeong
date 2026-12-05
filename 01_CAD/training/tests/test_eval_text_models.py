import re
import sys
import types
from pathlib import Path

import numpy as np
import pytest
import torch

from evalkit import text_models as tm
from evalkit.text_models import EMBEDDERS, RERANKERS, describe, make_embedder, make_reranker, spec_for

QWEN_Q = "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:"


def _unit(a):
    a = np.asarray(a, dtype=np.float64)
    return a / np.linalg.norm(a, axis=-1, keepdims=True)


@pytest.fixture
def fake_st(monkeypatch, tmp_path):
    """가짜 sentence_transformers. 진짜 모델도 허깅페이스 캐시도 읽지 않는다."""
    calls: dict = {"default_prompt_name": "query"}
    monkeypatch.setattr(tm, "local_dir", lambda key: tmp_path / key)

    class SentenceTransformer:
        def __init__(self, name, device=None):
            calls["st_name"], calls["st_device"] = name, device
            self.default_prompt_name = calls["default_prompt_name"]
            calls["model"] = self

        def encode(self, texts, **kw):
            calls.setdefault("encode", []).append((list(texts), kw))
            return np.ones((len(texts), 3), dtype=np.float64)

    class CrossEncoder:
        def __init__(self, name, max_length=None, device=None):
            calls["ce_name"], calls["ce_max_length"] = name, max_length

        def predict(self, pairs, activation_fct=None, batch_size=None, **kw):
            calls["predict"] = (list(pairs), {"activation_fct": activation_fct, "batch_size": batch_size})
            raw = np.full(len(pairs), calls.get("raw", 0.0), dtype=np.float32)
            if activation_fct is None:  # 라이브러리 기본 활성화
                return raw if calls.get("default") == "raw" else 1 / (1 + np.exp(-raw))
            return raw

    mod = types.ModuleType("sentence_transformers")
    mod.SentenceTransformer, mod.CrossEncoder = SentenceTransformer, CrossEncoder
    monkeypatch.setitem(sys.modules, "sentence_transformers", mod)
    return calls


def test_registry_keys():
    assert set(EMBEDDERS) == {"e5-small", "bge-m3", "arctic-l-v2", "qwen3-emb-0.6b"}
    assert set(RERANKERS) == {"ms-marco-minilm", "bge-reranker-v2-m3"}


def test_revisions_are_full_hashes():
    for s in [*EMBEDDERS.values(), *RERANKERS.values()]:
        assert re.fullmatch("[0-9a-f]{40}", s.revision), s.key


def test_registry_never_requests_pickle_weights():
    for s in [*EMBEDDERS.values(), *RERANKERS.values()]:
        for pat in s.files:
            assert not pat.endswith((".bin", ".pt", ".pkl", ".msgpack", ".h5")), (s.key, pat)
            assert pat.strip("*") != "", (s.key, pat)


def test_only_bge_m3_is_onnx():
    assert {k for k, s in EMBEDDERS.items() if s.backend == "onnx"} == {"bge-m3"}


def test_spec_for_unknown_key_lists_known():
    with pytest.raises(KeyError) as e:
        spec_for("nope")
    assert "e5-small" in str(e.value) and "bge-reranker-v2-m3" in str(e.value)


def test_describe():
    assert describe("e5-small") == "intfloat/multilingual-e5-small@614241f6"


@pytest.mark.parametrize("key,qs,ps", [
    ("e5-small", ["query: 축"], ["passage: T\nA"]),
    ("arctic-l-v2", ["query: 축"], ["T\nA"]),
    ("qwen3-emb-0.6b", [QWEN_Q + "축"], ["T\nA"]),
])
def test_prefixes(fake_st, key, qs, ps):
    e = make_embedder(key)
    e.embed_queries(["축"])
    e.embed_passages(["T\nA"])
    assert [t for t, _ in fake_st["encode"]] == [qs, ps]


def test_st_embedder_encode_args(fake_st):
    out = make_embedder("e5-small").embed_passages(["x"])
    assert fake_st["encode"][0][1] == {"normalize_embeddings": True, "batch_size": 32, "show_progress_bar": False}
    assert out.dtype == np.float32
    assert fake_st["model"].max_seq_length == 512


def test_st_embedder_loads_local_dir(fake_st, tmp_path):
    make_embedder("arctic-l-v2")
    assert fake_st["st_name"] == str(tmp_path / "arctic-l-v2")
    assert fake_st["st_device"] in ("cuda", "cpu")


def test_st_embedder_clears_default_prompt(fake_st):
    e = make_embedder("e5-small")
    assert fake_st["model"].default_prompt_name is None
    assert e.info["backend"] == "st"


# ---- onnx ----

class _Meta:
    def __init__(self, name, shape=None):
        self.name, self.shape = name, shape


@pytest.fixture
def fake_onnx(monkeypatch, tmp_path):
    """가짜 onnxruntime·tokenizers. outputs/inputs를 바꿔 가며 쓴다."""
    st: dict = {"sessions": [], "pad": None, "trunc": None}
    st["inputs"] = ["input_ids", "attention_mask"]
    st["outputs"] = {"last_hidden_state": (None, None, 1024)}
    st["data"] = {}
    st["lens"] = None
    monkeypatch.setattr(tm, "local_dir", lambda key: tmp_path / key)

    class Enc:
        def __init__(self, n, pad_to, tid):
            self.ids = [tid] * n + [1] * (pad_to - n)
            self.attention_mask = [1] * n + [0] * (pad_to - n)

    class Tokenizer:
        @classmethod
        def from_file(cls, path):
            st["tok_path"] = path
            return cls()

        def enable_truncation(self, **kw):
            st["trunc"] = kw

        def enable_padding(self, **kw):
            st["pad"] = kw

        def encode_batch(self, texts):
            lens = [len(t) for t in texts]
            return [Enc(n, max(lens), 7 + i) for i, n in enumerate(lens)]

    class InferenceSession:
        def __init__(self, path, providers=None):
            st["sess_path"], st["providers"] = path, providers
            st["sessions"].append(self)

        def get_inputs(self):
            return [_Meta(n) for n in st["inputs"]]

        def get_outputs(self):
            return [_Meta(n, s) for n, s in st["outputs"].items()]

        def run(self, names, feed):
            st.setdefault("runs", []).append((names, feed))
            n = len(feed["input_ids"])
            first = sum(len(r[1]["input_ids"]) for r in st["runs"][:-1])
            return [st["data"][names[0]](first, n)]

    ort = types.ModuleType("onnxruntime")
    ort.InferenceSession = InferenceSession
    tok = types.ModuleType("tokenizers")
    tok.Tokenizer = Tokenizer
    monkeypatch.setitem(sys.modules, "onnxruntime", ort)
    monkeypatch.setitem(sys.modules, "tokenizers", tok)
    return st


def _rows(first, n, width=1024):
    """행 번호(first부터)로 값이 정해지는 (n, width) 배열."""
    a = np.zeros((n, width), dtype=np.float32)
    for i in range(n):
        a[i, (first + i) % width] = 1.0
        a[i, 0] += 0.5
    return a


def test_onnx_embedder_uses_cls_and_normalizes(fake_onnx, tmp_path):
    hidden = np.random.default_rng(0).normal(size=(2, 4, 1024)).astype(np.float32)
    fake_onnx["data"]["last_hidden_state"] = lambda first, n: hidden[first:first + n]
    e = make_embedder("bge-m3")
    out = e.embed_passages(["ab", "abcd"])
    assert np.allclose(out, _unit(hidden[:, 0, :]), atol=1e-6)
    assert out.dtype == np.float32
    assert e.info == {"backend": "onnx", "device": "cpu", "output": "last_hidden_state"}
    assert fake_onnx["sess_path"] == str(tmp_path / "bge-m3" / "onnx" / "model.onnx")
    assert fake_onnx["providers"] == ["CPUExecutionProvider"]
    assert fake_onnx["tok_path"] == str(tmp_path / "bge-m3" / "tokenizer.json")
    assert fake_onnx["trunc"] == {"max_length": 512}
    assert fake_onnx["pad"] == {"pad_id": 1, "pad_token": "<pad>"}


@pytest.mark.parametrize("name", ["sentence_embedding", "dense_vecs"])
def test_onnx_embedder_prefers_sentence_output(fake_onnx, name):
    fake_onnx["outputs"] = {"last_hidden_state": (None, None, 1024), name: (None, 1024)}
    fake_onnx["data"][name] = lambda first, n: _rows(first, n)
    fake_onnx["data"]["last_hidden_state"] = lambda first, n: np.ones((n, 3, 1024), dtype=np.float32)
    e = make_embedder("bge-m3")
    out = e.embed_passages(["a", "b"])
    assert np.allclose(out, _unit(_rows(0, 2)), atol=1e-6)
    assert e.info["output"] == name
    assert fake_onnx["runs"][0][0] == [name]


def test_onnx_embedder_ignores_pooler_output(fake_onnx):
    fake_onnx["outputs"] = {"last_hidden_state": (None, None, 1024), "pooler_output": (None, 1024)}
    fake_onnx["data"]["last_hidden_state"] = lambda first, n: np.ones((n, 3, 1024), dtype=np.float32)
    e = make_embedder("bge-m3")
    assert e.info["output"] == "last_hidden_state"


def test_onnx_embedder_unknown_outputs_is_error(fake_onnx):
    fake_onnx["outputs"] = {"pooler_output": (None, 1024)}
    with pytest.raises(RuntimeError, match="pooler_output"):
        make_embedder("bge-m3")


def test_onnx_embedder_passes_attention_mask(fake_onnx):
    fake_onnx["data"]["last_hidden_state"] = lambda first, n: np.ones((n, 3, 1024), dtype=np.float32)
    make_embedder("bge-m3").embed_passages(["ab", "abcde"])
    feed = fake_onnx["runs"][0][1]
    assert feed["attention_mask"].dtype == np.int64 and feed["input_ids"].dtype == np.int64
    assert feed["attention_mask"].tolist() == [[1, 1, 0, 0, 0], [1, 1, 1, 1, 1]]


def test_onnx_embedder_feeds_only_declared_inputs(fake_onnx):
    fake_onnx["data"]["last_hidden_state"] = lambda first, n: np.ones((n, 3, 1024), dtype=np.float32)
    make_embedder("bge-m3").embed_passages(["ab"])
    assert set(fake_onnx["runs"][0][1]) == {"input_ids", "attention_mask"}
    fake_onnx["inputs"] = ["input_ids", "attention_mask", "token_type_ids"]
    make_embedder("bge-m3").embed_passages(["ab", "abc"])
    feed = fake_onnx["runs"][1][1]
    assert feed["token_type_ids"].dtype == np.int64 and not feed["token_type_ids"].any()
    assert feed["token_type_ids"].shape == feed["input_ids"].shape


def test_onnx_embedder_batches(fake_onnx):
    fake_onnx["outputs"] = {"sentence_embedding": (None, 1024)}
    fake_onnx["data"]["sentence_embedding"] = lambda first, n: _rows(first, n)
    out = make_embedder("bge-m3").embed_passages([f"t{i}" for i in range(40)])
    assert [len(r[1]["input_ids"]) for r in fake_onnx["runs"]] == [16, 16, 8]
    assert np.allclose(out, _unit(_rows(0, 40)), atol=1e-6)


# ---- 리랭커 ----

def test_reranker_applies_sigmoid_once(fake_st):
    out = make_reranker("ms-marco-minilm")("q", ["d1", "d2"])
    pairs, kw = fake_st["predict"]
    assert pairs == [("q", "d1"), ("q", "d2")]
    assert isinstance(kw["activation_fct"], torch.nn.Identity) and kw["batch_size"] == 32
    assert isinstance(out, np.ndarray) and out.dtype == np.float64 and out.tolist() == [0.5, 0.5]


def test_reranker_passes_max_length_and_local_dir(fake_st, tmp_path):
    make_reranker("bge-reranker-v2-m3")
    assert fake_st["ce_max_length"] == 512
    assert fake_st["ce_name"] == str(tmp_path / "bge-reranker-v2-m3")


# ---- 내려받기 ----

@pytest.fixture
def fake_hub(monkeypatch, tmp_path):
    calls: dict = {}

    def snapshot_download(repo_id, **kw):
        calls["repo"], calls["kw"] = repo_id, kw
        if calls.get("fail"):
            raise OSError("not cached")
        return str(tmp_path)

    mod = types.ModuleType("huggingface_hub")
    mod.snapshot_download = snapshot_download
    monkeypatch.setitem(sys.modules, "huggingface_hub", mod)
    return calls


def test_fetch_passes_revision_and_patterns(fake_hub, tmp_path):
    s = spec_for("bge-m3")
    assert tm.fetch("bge-m3") == tmp_path
    assert fake_hub["repo"] == s.repo
    assert fake_hub["kw"] == {"revision": s.revision, "allow_patterns": list(s.files),
                              "ignore_patterns": list(s.skip)}
    assert "token" not in fake_hub["kw"]


def test_local_dir_passes_local_files_only(fake_hub, tmp_path):
    assert tm.local_dir("e5-small") == tmp_path
    assert fake_hub["kw"]["local_files_only"] is True and "token" not in fake_hub["kw"]


def test_local_dir_missing_points_to_fetch(fake_hub):
    fake_hub["fail"] = True
    with pytest.raises(RuntimeError, match="--fetch bge-m3"):
        tm.local_dir("bge-m3")


# ---- check ----

class _FakeEmb:
    """질의=e0, 짝=e0 쪽, 무관=e2. LONG은 짝과 같은 벡터. skew면 배치에서만 첫 행이 달라진다."""

    def __init__(self, dim, skew=False):
        self.dim, self.skew = dim, skew
        self.info = {"backend": "onnx", "device": "cpu", "output": "sentence_embedding"}

    def _vec(self, t):
        v = np.zeros(self.dim, dtype=np.float32)
        if t.startswith("회전"):
            v[0] = 1.0
        elif t.startswith("A rolling"):
            v[0], v[1] = 0.8, 0.6
        else:
            v[2 % self.dim] = 1.0
        return v

    def embed_queries(self, texts):
        return np.stack([self._vec(t) for t in texts])

    def embed_passages(self, texts):
        out = np.stack([self._vec(t) for t in texts])
        if self.skew and len(texts) > 1:
            out[0, 2] += 0.3  # 짝 코사인은 무관보다 높게 남기고 단독과만 어긋나게 한다
        return out


def test_check_embedder_passes_on_sane_model(monkeypatch):
    monkeypatch.setattr(tm, "make_embedder", lambda key: _FakeEmb(1024))
    ok, msg = tm.check("bge-m3")
    assert ok and msg.startswith("bge-m3: ") and "dim 1024" in msg and "sentence_embedding" in msg


def test_check_embedder_fails_on_batch_mismatch(monkeypatch):
    monkeypatch.setattr(tm, "make_embedder", lambda key: _FakeEmb(1024, skew=True))
    ok, msg = tm.check("bge-m3")
    assert ok is False and "배치·단독" in msg


def test_check_embedder_fails_on_wrong_dim(monkeypatch):
    monkeypatch.setattr(tm, "make_embedder", lambda key: _FakeEmb(8))
    ok, msg = tm.check("bge-m3")
    assert ok is False and "dim 8" in msg


@pytest.mark.parametrize("default,word", [("raw", "기본값이 원점수"), ("sigmoid", "기본값이 시그모이드")])
def test_check_reranker_reports_default_activation(fake_st, default, word):
    fake_st["default"], fake_st["raw"] = default, 0.7
    ok, msg = tm.check("ms-marco-minilm")
    assert ok and word in msg and msg.startswith("ms-marco-minilm: ")


# ---- CLI ----

@pytest.mark.parametrize("argv", [[], ["--list", "--fetch", "e5-small"], ["--check", "a", "--fetch", "b"]])
def test_main_requires_exactly_one_mode(argv):
    with pytest.raises(SystemExit) as e:
        tm.main(argv)
    assert e.value.code == 2


def test_main_list_prints_every_key(capsys):
    assert tm.main(["--list"]) == 0
    out = capsys.readouterr().out
    for k in [*EMBEDDERS, *RERANKERS]:
        assert k in out


def test_main_fetch_prints_folder_and_bytes(monkeypatch, tmp_path, capsys):
    (tmp_path / "a.json").write_bytes(b"12345")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.txt").write_bytes(b"123")
    monkeypatch.setattr(tm, "fetch", lambda key: tmp_path)
    assert tm.main(["--fetch", "e5-small"]) == 0
    assert capsys.readouterr().out.strip() == f"e5-small: {tmp_path} 8 B"


def test_main_check_returns_1_on_failure(monkeypatch, capsys):
    monkeypatch.setattr(tm, "check", lambda key: (key != "bge-m3", f"{key}: x"))
    assert tm.main(["--check", "e5-small"]) == 0
    assert tm.main(["--check", "e5-small", "bge-m3"]) == 1
    assert "bge-m3: x" in capsys.readouterr().out
