"""탐지기 입력 전처리와 출력 상자 변환, ONNX Runtime 예측. 학습(torch)과 ONNX 추론이 같은 함수를 쓰도록 torch와 transformers를 import하지 않는다."""
import argparse
import hashlib
import json
import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from cadset.manifest import ManifestIndex, ManifestRow
from evalkit.regions import RegionIndex
from evalkit.runs import use_utf8_stdout

INPUT_SIZE = 640
_MODES = frozenset({"L", "LA", "RGB", "RGBA", "P", "1"})


def to_rgb(img: Image.Image) -> Image.Image:
    """투명도가 있으면 흰 바탕에 합성해 RGB로 바꾼다. 지원하지 않는 모드는 ValueError."""
    if img.mode not in _MODES:
        raise ValueError(f"지원하지 않는 이미지 모드: {img.mode}")
    if img.mode in ("LA", "RGBA", "P"):  # P는 투명색을 가질 수 있다
        rgba = img.convert("RGBA")
        img = Image.alpha_composite(Image.new("RGBA", rgba.size, (255, 255, 255, 255)), rgba)
    return img.convert("RGB")


def preprocess_image(img: Image.Image, size: int = INPUT_SIZE) -> np.ndarray:
    """(3, size, size) float32, RGB, 0~1. 비율을 지키지 않고 늘려 맞춘다. 평균·표준편차 정규화는 없다."""
    rgb = to_rgb(img).resize((size, size), Image.BILINEAR)
    return np.ascontiguousarray((np.asarray(rgb, dtype=np.float32) / 255.0).transpose(2, 0, 1))


def to_detections(labels: np.ndarray, boxes_xyxy: np.ndarray, scores: np.ndarray, size: tuple[int, int],
                  classes: tuple[str, ...], *, min_score: float = 0.001, max_det: int = 100) -> list[dict]:
    """한 이미지분. 상자는 이미지 안으로 자르고, 빈 상자와 min_score 미만은 버리고, 점수 내림차순으로 max_det개."""
    w, h = size
    b = np.asarray(boxes_xyxy, dtype=np.float64).reshape(-1, 4)
    x1, x2 = np.clip(b[:, 0], 0, w), np.clip(b[:, 2], 0, w)
    y1, y2 = np.clip(b[:, 1], 0, h), np.clip(b[:, 3], 0, h)
    s = np.clip(np.asarray(scores, dtype=np.float64).reshape(-1), 0.0, 1.0)
    keep = np.flatnonzero((x2 - x1 > 0) & (y2 - y1 > 0) & (s >= min_score))  # NaN은 비교가 거짓이라 빠진다
    keep = keep[np.argsort(-s[keep], kind="stable")][:max_det]
    return [{"category": classes[int(labels[i])], "bbox": [float(x1[i]), float(y1[i]), float(x2[i] - x1[i]), float(y2[i] - y1[i])],
             "score": float(s[i])} for i in keep]


@dataclass(frozen=True)
class OnnxDetector:
    session: object            # onnxruntime.InferenceSession
    classes: tuple[str, ...]
    input_size: int


def load_detector(onnx_path: Path, providers: list[str] | None = None) -> OnnxDetector:
    """곁 파일 detector.json을 읽고 onnx_sha256이 파일과 맞는지 본다."""
    import onnxruntime

    onnx_path = Path(onnx_path)
    sidecar = onnx_path.with_name("detector.json")
    if not sidecar.is_file():
        raise FileNotFoundError(f"곁 파일이 없음: {sidecar}")
    meta = json.loads(sidecar.read_text(encoding="utf-8"))
    digest = hashlib.sha256(onnx_path.read_bytes()).hexdigest()
    if digest != meta["onnx_sha256"]:
        raise ValueError(f"{onnx_path.name}: sha256 {digest}가 곁 파일의 {meta['onnx_sha256']}와 다름")
    session = onnxruntime.InferenceSession(str(onnx_path), providers=providers or ["CPUExecutionProvider"])
    return OnnxDetector(session, tuple(meta["classes"]), int(meta["input_size"][0]))


def detect(det: OnnxDetector, images: list[Image.Image], *, min_score: float = 0.001, max_det: int = 100
           ) -> list[list[dict]]:
    """이미지 묶음을 한 번에 돌린다. 이미지마다 [{"category", "bbox": [x, y, w, h], "score"}]."""
    if not images:
        return []
    feed = {"images": np.stack([preprocess_image(im, det.input_size) for im in images]),
            "orig_target_sizes": np.array([im.size for im in images], dtype=np.int64)}
    labels, boxes, scores = det.session.run(["labels", "boxes", "scores"], feed)
    return [to_detections(labels[k], boxes[k], scores[k], im.size, det.classes, min_score=min_score, max_det=max_det)
            for k, im in enumerate(images)]


def _open(index: ManifestIndex, row: ManifestRow) -> Image.Image:
    with Image.open(index.root / row.path) as im:
        return to_rgb(im)


def _targets(index: ManifestIndex, source: str, split: str) -> list[ManifestRow]:
    """평가기의 대상과 같다: 그 출처·분할에서 영역 라벨이 있는 행."""
    regions = RegionIndex.load(index.root)
    rows = sorted((r for r in index.select(source=source, split=split) if r.path in regions), key=lambda r: r.path)
    if not rows:
        raise ValueError(f"no {split} images with region labels for source {source!r}")
    return rows


def _predict_rows(index: ManifestIndex, rows: list[ManifestRow], det: OnnxDetector, batch_size: int,
                  min_score: float, max_det: int) -> list[list[dict]]:
    out = []
    for i in range(0, len(rows), batch_size):
        out += detect(det, [_open(index, r) for r in rows[i:i + batch_size]], min_score=min_score, max_det=max_det)
    return out


def predict_source(index, source: str, det: OnnxDetector, *, split: str = "test", batch_size: int = 8,
                   min_score: float = 0.001, max_det: int = 100) -> list[dict]:
    rows = _targets(index, source, split)
    results = _predict_rows(index, rows, det, batch_size, min_score, max_det)
    return [{"file_name": r.path, **d} for r, dets in zip(rows, results) for d in dets]


def annotate(img: Image.Image, dets: list[dict], threshold: float) -> Image.Image:
    """점수가 threshold 이상인 상자와 '클래스 점수'를 그린 RGB 사본."""
    out = to_rgb(img)  # convert는 같은 모드여도 사본을 돌려준다
    draw = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=max(12, round(max(out.size) / 80)))  # 기본 비트맵 글꼴은 큰 도면에서 읽히지 않는다
    for d in dets:
        if d["score"] >= threshold:
            x, y, w, h = d["bbox"]
            draw.rectangle([x, y, x + w, y + h], outline=(230, 0, 0), width=max(2, round(max(out.size) / 400)))
            draw.text((x + 3, y + 3), f"{d['category']} {d['score']:.2f}", fill=(230, 0, 0), font=font)
    return out


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="ONNX 탐지기로 한 출처를 예측하거나 상자를 그린 이미지를 쓴다")
    ap.add_argument("--onnx", type=Path, required=True)
    ap.add_argument("--source", required=True)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="예측 JSON (평가기 입력 형식)")
    mode.add_argument("--draw", type=Path, help="상자를 그린 PNG를 쓸 폴더 (영역 라벨이 없는 출처도 된다)")
    ap.add_argument("--split", default="test")
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--min-score", type=float, default=0.001)
    ap.add_argument("--max-det", type=int, default=100)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--threshold", type=float, default=0.5)
    args = ap.parse_args(argv)

    if args.out is not None and args.out.exists() and not args.overwrite:
        print(f"이미 있음: {args.out} (덮어쓰려면 --overwrite)", file=sys.stderr)
        return 1
    index = ManifestIndex.load()
    det = load_detector(args.onnx)
    t0 = time.perf_counter()
    if args.out is not None:
        try:
            rows = _targets(index, args.source, args.split)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 1
        results = _predict_rows(index, rows, det, args.batch_size, args.min_score, args.max_det)
        preds = [{"file_name": r.path, **d} for r, dets in zip(rows, results) for d in dets]
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(preds, ensure_ascii=False), encoding="utf-8")
        print(f"{args.out}: 예측 {len(preds)}개")
    else:
        rows = sorted(index.select(source=args.source), key=lambda r: r.path)
        if not rows:
            print(f"no images for source {args.source!r}", file=sys.stderr)
            return 1
        rows = random.Random(args.seed).sample(rows, min(args.n, len(rows)))
        results = _predict_rows(index, rows, det, args.batch_size, args.min_score, args.max_det)
        args.draw.mkdir(parents=True, exist_ok=True)
        for r, dets in zip(rows, results):
            annotate(_open(index, r), dets, args.threshold).save(args.draw / Path(r.path.replace("/", "__")).with_suffix(".png"))
        print(f"{args.draw}: 그림 {len(rows)}장 (임계값 {args.threshold})")
    s = time.perf_counter() - t0
    print(f"{len(rows)}장, 총 {s:.1f}초, 장당 {s / len(rows) * 1000:.0f}ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
