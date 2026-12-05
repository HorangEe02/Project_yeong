import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from cadset.manifest import ManifestRow
from evalkit.metrics import cluster_bootstrap_ci, paired_bootstrap_diff

RUNS_DIR = Path(__file__).resolve().parents[1] / "results" / "runs"
_NAME = re.compile(r"[a-z0-9._-]+")


@dataclass(frozen=True)
class RunRecord:
    name: str  # 파일 이름. [a-z0-9._-]+
    task: str  # "retrieval" | "classification" | "detection" | "text"
    source: str
    model: str
    config: dict
    subset_digest: str
    ids: list[str]  # 질의 또는 test 이미지, 순서 고정
    per_item: dict[str, list[float]]  # 지표 이름 → ids와 같은 길이 (탐지는 빈 dict)
    summary: dict[str, list[float]]  # 지표 이름 → [값, 하한, 상한]
    notes: str
    date: str  # YYYY-MM-DD

    def __post_init__(self) -> None:
        # "." "..", 선행 점은 경로 탈출이나 숨김 파일이 되므로 막는다
        if not _NAME.fullmatch(self.name) or self.name.startswith("."):
            raise ValueError(f"bad run name: {self.name!r}")
        for metric, values in self.per_item.items():
            if len(values) != len(self.ids):
                raise ValueError(f"per_item[{metric!r}] has {len(values)} values for {len(self.ids)} ids")


def subset_digest(rows: list[ManifestRow]) -> str:
    keys = sorted(f"{r.path}|{r.split}|{r.category}" for r in rows)
    return hashlib.sha256("\n".join(keys).encode("utf-8")).hexdigest()


def save_run(run: RunRecord, out_dir: Path = RUNS_DIR, overwrite: bool = False) -> Path:
    # 직렬화가 먼저: 실패해도 새 파일이 생기거나 기존 기록이 잘리지 않는다
    text = json.dumps(asdict(run), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{run.name}.json"
    if path.exists() and not overwrite:
        raise FileExistsError(f"run record exists: {path}")
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def load_run(path: Path) -> RunRecord:
    return RunRecord(**json.loads(path.read_text(encoding="utf-8")))


def _protocol(r: RunRecord) -> str:
    return r.config.get("protocol", "standard")


def compare_runs(a: RunRecord, b: RunRecord, metric: str) -> tuple[float, float, float]:
    if _protocol(a) != _protocol(b):
        raise ValueError(f"protocol differs: {_protocol(a)!r} vs {_protocol(b)!r}")
    if "detection" in (a.task, b.task):
        raise ValueError("detection has no paired comparison in run records; use: python -m evalkit.detection --compare A.json B.json --source S")
    for field in ("task", "source"):
        if getattr(a, field) != getattr(b, field):
            raise ValueError(f"{field} differs: {getattr(a, field)!r} vs {getattr(b, field)!r}")
    if a.subset_digest != b.subset_digest:
        raise ValueError(f"subset differs: {a.subset_digest[:8]} vs {b.subset_digest[:8]}")
    if a.ids != b.ids:
        raise ValueError("ids differ")
    if metric not in a.per_item or metric not in b.per_item:
        raise ValueError(f"metric {metric!r} missing from per_item of {a.name!r} or {b.name!r}")
    if _protocol(a) == "leave_family_out":
        if a.config["clusters"] != b.config["clusters"]:
            raise ValueError("clusters differ")
        return cluster_bootstrap_ci(np.array(a.per_item[metric]) - np.array(b.per_item[metric]), a.config["clusters"])
    return paired_bootstrap_diff(np.array(a.per_item[metric]), np.array(b.per_item[metric]))


def results_table(runs: list[RunRecord]) -> str:
    lines = [
        "| 날짜 | 과제 | 출처 | 모델 | 지표 | n | 비고 | 기록 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(runs, key=lambda r: (r.task, r.source, _protocol(r), r.date, r.name)):
        metrics = "; ".join(f"{m} {v:.3f} [{lo:.3f}, {hi:.3f}]" for m, (v, lo, hi) in r.summary.items())
        notes = r.notes.replace("|", "\\|").replace("\n", " ")
        task = f"{r.task} (유형 제외)" if _protocol(r) == "leave_family_out" else r.task
        lines.append(f"| {r.date} | {task} | {r.source} | {r.model} | {metrics} | {len(r.ids)} | {notes} | {r.name} |")
    return "\n".join(lines)


def use_utf8_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def _print_compare(runs_dir: Path, name_a: str, name_b: str, metric: str) -> int:
    paths = [runs_dir / f"{n}.json" for n in (name_a, name_b)]
    for n, p in zip((name_a, name_b), paths):
        if not p.is_file():
            print(f"no run record named {n!r} in {runs_dir}", file=sys.stderr)
            return 2
    a, b = (load_run(p) for p in paths)
    try:
        diff, lo, hi = compare_runs(a, b, metric)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    by_cat = _protocol(a) == "leave_family_out"
    print(f"{a.name} - {b.name} {metric}: {diff:+.4f} [{lo:+.4f}, {hi:+.4f}]" + (" (카테고리 단위)" if by_cat else ""))
    if by_cat:
        d = np.array(a.per_item[metric]) - np.array(b.per_item[metric])
        cl = np.array(a.config["clusters"])
        print("카테고리별: " + " · ".join(f"{c} {d[cl == c].mean():+.4f}" for c in sorted(set(cl))))
    return 0


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="측정 기록 표 출력")
    ap.add_argument("--dir", type=Path, default=RUNS_DIR)
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"), help="기록 이름 둘의 차이(A - B)")
    ap.add_argument("--metric", default="p_at_5")
    args = ap.parse_args(argv)
    if args.compare:
        return _print_compare(args.dir, *args.compare, args.metric)
    print(results_table([load_run(p) for p in sorted(args.dir.glob("*.json"))]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
