import argparse
import datetime
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from cadset.manifest import ManifestIndex, ManifestRow
from evalkit.metrics import average_precision_at_k, bootstrap_ci, cluster_bootstrap_ci, precision_at_k
from evalkit.runs import RUNS_DIR, RunRecord, save_run, subset_digest, use_utf8_stdout


META_KEYS = ("encoder", "resolution", "revision")  # 임베딩 meta 가운데 기록·헤드가 이어받는 키


@dataclass(frozen=True)
class Embeddings:
    paths: list[str]  # 매니페스트 path
    emb: np.ndarray  # (N, D) float32
    meta: dict[str, str] = field(default_factory=dict)  # 추출기가 적는다: encoder, resolution, revision


def save_embeddings(e: Embeddings, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:  # 경로 문자열이면 np.savez가 .npz를 덧붙일 수 있다
        np.savez(f, paths=np.array(e.paths, dtype=str), emb=np.asarray(e.emb, dtype=np.float32),
                 meta=json.dumps(e.meta, ensure_ascii=False))


def load_embeddings(path: Path) -> Embeddings:
    with np.load(path, allow_pickle=False) as z:
        meta = json.loads(str(z["meta"])) if "meta" in z.files else {}  # 계획 2의 파일에는 없다
        return Embeddings([str(p) for p in z["paths"]], z["emb"], meta)


def labeled_units(index: ManifestIndex, source: str, emb: Embeddings) -> tuple[list[ManifestRow], np.ndarray]:
    """출처의 라벨 있는 행(path 오름차순)과 같은 순서의 L2 정규화 임베딩."""
    # 출처를 섞지 않는다: 그림 스타일만으로 출처가 갈리기 때문
    rows = sorted(index.select(source=source, labeled=True), key=lambda r: r.path)
    by_path = {index.require(p).path: i for i, p in enumerate(emb.paths)}
    if len(by_path) != len(emb.paths):
        raise ValueError("duplicate paths in embeddings")
    bad = [p for p, ok in zip(emb.paths, np.isfinite(emb.emb).all(axis=1)) if not ok]
    if bad:  # NaN 질의는 색인 순서 그대로 순위가 매겨져 그럴듯한 점수가 나온다
        raise ValueError(f"{len(bad)} rows of embeddings are not finite, first: {bad[:5]}")
    missing = [r.path for r in rows if r.path not in by_path]
    if missing:
        raise ValueError(f"{len(missing)} target rows have no embedding, first: {missing[:5]}")
    m = np.asarray(emb.emb, dtype=np.float32)[[by_path[r.path] for r in rows]]
    norm = np.linalg.norm(m, axis=1, keepdims=True)
    if (norm == 0).any():
        raise ValueError("zero vector in embeddings")
    return rows, m / norm


def evaluate_retrieval(index: ManifestIndex, source: str, emb: Embeddings, *,
                       name: str, model: str, config: dict, notes: str, date: str,
                       leave_family_out: bool = False) -> RunRecord:
    rows, units = labeled_units(index, source, emb)
    is_query = np.array([r.split == "test" for r in rows])
    is_item = np.array([r.split in ("train", "val") for r in rows])
    queries = [r for r, q in zip(rows, is_query) if q]
    items = [r for r, i in zip(rows, is_item) if i]
    if len({r.category for r in queries}) < 2:
        raise ValueError("queries need at least 2 categories")

    scores = units[is_query] @ units[is_item].T
    item_cat = np.array([r.category for r in items])
    fam = np.array([r.raw_label for r in items])
    ids, p5, ap10, cats, fams, chance, skipped = [], [], [], [], [], [], 0
    for q, s in zip(queries, scores):
        # 유형 제외: 질의와 같은 유형의 인덱스 행을 뺀다
        keep = fam != q.raw_label if leave_family_out else np.ones(len(items), dtype=bool)
        cat = item_cat[keep]
        n_rel = int((cat == q.category).sum())
        if n_rel == 0:
            skipped += 1
            continue
        rel = (cat[np.argsort(-s[keep], kind="stable")] == q.category).astype(float)
        ids.append(q.path)
        cats.append(q.category)
        fams.append(q.raw_label)
        chance.append(n_rel / len(cat))
        p5.append(precision_at_k(rel, 5))
        ap10.append(average_precision_at_k(rel, n_rel, 10))
    if not ids:
        if leave_family_out:
            raise ValueError("no query has a sibling family in the index "
                             "(leave-family-out needs categories with 2+ raw_label values)")
        raise ValueError("no query has a relevant item in the index")

    config = {**config, "n_queries": len(queries), "n_index": len(items), "skipped_queries": skipped,
              "n_categories": len({r.category for r in queries})}
    if leave_family_out:
        config |= {"protocol": "leave_family_out", "clusters": cats, "families": fams,
                   "chance_p_at_5": float(np.mean(chance))}
        ci = lambda v: list(cluster_bootstrap_ci(np.array(v), cats))  # noqa: E731
    else:
        ci = lambda v: list(bootstrap_ci(np.array(v)))  # noqa: E731
    return RunRecord(
        name=name, task="retrieval", source=source, model=model, config=config,
        subset_digest=subset_digest(rows), ids=ids,
        per_item={"p_at_5": p5, "ap_at_10": ap10},
        summary={"p_at_5": ci(p5), "ap_at_10": ci(ap10)},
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
    ap.add_argument("--leave-family-out", action="store_true", help="질의와 같은 유형을 색인에서 빼고 잰다")
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = ap.parse_args(argv)
    e = load_embeddings(args.emb)
    run = evaluate_retrieval(
        ManifestIndex.load(), args.source, e, name=args.name, model=args.model,
        config={"embeddings": args.emb.name, "dim": int(e.emb.shape[1]),
                **{k: e.meta[k] for k in META_KEYS if k in e.meta}},
        notes=args.notes, date=datetime.date.today().isoformat(), leave_family_out=args.leave_family_out,
    )
    save_run(run, args.runs_dir, overwrite=args.overwrite)
    (p, _, _), (m, _, _) = run.summary["p_at_5"], run.summary["ap_at_10"]
    if not args.leave_family_out:
        print(f"{run.name}: {run.source} P@5 {p:.3f} mAP@10 {m:.3f} (n={len(run.ids)})")
        return 0
    cfg = run.config
    print(f"{run.name}: {run.source} [유형 제외] P@5 {p:.3f} mAP@10 {m:.3f} "
          f"(n={len(run.ids)}, 건너뜀 {cfg['skipped_queries']}, 우연 {cfg['chance_p_at_5']:.3f})")
    by_family: dict[str, list[float]] = {}
    for f, v in zip(cfg["families"], run.per_item["p_at_5"]):
        by_family.setdefault(f, []).append(v)
    print("유형별 P@5: " + " · ".join(f"{f} {np.mean(by_family[f]):.2f}" for f in sorted(by_family)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
