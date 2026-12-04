import argparse
import datetime
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from cadset.manifest import ManifestIndex
from evalkit.metrics import average_precision_at_k, bootstrap_ci, precision_at_k
from evalkit.runs import RUNS_DIR, RunRecord, save_run, subset_digest, use_utf8_stdout


@dataclass(frozen=True)
class Embeddings:
    paths: list[str]  # 매니페스트 path
    emb: np.ndarray  # (N, D) float32


def save_embeddings(e: Embeddings, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, paths=np.array(e.paths, dtype=str), emb=np.asarray(e.emb, dtype=np.float32))


def load_embeddings(path: Path) -> Embeddings:
    with np.load(path, allow_pickle=False) as z:
        return Embeddings([str(p) for p in z["paths"]], z["emb"])


def evaluate_retrieval(index: ManifestIndex, source: str, emb: Embeddings, *,
                       name: str, model: str, config: dict, notes: str, date: str) -> RunRecord:
    # 출처를 섞지 않는다: 그림 스타일만으로 출처가 갈리기 때문
    rows = index.select(source=source, labeled=True)
    by_path = {index.require(p).path: i for i, p in enumerate(emb.paths)}
    if len(by_path) != len(emb.paths):
        raise ValueError("duplicate paths in embeddings")
    bad = [p for p, ok in zip(emb.paths, np.isfinite(emb.emb).all(axis=1)) if not ok]
    if bad:  # NaN 질의는 색인 순서 그대로 순위가 매겨져 그럴듯한 점수가 나온다
        raise ValueError(f"{len(bad)} rows of embeddings are not finite, first: {bad[:5]}")
    missing = sorted(r.path for r in rows if r.path not in by_path)
    if missing:
        raise ValueError(f"{len(missing)} target rows have no embedding, first: {missing[:5]}")

    queries = sorted((r for r in rows if r.split == "test"), key=lambda r: r.path)
    items = sorted((r for r in rows if r.split in ("train", "val")), key=lambda r: r.path)
    if len({r.category for r in queries}) < 2:
        raise ValueError("queries need at least 2 categories")

    def unit(rs):
        m = np.asarray(emb.emb, dtype=np.float32)[[by_path[r.path] for r in rs]]
        norm = np.linalg.norm(m, axis=1, keepdims=True)
        if (norm == 0).any():
            raise ValueError("zero vector in embeddings")
        return m / norm

    scores = unit(queries) @ unit(items).T
    item_cat = np.array([r.category for r in items])
    ids, p5, ap10, skipped = [], [], [], 0
    for q, s in zip(queries, scores):
        n_rel = int((item_cat == q.category).sum())
        if n_rel == 0:
            skipped += 1
            continue
        rel = (item_cat[np.argsort(-s, kind="stable")] == q.category).astype(float)
        ids.append(q.path)
        p5.append(precision_at_k(rel, 5))
        ap10.append(average_precision_at_k(rel, n_rel, 10))
    if not ids:
        raise ValueError("no query has a relevant item in the index")

    return RunRecord(
        name=name, task="retrieval", source=source, model=model,
        config={**config, "n_queries": len(queries), "n_index": len(items), "skipped_queries": skipped,
                "n_categories": len({r.category for r in queries})},
        subset_digest=subset_digest(rows), ids=ids,
        per_item={"p_at_5": p5, "ap_at_10": ap10},
        summary={"p_at_5": list(bootstrap_ci(np.array(p5))), "ap_at_10": list(bootstrap_ci(np.array(ap10)))},
        notes=notes, date=date,
    )


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="출처 안 검색 평가")
    ap.add_argument("--emb", type=Path, required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--notes", default="")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = ap.parse_args(argv)
    e = load_embeddings(args.emb)
    run = evaluate_retrieval(
        ManifestIndex.load(), args.source, e, name=args.name, model=args.model,
        config={"embeddings": args.emb.name, "dim": int(e.emb.shape[1])},
        notes=args.notes, date=datetime.date.today().isoformat(),
    )
    save_run(run, args.runs_dir, overwrite=args.overwrite)
    (p, _, _), (m, _, _) = run.summary["p_at_5"], run.summary["ap_at_10"]
    print(f"{run.name}: {run.source} P@5 {p:.3f} mAP@10 {m:.3f} (n={len(run.ids)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
