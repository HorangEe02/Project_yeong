"""탐지 예측 평가: 합성 도면의 영역 라벨을 정답으로 AP50 / mAP50을 구한다."""
import argparse
import datetime
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from cadset.manifest import ManifestError, ManifestIndex
from evalkit.regions import RegionIndex
from evalkit.runs import RUNS_DIR, RunRecord, save_run, subset_digest, use_utf8_stdout

IOU_THRESHOLD = 0.5


@dataclass(frozen=True)
class Box:
    file_name: str                            # 매니페스트 path
    category: str                             # 영역 클래스 이름
    bbox: tuple[float, float, float, float]   # x, y, w, h (원본 이미지 픽셀)
    score: float = 1.0


def iou_xywh(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    iw = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    ih = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    inter = max(iw, 0.0) * max(ih, 0.0)
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def load_det_predictions(path: Path) -> list[Box]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a JSON list of predictions")
    boxes = []
    for n, rec in enumerate(data):
        try:
            bbox = rec["bbox"]
            if len(bbox) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in bbox):
                raise ValueError("bbox must be four numbers")
            boxes.append(Box(str(rec["file_name"]), str(rec["category"]), tuple(float(v) for v in bbox),
                             float(rec["score"])))
        except (ValueError, KeyError, TypeError) as e:
            raise ValueError(f"{path}: entry {n} is not a valid prediction: {e!r}") from None
    return boxes


def _match(gt_boxes: list[tuple[float, float, float, float]], preds: list[Box]) -> list[tuple[float, bool]]:
    """한 이미지·한 클래스의 예측을 점수 내림차순(동점은 입력 순서)으로 정답과 짝지어 (점수, TP 여부)를 낸다."""
    free = list(gt_boxes)
    out = []
    for p in sorted(preds, key=lambda p: -p.score):  # 안정 정렬
        best = max(range(len(free)), key=lambda i: iou_xywh(free[i], p.bbox), default=None)
        tp = best is not None and iou_xywh(free[best], p.bbox) >= IOU_THRESHOLD
        if tp:
            free.pop(best)
        out.append((p.score, tp))
    return out


def _ap(entries: list[tuple[float, str, bool]], n_gt: int) -> float:
    """entries: (점수, file_name, TP 여부). 점수 내림차순, 동점은 file_name 오름차순. 전 구간 보간 AP."""
    if not entries:
        return 0.0
    tp = np.array([e[2] for e in sorted(entries, key=lambda e: (-e[0], e[1]))], dtype=float)
    tp_cum, fp_cum = np.cumsum(tp), np.cumsum(1 - tp)
    recall = tp_cum / n_gt
    envelope = np.maximum.accumulate((tp_cum / (tp_cum + fp_cum))[::-1])[::-1]
    return float(np.sum(np.diff(recall, prepend=0.0) * envelope))


def _by_image(gt: list[Box], preds: list[Box], category: str) -> dict[str, tuple[int, list[tuple[float, str, bool]]]]:
    gts: dict[str, list] = {}
    prs: dict[str, list[Box]] = {}
    for g in gt:
        if g.category == category:
            gts.setdefault(g.file_name, []).append(g.bbox)
    for p in preds:
        if p.category == category:
            prs.setdefault(p.file_name, []).append(p)
    return {f: (len(gts.get(f, [])), [(s, f, tp) for s, tp in _match(gts.get(f, []), prs.get(f, []))])
            for f in gts.keys() | prs.keys()}


def average_precision_50(gt: list[Box], preds: list[Box], category: str) -> float | None:
    per_image = _by_image(gt, preds, category)
    n_gt = sum(n for n, _ in per_image.values())
    if n_gt == 0:
        return None
    return _ap([e for _, es in per_image.values() for e in es], n_gt)


def evaluate_detection(index: ManifestIndex, source: str, regions: RegionIndex, preds: list[Box], *,
                       name: str, model: str, config: dict, notes: str, date: str, n_boot: int = 1000) -> RunRecord:
    targets = sorted(r.path for r in index.select(source=source, split="test") if r.path in regions)
    if not targets:
        raise ValueError(f"no test images with region labels for source {source!r}")
    target_set = set(targets)
    classes = regions.class_names()
    problems: dict[str, list[str]] = {k: [] for k in ("unexpected", "unknown class", "bad box", "bad score")}
    norm: list[Box] = []
    for p in preds:
        try:
            key = index.require(p.file_name).path
        except ManifestError:
            key = p.file_name
        if key not in target_set:
            problems["unexpected"].append(p.file_name)
        if p.category not in classes:
            problems["unknown class"].append(p.category)
        if not (all(map(math.isfinite, p.bbox)) and p.bbox[2] > 0 and p.bbox[3] > 0):
            problems["bad box"].append(f"{p.file_name} {list(p.bbox)}")
        if not (math.isfinite(p.score) and 0 <= p.score <= 1):
            problems["bad score"].append(f"{p.file_name} {p.score}")
        norm.append(Box(key, p.category, p.bbox, p.score))
    found = {k: v for k, v in problems.items() if v}
    if found:
        raise ValueError("invalid predictions: " + "; ".join(
            f"{k} {len(v)} (e.g. {sorted(v)[:5]})" for k, v in found.items()))

    gt = [Box(t, n, b) for t in targets for n, b in regions.boxes(t)]
    present = [c for c in classes if any(g.category == c for g in gt)]
    if not present:
        raise ValueError(f"no ground-truth boxes in the {len(targets)} test images of source {source!r}")
    # 이미지·클래스별 (정답 수, [(점수, file_name, TP)])를 한 번만 계산하고, 표본 추출은 이어 붙여 정렬만 한다.
    stats = {c: _by_image(gt, norm, c) for c in present}
    empty = (0, [])

    def aps(picked: list[str]) -> dict[str, float]:
        out = {}
        for c in present:
            n_gt = sum(stats[c].get(t, empty)[0] for t in picked)
            if n_gt:
                out[c] = _ap([e for t in picked for e in stats[c].get(t, empty)[1]], n_gt)
        return out

    full = aps(targets)
    rng = np.random.default_rng(0)
    boot = [aps([targets[i] for i in rng.integers(0, len(targets), len(targets))]) for _ in range(n_boot)]

    def interval(value: float, samples: list[float]) -> list[float]:
        lo, hi = np.percentile(samples, [2.5, 97.5]) if samples else (value, value)
        return [float(value), float(lo), float(hi)]

    summary = {"map50": interval(float(np.mean(list(full.values()))),
                                 [float(np.mean(list(b.values()))) for b in boot if b])}
    for c in present:
        summary[f"ap50_{c}"] = interval(full[c], [b[c] for b in boot if c in b])
    return RunRecord(
        name=name, task="detection", source=source, model=model,
        config={**config, "n_images": len(targets), "n_boot": n_boot,
                "classes_without_gt": sorted(set(classes) - set(present))},
        subset_digest=subset_digest([r for r in index.select(source=source) if r.path in regions]),
        ids=targets, per_item={}, summary=summary, notes=notes, date=date,
    )


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="탐지 예측 평가 (AP50)")
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--notes", default="")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = ap.parse_args(argv)
    index = ManifestIndex.load()
    run = evaluate_detection(
        index, args.source, RegionIndex.load(index.root), load_det_predictions(args.pred),
        name=args.name, model=args.model, config={"predictions": args.pred.name}, notes=args.notes,
        date=datetime.date.today().isoformat(),
    )
    save_run(run, out_dir=args.runs_dir, overwrite=args.overwrite)
    print(f"{run.name}: {run.source} mAP50 {run.summary['map50'][0]:.3f} (n={len(run.ids)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
