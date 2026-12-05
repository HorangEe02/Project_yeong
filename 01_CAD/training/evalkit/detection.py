"""탐지 예측 평가: 합성 도면의 영역 라벨을 정답으로 AP50·mAP50·mAP50-95를 구하고, 짝 비교와 운영점을 낸다."""
import argparse
import datetime
import hashlib
import json
import math
import sys
from dataclasses import dataclass
from typing import Iterator, NamedTuple
from pathlib import Path

import numpy as np

from cadset.manifest import ManifestError, ManifestIndex
from evalkit.regions import RegionIndex
from evalkit.runs import RUNS_DIR, RunRecord, save_run, subset_digest, use_utf8_stdout

IOU_THRESHOLD = 0.5
IOU_THRESHOLDS: tuple[float, ...] = (0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95)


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


def _match(gt_boxes: list[tuple[float, float, float, float]], preds: list[Box],
           iou: float | None = None) -> list[tuple[float, bool]]:
    """한 이미지·한 클래스의 예측을 점수 내림차순(동점은 입력 순서)으로 정답과 짝지어 (점수, TP 여부)를 낸다."""
    iou = IOU_THRESHOLD if iou is None else iou
    free = list(gt_boxes)
    out = []
    for p in sorted(preds, key=lambda p: -p.score):  # 안정 정렬
        best = max(range(len(free)), key=lambda i: iou_xywh(free[i], p.bbox), default=None)
        tp = best is not None and iou_xywh(free[best], p.bbox) >= iou
        if tp:
            free.pop(best)
        out.append((p.score, tp))
    return out


def _ap_rows(tp: np.ndarray, n_gt: int) -> np.ndarray:
    """tp: (문턱, 항목) 불리언으로, 항목은 점수 내림차순으로 이미 정렬돼 있다. 문턱마다 전 구간 보간 AP."""
    if tp.shape[1] == 0:
        return np.zeros(len(tp))
    t = tp.astype(float)
    tp_cum, fp_cum = np.cumsum(t, axis=1), np.cumsum(1 - t, axis=1)
    recall = tp_cum / n_gt
    envelope = np.maximum.accumulate((tp_cum / (tp_cum + fp_cum))[:, ::-1], axis=1)[:, ::-1]
    return np.sum(np.diff(recall, axis=1, prepend=0.0) * envelope, axis=1)


def _ap(entries: list[tuple[float, str, bool]], n_gt: int) -> float:
    """entries: (점수, file_name, TP 여부). 점수 내림차순, 동점은 file_name 오름차순. 전 구간 보간 AP."""
    tp = [e[2] for e in sorted(entries, key=lambda e: (-e[0], e[1]))]
    return float(_ap_rows(np.array([tp], dtype=bool), n_gt)[0])


def _by_image(gt: list[Box], preds: list[Box], category: str,
              iou: float | None = None) -> dict[str, tuple[int, list[tuple[float, str, bool]]]]:
    gts: dict[str, list] = {}
    prs: dict[str, list[Box]] = {}
    for g in gt:
        if g.category == category:
            gts.setdefault(g.file_name, []).append(g.bbox)
    for p in preds:
        if p.category == category:
            prs.setdefault(p.file_name, []).append(p)
    return {f: (len(gts.get(f, [])), [(s, f, tp) for s, tp in _match(gts.get(f, []), prs.get(f, []), iou)])
            for f in gts.keys() | prs.keys()}


def average_precision(gt: list[Box], preds: list[Box], category: str, iou: float | None = None) -> float | None:
    per_image = _by_image(gt, preds, category, iou)
    n_gt = sum(n for n, _ in per_image.values())
    if n_gt == 0:
        return None
    return _ap([e for _, es in per_image.values() for e in es], n_gt)


def average_precision_50(gt: list[Box], preds: list[Box], category: str) -> float | None:
    return average_precision(gt, preds, category)


def _prepare(index: ManifestIndex, source: str, regions: RegionIndex, preds: list[Box], split: str):
    """대상 이미지(정렬), 경로를 매니페스트 path로 바꾼 예측, 정답 상자, 정답이 있는 클래스를 낸다. 잘못된 예측은 ValueError."""
    targets = sorted(r.path for r in index.select(source=source, split=split) if r.path in regions)
    if not targets:
        raise ValueError(f"no {split} images with region labels for source {source!r}")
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
        raise ValueError(f"no ground-truth boxes in the {len(targets)} {split} images of source {source!r}")
    return targets, norm, gt, present


class _ClassStats(NamedTuple):
    n_gt: np.ndarray       # 이미지별 정답 수 (targets 순서)
    tp: np.ndarray         # (문턱, 항목), 항목은 (-점수, file_name)으로 한 번 정렬
    starts: np.ndarray     # 같은 (점수, 이미지) 항목 묶음의 시작 위치
    lens: np.ndarray       # 묶음 길이
    image: np.ndarray      # 묶음의 이미지 번호


def _class_stats(targets: list[str], gt: list[Box], norm: list[Box], category: str) -> _ClassStats:
    """이미지·클래스·문턱별 매칭을 한 번만 하고, 항목 정렬도 클래스마다 한 번만 한다."""
    pos = {t: i for i, t in enumerate(targets)}
    per = [_by_image(gt, norm, category, iou) for iou in IOU_THRESHOLDS]
    files = sorted(per[0])
    n_gt = np.zeros(len(targets), dtype=np.int64)
    for f in files:
        n_gt[pos[f]] = per[0][f][0]
    flat = [[e for f in files for e in per[k][f][1]] for k in range(len(IOU_THRESHOLDS))]
    score = np.array([e[0] for e in flat[0]], dtype=float)
    image = np.array([pos[e[1]] for e in flat[0]], dtype=np.int64)
    order = np.argsort(-score, kind="stable")  # 파일 순서로 이어 붙인 뒤의 안정 정렬 = (-점수, file_name, 입력 순서)
    tp = np.array([[e[2] for e in row] for row in flat], dtype=bool).reshape(len(IOU_THRESHOLDS), -1)[:, order]
    score, image = score[order], image[order]
    new = np.ones(len(score), dtype=bool)
    new[1:] = (score[1:] != score[:-1]) | (image[1:] != image[:-1])
    starts = np.flatnonzero(new)
    return _ClassStats(n_gt, tp, starts, np.diff(np.append(starts, len(score))), image[starts])


def _aps(stats: dict[str, _ClassStats], mult: np.ndarray) -> dict[str, np.ndarray]:
    """mult[i]번 뽑힌 이미지 i들로 클래스마다 문턱별 AP(길이 10)를 낸다. 정답이 없는 클래스는 뺀다."""
    out = {}
    for c, s in stats.items():
        n_gt = int(s.n_gt @ mult)
        if not n_gt:
            continue
        reps = mult[s.image] * s.lens
        group = np.repeat(np.arange(len(s.starts)), reps)
        # 같은 이미지가 여러 번 뽑히면 (점수, 이미지) 동점 묶음을 통째로 되풀이해, 이어 붙여 정렬하던 순서를 지킨다
        idx = s.starts[group] + (np.arange(reps.sum()) - np.repeat(np.cumsum(reps) - reps, reps)) % s.lens[group]
        out[c] = _ap_rows(np.take(s.tp, idx, axis=1), n_gt)
    return out


def _points(aps: dict[str, np.ndarray]) -> dict[str, float]:
    """클래스별 AP 배열 → map, map50, ap_<c>…, ap50_<c>… 순서의 값."""
    out = {"map": float(np.mean([a.mean() for a in aps.values()])), "map50": float(np.mean([a[0] for a in aps.values()]))}
    out.update({f"ap_{c}": float(a.mean()) for c, a in aps.items()})
    out.update({f"ap50_{c}": float(a[0]) for c, a in aps.items()})
    return out


def _resamples(n: int, n_boot: int) -> Iterator[np.ndarray]:
    """재추출마다 색인을 한 번만 뽑아 이미지별 뽑힌 횟수를 낸다."""
    rng = np.random.default_rng(0)
    for _ in range(n_boot):
        yield np.bincount(rng.integers(0, n, n), minlength=n)


def _interval(value: float, samples: list[float]) -> list[float]:
    lo, hi = np.percentile(samples, [2.5, 97.5]) if samples else (value, value)
    return [float(value), float(lo), float(hi)]


def detection_map(index: ManifestIndex, source: str, regions: RegionIndex, preds: list[Box], *,
                  split: str = "test") -> dict[str, float]:
    targets, norm, gt, present = _prepare(index, source, regions, preds, split)
    stats = {c: _class_stats(targets, gt, norm, c) for c in present}
    return _points(_aps(stats, np.ones(len(targets), dtype=np.int64)))


def evaluate_detection(index: ManifestIndex, source: str, regions: RegionIndex, preds: list[Box], *,
                       name: str, model: str, config: dict, notes: str, date: str, n_boot: int = 1000) -> RunRecord:
    targets, norm, gt, present = _prepare(index, source, regions, preds, "test")
    stats = {c: _class_stats(targets, gt, norm, c) for c in present}
    full = _points(_aps(stats, np.ones(len(targets), dtype=np.int64)))
    boot = [_points(a) for a in (_aps(stats, m) for m in _resamples(len(targets), n_boot)) if a]
    summary = {k: _interval(v, [b[k] for b in boot if k in b]) for k, v in full.items()}

    extra = {}
    labels = {r.path: r.raw_label for r in index.select(source=source, split="test")}
    if len({labels[t] for t in targets}) > 1:
        extra["by_label"] = {}
        for label in sorted({labels[t] for t in targets}):
            mult = np.array([labels[t] == label for t in targets], dtype=np.int64)
            pts = _points(a) if (a := _aps(stats, mult)) else {"map": 0.0, "map50": 0.0}
            extra["by_label"][label] = {"n": int(mult.sum()), "map": pts["map"], "map50": pts["map50"]}
    return RunRecord(
        name=name, task="detection", source=source, model=model,
        config={**config, "n_images": len(targets), "n_boot": n_boot,
                "classes_without_gt": sorted(set(regions.class_names()) - set(present)), **extra},
        subset_digest=subset_digest([r for r in index.select(source=source) if r.path in regions]),
        ids=targets, per_item={}, summary=summary, notes=notes, date=date,
    )


def compare_detections(index: ManifestIndex, source: str, regions: RegionIndex, preds_a: list[Box],
                       preds_b: list[Box], *, n_boot: int = 1000) -> dict[str, list[float]]:
    """A - B의 map, map50, ap_<클래스>를 [차이, 하한, 상한]으로 낸다. 같은 재추출(같은 이미지 집합)로 둘을 잰다."""
    targets, norm_a, gt, present = _prepare(index, source, regions, preds_a, "test")
    norm_b = _prepare(index, source, regions, preds_b, "test")[1]
    stats_a = {c: _class_stats(targets, gt, norm_a, c) for c in present}
    stats_b = {c: _class_stats(targets, gt, norm_b, c) for c in present}
    ones = np.ones(len(targets), dtype=np.int64)
    pa, pb = _points(_aps(stats_a, ones)), _points(_aps(stats_b, ones))
    keys = [k for k in pa if k == "map" or k == "map50" or k.startswith("ap_")]
    diffs = []
    for m in _resamples(len(targets), n_boot):
        ra, rb = _aps(stats_a, m), _aps(stats_b, m)
        if ra:
            fa, fb = _points(ra), _points(rb)
            diffs.append({k: fa[k] - fb[k] for k in keys if k in fa})
    return {k: _interval(pa[k] - pb[k], [d[k] for d in diffs if k in d]) for k in keys}


def operating_point(index: ManifestIndex, source: str, regions: RegionIndex, preds: list[Box], *,
                    split: str, threshold: float | None = None, iou: float = 0.5) -> dict[str, float]:
    """모든 클래스를 합쳐 센 정밀도·재현율·F1. threshold가 없으면 F1이 가장 큰 예측 점수(동점은 높은 쪽)를 고른다."""
    targets, norm, gt, _ = _prepare(index, source, regions, preds, split)
    # 정답 없는 클래스의 예측도 모두 오탐으로 센다. 점수 내림차순 그리디 매칭이라 문턱 아래 예측을 먼저 걸러 내도 남는 예측의 TP 여부는 같다
    scored = [(s, tp) for c in regions.class_names() for _, es in _by_image(gt, norm, c, iou).values() for s, _, tp in es]
    n_gt = len(gt)

    def at(t: float) -> dict[str, float]:
        kept = [tp for s, tp in scored if s >= t]
        n_tp = sum(kept)
        return {"threshold": t, "f1": 2 * n_tp / (len(kept) + n_gt), "precision": n_tp / len(kept) if kept else 0.0,
                "recall": n_tp / n_gt, "n_images": float(len(targets))}

    if threshold is not None:
        return at(threshold)
    if not scored:
        return {"threshold": 1.0, "f1": 0.0, "precision": 0.0, "recall": 0.0, "n_images": float(len(targets))}
    # 높은 문턱부터 훑고 max는 동점이면 먼저 나온 쪽을 남기므로 동점은 높은 문턱이 이긴다
    return max((at(t) for t in sorted({s for s, _ in scored}, reverse=True)), key=lambda r: r["f1"])


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="탐지 예측 평가 (mAP50-95·AP50, 짝 비교, 운영점)")
    ap.add_argument("--pred", type=Path)
    ap.add_argument("--source", required=True)
    ap.add_argument("--name")
    ap.add_argument("--model")
    ap.add_argument("--notes")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--runs-dir", type=Path)
    ap.add_argument("--compare", nargs=2, type=Path, metavar=("A", "B"), help="예측 파일 둘의 짝 비교 (A - B), 기록 없음")
    ap.add_argument("--margin", type=float)
    ap.add_argument("--point", action="store_true", help="분할별 점 추정과 운영점, 기록 없음")
    ap.add_argument("--split", choices=("val", "test"))
    ap.add_argument("--at-threshold", type=float)
    args = ap.parse_args(argv)

    mode = "compare" if args.compare else "point" if args.point else "record"
    allowed = {"record": {"pred", "name", "model", "notes", "overwrite", "runs_dir"},
               "compare": {"compare", "margin"}, "point": {"pred", "point", "split", "at_threshold"}}[mode]
    required = {"record": {"pred", "name", "model"}, "compare": {"compare"}, "point": {"pred"}}[mode]
    given = {k for k, v in vars(args).items() if k != "source" and v not in (None, False)}
    if given - allowed:
        ap.error(f"{mode} 모드에서 쓸 수 없는 인자: " + ", ".join("--" + k.replace("_", "-") for k in sorted(given - allowed)))
    if required - given:
        ap.error(f"{mode} 모드에 필요한 인자: " + ", ".join("--" + k.replace("_", "-") for k in sorted(required - given)))

    index = ManifestIndex.load()
    regions = RegionIndex.load(index.root)
    if mode == "compare":
        margin = 0.02 if args.margin is None else args.margin
        try:
            diff = compare_detections(index, args.source, regions, *(load_det_predictions(p) for p in args.compare))
        except ValueError as e:
            print(e, file=sys.stderr)
            return 1
        for k, (d, lo, hi) in diff.items():
            print(f"{k}: {d:+.4f} [{lo:+.4f}, {hi:+.4f}]")
        lo = diff["map"][1]
        print(f"비열등성(map, 여유 {margin:.4f}): 하한 {lo:+.4f} > {-margin:+.4f} → {'통과' if lo > -margin else '통과 못 함'}")
        return 0
    preds = load_det_predictions(args.pred)
    if mode == "point":
        split = args.split or "test"
        for k, v in detection_map(index, args.source, regions, preds, split=split).items():
            print(f"{k} {v:.4f}")
        op = operating_point(index, args.source, regions, preds, split=split, threshold=args.at_threshold)
        label = "best_threshold" if args.at_threshold is None else "threshold"
        print(f"{label} {op['threshold']} f1 {op['f1']:.4f} precision {op['precision']:.4f} "
              f"recall {op['recall']:.4f} n_images {int(op['n_images'])}")
        return 0
    run = evaluate_detection(
        index, args.source, regions, preds, name=args.name, model=args.model, notes=args.notes or "",
        config={"predictions": args.pred.name, "predictions_sha256": hashlib.sha256(args.pred.read_bytes()).hexdigest()},
        date=datetime.date.today().isoformat(),
    )
    save_run(run, out_dir=args.runs_dir or RUNS_DIR, overwrite=args.overwrite)
    print(f"{run.name}: {run.source} mAP {run.summary['map'][0]:.3f} mAP50 {run.summary['map50'][0]:.3f} (n={len(run.ids)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
