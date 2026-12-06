"""앱 수락 검사(R6): 앱 모듈이 측정 도구와 같은 값을 내는지 본다.

앱 모듈은 --app 폴더를 sys.path에 넣어 읽고, 모델 경로는 그 폴더 기준의 절대 경로로 넘긴다.
검사마다 {"name", "ok", "value", "threshold", "n"}를 한 줄씩 찍고, 하나라도 실패면 1로 끝난다.

Usage:
    python -m evalkit.app_parity --app ../app [--checks image head head_unmasked detector gnn text]
"""
import argparse
import functools
import json
import random
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from cadset.manifest import ManifestIndex
from cadset.paths import data_root
from evalkit import onnx_detect, text_models
from evalkit.regions import RegionIndex, load_eval_image
from evalkit.retrieval import load_embeddings
from evalkit.runs import use_utf8_stdout

IMAGE_EMB = Path("eval/emb/openclip-vit-l-14__synth.npz")
HEAD_PREDS = Path("eval/preds/openclip-vit-l-14-linear__synth.jsonl")
GNN_EMB = Path("derived/gnn/gin-cat/std-s0/emb.npz")  # 앱에 넣은 구조 모델(gin-cat/std-s0)의 임베딩
SEED = 0
N_IMAGE = 50
N_DETECT = 20
COS_MIN = 0.999
PROB_DIFF = 1e-5
HEAD_TOP1 = 0.95
BOX_PX = 1.0
SCORE_DIFF = 1e-4
GNN_ATOL = 1e-6

QUERIES = [
    "회전하는 축을 받쳐 마찰을 줄이는 부품",
    "flange with six bolt holes",
    "스퍼 기어 모듈 2 잇수 40",
    "shaft with keyway and retaining ring groove",
    "SUS304 브래킷 두께 3mm",
]
DOCS = [
    text_models.P_EN,
    text_models.P_OTHER,
    "DRAWING NO. A-1234 MATERIAL S45C SCALE 1:2 TITLE PULLEY",
    "부품표 1 베어링 하우징 FC200 2 축 SCM440 3 커버 SS400",
    text_models.LONG,
]


def result(name: str, ok: bool, value, threshold, n: int) -> dict:
    return {"name": name, "ok": bool(ok), "value": value, "threshold": threshold, "n": int(n)}


def compare_cosine(name: str, app: np.ndarray, ref: np.ndarray, threshold: float = COS_MIN) -> dict:
    """행마다 코사인을 재서 최솟값이 threshold 이상인지"""
    a, b = np.asarray(app, dtype=np.float64), np.asarray(ref, dtype=np.float64)
    if a.shape != b.shape or len(a) == 0:
        return result(name, False, f"모양이 다름: {a.shape} != {b.shape}", threshold, len(b))
    cos = (a * b).sum(axis=1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
    value = float(np.min(cos))
    return result(name, value >= threshold, value, threshold, len(a))


# ─────────────────────────────────────────────
# 앱 모듈 (sys.path에 --app 폴더가 들어간 뒤에 부른다)
# ─────────────────────────────────────────────

def _settings():
    from config.settings import settings

    return settings


def _model_path(app: Path, setting: str) -> Path:
    return (app / setting).resolve()  # 설정의 ./models/…를 --app 기준으로


@functools.cache
def _index() -> ManifestIndex:
    return ManifestIndex.load()


@functools.cache
def _image_embedder():
    from core.embeddings import ImageEmbedder

    s = _settings()
    return ImageEmbedder(model_name=s.clip_model, pretrained=s.clip_pretrained)


def _classifier(app: Path, embedder=None):
    from core.classifier import DrawingClassifier

    s = _settings()
    return DrawingClassifier(model_path=_model_path(app, s.yolo_cls_model_path),
                             expected_sha256=s.yolo_cls_sha256, embedder=embedder)


# ─────────────────────────────────────────────
# 검사 여섯
# ─────────────────────────────────────────────

def check_image(app: Path) -> dict:
    """가린 합성 이미지 50장: 앱 ImageEmbedder 대 측정 도구가 뽑아 둔 임베딩"""
    index = _index()
    emb = load_embeddings(index.root / IMAGE_EMB)
    regions = RegionIndex.load(index.root)
    by_path = {p: i for i, p in enumerate(emb.paths)}
    paths = random.Random(SEED).sample(sorted(emb.paths), N_IMAGE)
    embedder = _image_embedder()
    got = []
    with tempfile.TemporaryDirectory() as tmp:
        for k, p in enumerate(paths):
            png = Path(tmp) / f"{k}.png"
            load_eval_image(index.require(p), index.root, regions).save(png)  # PNG는 손실이 없다
            got.append(embedder.embed_image(png))
    return compare_cosine("image", np.stack(got), emb.emb[[by_path[p] for p in paths]])


def check_head(app: Path) -> dict:
    """저장된 임베딩의 test 행: 앱 classify_embedding 대 측정 도구의 선형 헤드 예측"""
    index = _index()
    emb = load_embeddings(index.root / IMAGE_EMB)
    by_path = {p: i for i, p in enumerate(emb.paths)}
    clf = _classifier(app)
    lines = (index.root / HEAD_PREDS).read_text(encoding="utf-8").splitlines()
    preds = [json.loads(line) for line in lines if line.strip()]
    match, diff = 0, 0.0
    for pred in preds:
        v = np.asarray(emb.emb[by_path[pred["path"]]], dtype=np.float32)
        r = clf.classify_embedding(v / np.linalg.norm(v))  # 측정 도구(labeled_units)와 같은 float32 정규화
        probs = dict(r.top_k)
        match += r.category == pred["top"][0][0]
        diff = max([diff] + [abs(probs.get(c, 0.0) - q) for c, q in pred["top"]])
    n = len(preds)
    return result("head", n > 0 and match == n and diff <= PROB_DIFF,
                  {"top1_match": match, "max_prob_diff": diff},
                  {"top1_match": n, "max_prob_diff": PROB_DIFF}, n)


def check_head_unmasked(app: Path) -> dict:
    """합성 test 이미지를 가리지 않고: 앱 classify(이미지 경로)의 Top-1"""
    index = _index()
    rows = sorted(index.select(source="synth", split="test", labeled=True), key=lambda r: r.path)
    clf = _classifier(app, embedder=_image_embedder())
    correct = sum(clf.classify(index.abspath(r)).category == r.category for r in rows)
    value = correct / len(rows) if rows else 0.0
    return result("head_unmasked", bool(rows) and value >= HEAD_TOP1, value, HEAD_TOP1, len(rows))


def check_detector(app: Path) -> dict:
    """synth_layout test 20장: 앱 DrawingDetector 대 evalkit.onnx_detect, 같은 임계값"""
    from core.detector import DrawingDetector

    s = _settings()
    index = _index()
    onnx_path = _model_path(app, s.yolo_det_model_path)
    threshold = s.yolo_det_confidence_threshold
    app_det = DrawingDetector(model_path=onnx_path, confidence_threshold=threshold,
                              expected_sha256=s.yolo_det_sha256)
    ref_det = onnx_detect.load_detector(onnx_path)
    rows = sorted(index.select(source="synth_layout", split="test"), key=lambda r: r.path)
    rows = random.Random(SEED).sample(rows, min(N_DETECT, len(rows)))

    count_bad, class_bad, boxes, px, score = 0, 0, 0, 0.0, 0.0
    for row in rows:
        path = index.abspath(row)
        with Image.open(path) as im:
            ref = onnx_detect.detect(ref_det, [onnx_detect.to_rgb(im)], min_score=threshold)[0]
        got = app_det.detect(path).regions
        boxes += len(ref)
        if len(got) != len(ref):
            count_bad += 1
            continue
        for g, d in zip(got, ref):  # 둘 다 점수 내림차순
            x, y, w, h = d["bbox"]
            class_bad += g.class_name != d["category"]
            px = max(px, float(np.max(np.abs(np.subtract(g.bbox, [x, y, x + w, y + h])))))
            score = max(score, abs(g.confidence - d["score"]))
    value = {"count_mismatch": count_bad, "class_mismatch": class_bad, "max_coord_diff": px,
             "max_score_diff": score, "boxes": boxes}
    ok = bool(rows) and count_bad == 0 and class_bad == 0 and px <= BOX_PX and score <= SCORE_DIFF
    return result("detector", ok, value,
                  {"count_mismatch": 0, "class_mismatch": 0, "max_coord_diff": BOX_PX, "max_score_diff": SCORE_DIFF},
                  len(rows))


def check_gnn(app: Path) -> dict:
    """합성 DXF 전부: 앱 GNNEmbedder(CPU) 대 넣기로 한 폴더의 emb.npz"""
    from core.gnn import GNNEmbedder

    s = _settings()
    index = _index()
    emb = load_embeddings(index.root / GNN_EMB)
    embedder = GNNEmbedder(model_path=str(_model_path(app, s.gnn_model_path)), embedding_dim=s.gnn_embedding_dim,
                           device="cpu", k_neighbors=s.gnn_k_neighbors, expected_sha256=s.gnn_sha256)
    got, none = [], 0
    for p in emb.paths:
        v = embedder.embed_dxf(index.root / index.require(p).dxf_path)
        if v is None:
            none += 1
            v = np.full(emb.emb.shape[1], np.nan, dtype=np.float32)
        got.append(v)
    a, b = np.stack(got), np.asarray(emb.emb)
    ok = none == 0 and a.shape == b.shape and bool(np.allclose(a, b, atol=GNN_ATOL))
    value = {"max_abs_diff": float(np.nanmax(np.abs(a - b))) if a.shape == b.shape else None, "none": none}
    return result("gnn", ok, value, GNN_ATOL, len(emb.paths))


def check_text(app: Path) -> dict:
    """고정 문장 질의 5 + 문서 5: 앱 TextEmbedder 대 evalkit.text_models"""
    from core.embeddings import TextEmbedder

    s = _settings()
    keys = [k for k, spec in text_models.EMBEDDERS.items() if spec.repo == s.text_embedding_model]
    if not keys:
        return result("text", False, f"측정 도구 등록부에 없는 모델: {s.text_embedding_model}", COS_MIN, 0)
    ref = text_models.make_embedder(keys[0])
    app_emb = TextEmbedder(model_name=s.text_embedding_model, revision=s.text_embedding_revision)
    got = [app_emb.embed(q) for q in QUERIES] + [app_emb.embed_passage(d) for d in DOCS]
    want = np.concatenate([ref.embed_queries(QUERIES), ref.embed_passages(DOCS)])
    return compare_cosine("text", np.stack(got), want)


CHECKS = {
    "image": check_image,
    "head": check_head,
    "head_unmasked": check_head_unmasked,
    "detector": check_detector,
    "gnn": check_gnn,
    "text": check_text,
}


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="앱 모듈이 측정 도구와 같은 값을 내는지 본다(R6)")
    ap.add_argument("--app", type=Path, required=True, help="01_CAD/app 폴더")
    ap.add_argument("--checks", nargs="+", choices=list(CHECKS), default=list(CHECKS))
    args = ap.parse_args(argv)

    app = args.app.resolve()
    if str(app) not in sys.path:
        sys.path.insert(0, str(app))
    print(f"데이터 루트 {data_root()}, 앱 {app}", flush=True)
    results = []
    for name in args.checks:
        try:
            r = CHECKS[name](app)
        except Exception as e:  # 한 검사가 죽어도 나머지를 돌린다
            r = result(name, False, f"{type(e).__name__}: {e}", None, 0)
        results.append(r)
        print(json.dumps(r, ensure_ascii=False), flush=True)
    failed = [r["name"] for r in results if not r["ok"]]
    print(f"통과 {len(results) - len(failed)}/{len(results)}" + (f", 실패: {' '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
