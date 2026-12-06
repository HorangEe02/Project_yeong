"""구조 채널(GNN) 학습 폴더를 읽어 측정 기록을 만든다: seed 평균, 유형 보류의 벌 고르기."""
import argparse
import datetime
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

from cadset.manifest import ManifestIndex
from evalkit.candidates.gnn_train import run_dir
from evalkit.metrics import bootstrap_ci, cluster_bootstrap_ci
from evalkit.retrieval import Embeddings, evaluate_retrieval, load_embeddings
from evalkit.runs import RUNS_DIR, RunRecord, save_run, use_utf8_stdout
from evalkit.structure import HOLDOUTS

SEEDS: tuple[int, ...] = (0, 1, 2)
MODELS: dict[str, str] = {
    "gin-untrained": "GIN 4층 256차원 (학습 안 함, 무작위 초기값)",
    "gin": "GIN 4층 256차원 (SupCon, 합성 DXF)",
    "gine": "GINE 4층 256차원 (엣지 특징 3개, SupCon, 합성 DXF)",
    "gin-cat": "GIN 4층 256차원 (SupCon, 카테고리 라벨, 합성 DXF)",
}
KINDS: tuple[str, ...] = ("std", "lfo", "sib")
SOURCE = "synth"
METRICS = ("p_at_5", "ap_at_10")


def heldout_record(index, source: str, fold_embs: dict[str, Embeddings], *, name: str, model: str, notes: str,
                   date: str, holdouts: dict[str, frozenset[str]] = HOLDOUTS) -> RunRecord:
    runs = {k: evaluate_retrieval(index, source, e, name=name, model=model, config={}, notes=notes, date=date,
                                  leave_family_out=True) for k, e in fold_embs.items()}
    first = next(iter(runs.values()))
    if any(r.ids != first.ids for r in runs.values()):
        raise ValueError("folds disagree on query ids")
    picks = []
    for fam in first.config["families"]:
        owners = [k for k in runs if fam in holdouts[k]]
        if len(owners) != 1:
            raise ValueError(f"family {fam!r} is held out in {len(owners)} folds {owners}, expected exactly 1")
        picks.append(owners[0])
    per_item = {m: [runs[k].per_item[m][i] for i, k in enumerate(picks)] for m in METRICS}
    clusters = first.config["clusters"]
    return replace(first, config=first.config | {"heldout": {k: sorted(holdouts[k]) for k in runs}},
                   per_item=per_item,
                   summary={m: list(cluster_bootstrap_ci(np.array(v), clusters)) for m, v in per_item.items()})


def seed_mean(runs: list[RunRecord], *, seeds: list[int], name: str, model: str, notes: str, extra: dict) -> RunRecord:
    first = runs[0]
    for r in runs[1:]:
        if (r.ids, r.subset_digest, r.config.get("protocol"), r.config.get("clusters")) != \
                (first.ids, first.subset_digest, first.config.get("protocol"), first.config.get("clusters")):
            raise ValueError("runs differ in ids, subset_digest, protocol or clusters")
    per_item = {m: np.mean([r.per_item[m] for r in runs], axis=0).tolist() for m in first.per_item}
    clusters = first.config.get("clusters")
    ci = (lambda v: list(cluster_bootstrap_ci(np.array(v), clusters))) if clusters is not None \
        else (lambda v: list(bootstrap_ci(np.array(v))))
    per_seed = {str(s): {m: r.summary[m][0] for m in r.summary} for s, r in zip(seeds, runs)}
    return replace(first, name=name, model=model, notes=notes, per_item=per_item,
                   summary={m: ci(v) for m, v in per_item.items()},
                   config=first.config | extra | {"seeds": seeds, "per_seed": per_seed})


def _load(root: Path, arch_dir: str, holdout: str, seed: int, seen: dict[Path, float]) -> Embeddings:
    d = run_dir(root, arch_dir, holdout, seed)
    path = d / "emb.npz"
    if not path.exists():
        raise FileNotFoundError(f"missing embeddings: {path}")
    e = load_embeddings(path)
    if e.meta.get("holdout") != holdout or str(e.meta.get("seed")) != str(seed):
        raise ValueError(f"{d.name}: meta holdout/seed {e.meta.get('holdout')!r}/{e.meta.get('seed')!r} "
                         f"!= folder {holdout!r}/{seed}")
    seen[d] = float(json.loads((d / "train_log.json").read_text(encoding="utf-8"))["seconds"])
    return e


def _record(index, root: Path, arch_dir: str, kind: str, *, date: str,
            seeds: tuple[int, ...] = SEEDS) -> RunRecord:
    """kind: std(표준 분할), lfo(유형 보류 벌로 채점), sib(표준 폴더의 임베딩을 유형 제외 구성으로 채점)."""
    model = MODELS[arch_dir]
    untrained = arch_dir == "gin-untrained"
    notes = "합성 데이터만, SHEET 레이어 제외, seed 3개 평균"
    common = {"arch": arch_dir, "exclude_layers": ["SHEET"], "layer_hash": "crc32"}
    if arch_dir == "gin-cat":
        common["label"] = "category"
    seen: dict[Path, float] = {}
    runs = []
    for s in seeds:
        nm = f"{arch_dir}-s{s}"
        if kind == "lfo":
            folds = {k: _load(root, arch_dir, "none" if untrained else k, s, seen) for k in ("a", "b")}
            runs.append(heldout_record(index, SOURCE, folds, name=nm, model=model, notes=notes, date=date))
        else:
            runs.append(evaluate_retrieval(index, SOURCE, _load(root, arch_dir, "none", s, seen), name=nm,
                                           model=model, config={}, notes=notes, date=date,
                                           leave_family_out=kind == "sib"))
    suffix = {"std": "", "lfo": ", 학습 없음" if untrained else ", 질의의 유형은 학습에서도 뺌",
              "sib": ", 표준 모델의 임베딩을 유형 제외 구성으로 채점(질의의 유형은 학습에 있음)"}[kind]
    return seed_mean(runs, seeds=list(seeds), name=f"{arch_dir}__synth{'' if kind == 'std' else '-' + kind}",
                     model=model, notes=notes + suffix, extra=common | {"train_seconds": sum(seen.values())})


def build_records(index, root: Path, arch_dir: str, *, date: str,
                  seeds: tuple[int, ...] = SEEDS) -> tuple[RunRecord, RunRecord]:
    return (_record(index, root, arch_dir, "std", date=date, seeds=seeds),
            _record(index, root, arch_dir, "lfo", date=date, seeds=seeds))


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="구조 채널 측정 기록(seed 평균, 유형 보류)")
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--arch", choices=list(MODELS), required=True)
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--kinds", nargs="+", choices=KINDS, default=["std", "lfo"])
    args = ap.parse_args(argv)
    index, date = ManifestIndex.load(), datetime.date.today().isoformat()
    records = [_record(index, args.root, args.arch, k, date=date) for k in args.kinds]
    exist = [r.name for r in records if (args.runs_dir / f"{r.name}.json").exists()]
    if exist and not args.overwrite:
        print("record exists: " + ", ".join(exist), file=sys.stderr)
        return 1
    for r in records:
        save_run(r, args.runs_dir, overwrite=args.overwrite)
        (p, p_lo, p_hi), (m, m_lo, m_hi) = r.summary["p_at_5"], r.summary["ap_at_10"]
        print(f"{r.name}: {r.source} P@5 {p:.3f} [{p_lo:.3f}, {p_hi:.3f}] "
              f"mAP@10 {m:.3f} [{m_lo:.3f}, {m_hi:.3f}] (n={len(r.ids)})")
        print("  seed별 P@5: " + " · ".join(f"{s} {v['p_at_5']:.3f}" for s, v in r.config["per_seed"].items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
