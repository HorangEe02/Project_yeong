"""위치 사전분포 탐지 대조: 이미지를 보지 않고 학습 분할의 상자 위치만으로 예측한다. 새 합성 세트가 위치만 외워도 풀리는지 재는 기준선이다."""
import argparse
import json
import random
import sys
from pathlib import Path

from cadset.manifest import ManifestIndex
from evalkit.detection import Box, iou_xywh
from evalkit.regions import RegionIndex
from evalkit.runs import use_utf8_stdout

_Norm = tuple[float, float, float, float]
MERGE_IOU = 0.5  # 정답 하나에 TP는 하나뿐이라, 겹치는 예측은 오탐만 늘린다


def _train_boxes(index: ManifestIndex, regions: RegionIndex, source: str) -> dict[str, list[_Norm]]:
    """클래스별 정규화 상자. 학습 행은 매니페스트 path 순, 한 이미지 안에서는 라벨 파일 순서."""
    out: dict[str, list[_Norm]] = {}
    for path in sorted(r.path for r in index.select(source=source, split="train") if r.path in regions):
        w, h = regions.size(path)
        for name, (x, y, bw, bh) in regions.boxes(path):
            out.setdefault(name, []).append((x / w, y / h, bw / w, bh / h))
    return out


def prior_predictions(index: ManifestIndex, regions: RegionIndex, train_source: str, test_source: str, *,
                      per_class: int = 100, seed: int = 0) -> list[Box]:
    train = _train_boxes(index, regions, train_source)
    if not train:
        raise ValueError(f"no train-split region labels for source {train_source!r}")
    tests = sorted(r.path for r in index.select(source=test_source, split="test") if r.path in regions)
    if not tests:
        raise ValueError(f"no test images with region labels for source {test_source!r}")

    merged: list[tuple[str, _Norm, float]] = []
    for name, boxes in train.items():
        if len(boxes) > per_class:
            boxes = random.Random(f"{seed}|{name}").sample(boxes, per_class)
        scored = []
        for i, b in enumerate(boxes):
            others = [iou_xywh(b, o) for j, o in enumerate(boxes) if j != i]
            scored.append((b, min(sum(others) / len(others), 1.0) if others else 0.0))  # 부동소수 합이 1을 넘을 수 있다
        kept: list[tuple[_Norm, float]] = []
        for b, score in sorted(scored, key=lambda t: -t[1]):  # 안정 정렬: 동점은 뽑힌 순서
            if all(iou_xywh(b, k) < MERGE_IOU for k, _ in kept):
                kept.append((b, score))
        merged += [(name, b, score) for b, score in kept]

    preds = []
    for path in tests:
        w, h = regions.size(path)
        preds += [Box(path, name, (x * w, y * h, bw * w, bh * h), score) for name, (x, y, bw, bh), score in merged]
    return preds


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="위치 사전분포 탐지 대조 (이미지를 열지 않고 학습 분할의 상자 위치만 사용)")
    ap.add_argument("--train-source", required=True)
    ap.add_argument("--test-source", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--per-class", type=int, default=100)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)

    if args.out.exists() and not args.overwrite:
        print(f"이미 있음: {args.out} (덮어쓰려면 --overwrite)", file=sys.stderr)
        return 1
    index = ManifestIndex.load()
    try:
        preds = prior_predictions(index, RegionIndex.load(index.root), args.train_source, args.test_source,
                                  per_class=args.per_class)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps([{"file_name": p.file_name, "category": p.category, "bbox": list(p.bbox),
                                     "score": p.score} for p in preds], ensure_ascii=False), encoding="utf-8")
    print(f"{args.out}: 예측 {len(preds)}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
