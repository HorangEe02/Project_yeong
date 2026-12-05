import argparse
import datetime
import json
from pathlib import Path

import numpy as np

from cadset.manifest import ManifestError, ManifestIndex
from cadset.taxonomy import CATEGORIES
from evalkit.metrics import bootstrap_ci
from evalkit.runs import RUNS_DIR, RunRecord, save_run, subset_digest, use_utf8_stdout


def pred_meta_path(pred: Path) -> Path:
    """예측 파일 옆에 두는, 예측의 출처를 적은 사이드카 경로."""
    return pred.with_name(pred.name + ".meta.json")


def _load_pred_meta(pred: Path) -> dict[str, str] | None:
    path = pred_meta_path(pred)
    if not path.exists():
        return None
    meta = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(meta, dict) or not all(isinstance(v, str) for v in meta.values()):
        raise ValueError(f"{path}: must be a JSON object whose values are all strings")
    return meta


class _Preds(dict):
    """path -> [(카테고리, 확률)]. 같은 path가 또 나오면 뒤 줄은 duplicates에만 적는다."""

    def __init__(self):
        super().__init__()
        self.duplicates: list[str] = []


def load_cls_predictions(path: Path) -> dict[str, list[tuple[str, float]]]:
    preds = _Preds()
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                p, top = rec["path"], [(str(c), float(q)) for c, q in rec["top"]]
            except (ValueError, KeyError, TypeError) as e:
                raise ValueError(f"{path}: line {n} is not a valid prediction: {e!r}") from None
            if p in preds:
                preds.duplicates.append(p)
            else:
                preds[p] = top
    return preds


def evaluate_classification(index: ManifestIndex, source: str, preds: dict[str, list[tuple[str, float]]], *,
                            name: str, model: str, config: dict, notes: str, date: str) -> RunRecord:
    labeled = index.select(source=source, labeled=True)
    targets = {r.path: r for r in labeled if r.split == "test"}
    if not targets:
        raise ValueError(f"source {source!r} has no labeled test rows (unknown or empty source)")
    other_test = {r.path for r in index.select(labeled=True) if r.split == "test"} - targets.keys()
    problems: dict[str, list[str]] = {k: [] for k in (
        "missing", "unexpected", "duplicate", "unknown category", "unsorted", "bad candidate count", "bad probability")}
    problems["duplicate"] += getattr(preds, "duplicates", [])
    by_path: dict[str, list[tuple[str, float]]] = {}  # 매니페스트 path로 정규화한 대상 예측
    for p, top in preds.items():
        try:
            key = index.require(p).path
        except ManifestError:
            key = p
        if key in other_test:
            continue
        if key not in targets:
            problems["unexpected"].append(p)
            continue
        if key in by_path:  # 같은 파일을 다른 표기(역슬래시 등)로 또 적은 줄
            problems["duplicate"].append(p)
            continue
        by_path[key] = top
        if not 1 <= len(top) <= 5:
            problems["bad candidate count"].append(p)
        if any(c not in CATEGORIES for c, _ in top):
            problems["unknown category"].append(p)
        if any(a < b for (_, a), (_, b) in zip(top, top[1:])):
            problems["unsorted"].append(p)
        if not all(0 <= q <= 1 for _, q in top):  # NaN은 비교가 모두 거짓이라 여기서 걸린다
            problems["bad probability"].append(p)
    problems["missing"] = sorted(targets.keys() - by_path.keys())
    found = {k: v for k, v in problems.items() if v}
    if found:
        raise ValueError("invalid predictions: " + "; ".join(
            f"{k} {len(v)} (e.g. {sorted(v)[:5]})" for k, v in found.items()))

    ids = sorted(targets)
    top1 = [float(by_path[i][0][0] == targets[i].category) for i in ids]
    top5 = [float(targets[i].category in {c for c, _ in by_path[i]}) for i in ids]
    return RunRecord(
        name=name, task="classification", source=source, model=model,
        config={**config, "n_test": len(ids), "n_categories": len({targets[i].category for i in ids})},
        subset_digest=subset_digest(labeled), ids=ids,
        per_item={"top1": top1, "top5": top5},
        summary={"top1": list(bootstrap_ci(np.array(top1))), "top5": list(bootstrap_ci(np.array(top5)))},
        notes=notes, date=date,
    )


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="분류 예측 평가")
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--notes", default="")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = ap.parse_args(argv)
    predictor = _load_pred_meta(args.pred)
    run = evaluate_classification(
        ManifestIndex.load(), args.source, load_cls_predictions(args.pred), name=args.name, model=args.model,
        config={"predictions": args.pred.name, **({"predictor": predictor} if predictor is not None else {})}, notes=args.notes, date=datetime.date.today().isoformat(),
    )
    save_run(run, args.runs_dir, overwrite=args.overwrite)
    (t1, _, _), (t5, _, _) = run.summary["top1"], run.summary["top5"]
    print(f"{run.name}: {run.source} Top-1 {t1:.3f} Top-5 {t5:.3f} (n={len(run.ids)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
