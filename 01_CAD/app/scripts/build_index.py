#!/usr/bin/env python3
"""매니페스트의 행으로 벡터DB 색인을 만든다(R5).

01_CAD/app에서 돌린다. 설정의 모델 경로가 ./models/…라서 다른 곳에서 돌리면 require_components가 멈춘다.

사용법:
    python scripts/build_index.py --data-root ../datasets --sources synth archive_tm --splits train val
        [--source-limit NAME=N ...] [--limit N] [--time-only N] [--reset] [--verify] [--no-gnn]
"""

import argparse
import csv
import gc
import random
import shutil
import statistics
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BANNED_MARKERS = ("misumi", "grabcad", "partcommunity", "nsk")
UNLABELED = "unlabeled"
PROGRESS_EVERY = 100


def load_rows(manifest_csv: Path, sources: list[str], splits: list[str]) -> list[dict]:
    """매니페스트에서 고른 출처·분할의 행. 출처·라이선스가 빈 행이나 금지 자료가 있으면 ValueError."""
    with open(manifest_csv, encoding="utf-8", newline="") as f:
        all_rows = list(csv.DictReader(f))
    for row in all_rows:
        for key in ("source", "license"):
            if not row[key]:
                raise ValueError(f"{key}가 빈 매니페스트 행: {row['path']}")
        lowered = f"{row['path']} {row['dxf_path']}".lower()
        hit = [m for m in BANNED_MARKERS if m in lowered]
        if hit:
            raise ValueError(f"금지 자료 표지 {hit}가 든 매니페스트 행: {row['path']}")
    return [r for r in all_rows if r["source"] in sources and r["split"] in splits]


def limit_per_source(rows: list[dict], limits: dict[str, int], seed: int = 0) -> list[dict]:
    """limits의 출처마다 path 순으로 정렬한 행에서 N개를 seed로 뽑는다(앞에서 자르면 매뉴얼 몇 권에 쏠린다).
    남긴 행은 받은 순서를 따르고, N개 이하인 출처와 limits에 없는 출처는 그대로다."""
    keep = set()
    for source, n in limits.items():
        picked = sorted((r for r in rows if r["source"] == source), key=lambda r: r["path"])
        if len(picked) > n:
            picked = random.Random(seed).sample(picked, n)
        keep |= {r["path"] for r in picked}
    return [r for r in rows if r["source"] not in limits or r["path"] in keep]


def _source_limit(text: str) -> tuple[str, int]:
    name, sep, n = text.partition("=")
    if not sep or not name or not n.isdigit() or int(n) < 1:
        raise argparse.ArgumentTypeError(f"NAME=N(N은 1 이상의 정수) 꼴이어야 한다: {text!r}")
    return name, int(n)


def row_metadata(row: dict) -> dict:
    """벡터DB 메타데이터에 넣는 출처 정보"""
    return {
        "source": row["source"],
        "license": row["license"],
        "source_url": row["source_url"],
        "source_id": row["source_id"],
        "split": row["split"],
        "manifest_path": row["path"],
    }


def require_components(pipeline, *, need_gnn: bool) -> None:
    """탐지기·분류기·(need_gnn이면) 구조 임베더가 꺼져 있으면 RuntimeError."""
    from config.settings import settings

    off = [
        f"{name}({path})"
        for name, component, path, needed in (
            ("탐지기", pipeline._detector, settings.yolo_det_model_path, True),
            ("분류기", pipeline._classifier, settings.yolo_cls_model_path, True),
            ("구조 임베더", pipeline._gnn_embedder, settings.gnn_model_path, need_gnn),
        )
        if needed and component is None
    ]
    if off:
        raise RuntimeError(
            f"꺼진 모델: {', '.join(off)}. 본 폴더: {Path.cwd()}. "
            f"01_CAD/app에서 돌리고 models/에 모델 파일을 둔다."
        )


def indexed_paths(pipeline) -> set[str]:
    """이미지 컬렉션과 레코드 저장소 둘 다에 있는 도면의 manifest_path. 한쪽에만 있는 id는 지운다."""
    meta = pipeline._vector_store.image_metadata()
    record_ids = {r.drawing_id for r in pipeline.get_all_records()}
    for drawing_id in sorted(set(meta) ^ record_ids):
        pipeline.delete_drawing(drawing_id)
    return {
        meta[d]["manifest_path"] for d in set(meta) & record_ids if meta[d].get("manifest_path")
    }


def build(pipeline, rows: list[dict], data_root: Path, *, indexed: set[str]) -> dict:
    """indexed에 없는 행을 strict로 등록한다. 실패한 행은 이유를 남기고 다음 행으로 간다."""
    todo = [r for r in rows if r["path"] not in indexed]
    added, failed = 0, []
    t0 = time.perf_counter()
    for i, row in enumerate(todo, 1):
        try:
            pipeline.register_drawing(
                image_path=str((data_root / row["path"]).resolve()),
                category=row["category"] or UNLABELED,
                use_llm=False,
                copy_to_store=False,
                dxf_path=str((data_root / row["dxf_path"]).resolve()) if row["dxf_path"] else "",
                extra_metadata=row_metadata(row),
                strict=True,
            )
            added += 1
        except Exception as e:
            failed.append({"path": row["path"], "reason": f"{type(e).__name__}: {e}"})
        if i % PROGRESS_EVERY == 0:
            print(f"{i}/{len(todo)}장 처리, 실패 {len(failed)}, {time.perf_counter() - t0:.0f}초", flush=True)
    return {"added": added, "skipped": len(rows) - len(todo), "failed": failed}


def _first(ids, k: int = 5) -> str:
    ids = sorted(ids)
    return ", ".join(ids[:k]) + (" …" if len(ids) > k else "")


def _ocr_empty(meta: dict) -> bool:
    # 파이프라인이 텍스트 임베딩을 건너뛰는 조건(ocr_text.strip())과 같다.
    # shortcut: 메타데이터의 ocr_text는 앞 500자라, 앞 500자가 모두 공백인 글은 빈 글로 본다. 그런 OCR 글이 나오면 레코드 저장소의 전문으로 바꾼다
    return not str(meta.get("ocr_text", "")).strip()


def empty_ocr_by_source(image_meta: dict[str, dict]) -> Counter:
    """출처별 OCR 글이 빈 도면 수"""
    return Counter(m.get("source", "?") for m in image_meta.values() if _ocr_empty(m))


def verify(
    store_ids: dict[str, set[str]],
    image_meta: dict[str, dict],
    record_ids: set[str],
    rows: list[dict],
    *,
    gnn_enabled: bool,
    max_empty_ocr_rate: float = 0.01,
) -> list[str]:
    """R5의 채널 관문과 라이선스·출처·중복 manifest_path를 본다. 문제 목록(없으면 빈 목록)."""
    problems = []
    by_path = {r["path"]: r for r in rows}
    image_ids = store_ids["image"]

    # 이미지 컬렉션 = 레코드 저장소
    if image_ids - record_ids:
        problems.append(f"이미지 컬렉션에만 있는 id {len(image_ids - record_ids)}건: {_first(image_ids - record_ids)}")
    if record_ids - image_ids:
        problems.append(f"레코드 저장소에만 있는 id {len(record_ids - image_ids)}건: {_first(record_ids - image_ids)}")

    # 이미지 컬렉션 = 고른 매니페스트 행 (1:1, manifest_path로 대조)
    no_meta, no_license, unknown, wrong_source, wrong_license = [], [], [], [], []
    row_of: dict[str, dict] = {}
    for drawing_id, m in image_meta.items():
        if "manifest_path" not in m or "license" not in m:
            no_meta.append(drawing_id)
            continue
        if not m["license"]:
            no_license.append(drawing_id)
        row = by_path.get(m["manifest_path"])
        if row is None:
            unknown.append(drawing_id)
            continue
        row_of[drawing_id] = row
        if m.get("source") != row["source"]:
            wrong_source.append(drawing_id)
        if m["license"] and m["license"] != row["license"]:
            wrong_license.append(drawing_id)
    for label, ids in (
        ("manifest_path·license 없는 id", no_meta),
        ("license가 빈 id", no_license),
        ("매니페스트에 없는 manifest_path", unknown),
        ("source가 매니페스트와 다른 id", wrong_source),
        ("license가 매니페스트와 다른 id", wrong_license),
    ):
        if ids:
            problems.append(f"{label} {len(ids)}건: {_first(ids)}")

    paths = Counter(m["manifest_path"] for m in image_meta.values() if "manifest_path" in m)
    dup = [p for p, n in paths.items() if n > 1]
    if dup:
        problems.append(f"같은 manifest_path를 가진 id가 여럿인 경로 {len(dup)}개: {_first(dup)}")
    if len(image_ids) != len(rows):
        problems.append(f"이미지 컬렉션 {len(image_ids)}건, 고른 매니페스트 행 {len(rows)}행: 개수가 다르다")
    missing = set(by_path) - set(paths)
    if missing:
        problems.append(f"색인에 없는 매니페스트 행 {len(missing)}행: {_first(missing)}")

    # 텍스트 컬렉션 = OCR 글이 비지 않은 레코드
    want_text = {d for d, m in image_meta.items() if not _ocr_empty(m)}
    if want_text - store_ids["text"]:
        ids = want_text - store_ids["text"]
        problems.append(f"OCR 글이 있는데 텍스트 컬렉션에 없는 id {len(ids)}건: {_first(ids)}")
    if store_ids["text"] - want_text:
        ids = store_ids["text"] - want_text
        problems.append(f"OCR 글이 비었거나 레코드가 없는데 텍스트 컬렉션에 있는 id {len(ids)}건: {_first(ids)}")

    # 구조 컬렉션 = dxf_path가 있는 행 (채널을 껐으면 공집합)
    if gnn_enabled:
        want_gnn = {d for d, row in row_of.items() if row["dxf_path"]}
        if want_gnn - store_ids["gnn"]:
            ids = want_gnn - store_ids["gnn"]
            problems.append(f"dxf_path가 있는데 구조 컬렉션에 없는 id {len(ids)}건: {_first(ids)}")
        if store_ids["gnn"] - want_gnn:
            ids = store_ids["gnn"] - want_gnn
            problems.append(f"dxf_path가 없는데 구조 컬렉션에 있는 id {len(ids)}건: {_first(ids)}")
    elif store_ids["gnn"]:
        problems.append(f"구조 채널을 껐는데 구조 컬렉션에 id {len(store_ids['gnn'])}건: {_first(store_ids['gnn'])}")

    # synth는 표제란에 글이 반드시 있다. 빈 OCR이 많으면 OCR이 조용히 죽은 것이다
    n_synth = sum(r["source"] == "synth" for r in rows)
    empty_synth = empty_ocr_by_source(image_meta)["synth"]
    if n_synth and empty_synth / n_synth > max_empty_ocr_rate:
        problems.append(
            f"synth OCR 글이 빈 도면 {empty_synth}/{n_synth} ({empty_synth / n_synth:.1%})가 "
            f"문턱 {max_empty_ocr_rate:.1%}을 넘는다"
        )
    return problems


def _check(pipeline, rows: list[dict], *, gnn_enabled: bool, max_empty_ocr_rate: float = 0.01) -> list[str]:
    """색인을 고치지 않고 verify를 돌려 문제와 건수를 찍는다."""
    store = pipeline._vector_store
    ids = store.channel_ids()
    meta = store.image_metadata()
    record_ids = {r.drawing_id for r in pipeline.get_all_records()}
    problems = verify(ids, meta, record_ids, rows, gnn_enabled=gnn_enabled, max_empty_ocr_rate=max_empty_ocr_rate)
    for p in problems:
        print(f"문제: {p}")
    print(f"검증 문제 {len(problems)}건")
    print(
        f"건수: 이미지 {len(ids['image'])}, 텍스트 {len(ids['text'])}, 구조 {len(ids['gnn'])}, "
        f"레코드 {len(record_ids)}, 고른 행 {len(rows)}"
    )
    empty = empty_ocr_by_source(meta)
    print("OCR 글이 빈 도면: " + ", ".join(
        f"{s} {empty[s]}" for s in sorted({r['source'] for r in rows} | set(empty))
    ))
    # 실패 목록은 실행이 끝나면 사라지므로, 고른 행 가운데 색인에 없는 것을 실패로 센다
    indexed = {m.get("manifest_path") for m in meta.values()}
    failed = [r["path"] for r in rows if r["path"] not in indexed]
    print(f"failed {len(failed)}" + (f": {_first(failed, 10)}" if failed else ""))
    return problems


def _print_failed(failed: list[dict]) -> None:
    for f in failed:
        print(f"실패: {f['path']}: {f['reason']}")


def _time_only(make_pipeline, overrides: dict, rows: list[dict], sources: list[str], n: int,
               data_root: Path, need_gnn: bool) -> int:
    """출처마다 n장을 임시 저장소에 등록해 장당 시간을 내고, 그 저장소에 verify를 돌린다."""
    tmp = Path(tempfile.mkdtemp(prefix="build_index_"))
    pipeline = make_pipeline(**overrides, vector_store_dir=str(tmp), sqlite_db_path=str(tmp / "records.db"))
    require_components(pipeline, need_gnn=need_gnn)

    sample, failed, total_min = [], [], 0.0
    for source in sources:
        picked = [r for r in rows if r["source"] == source][:n]
        times = []
        for row in picked:
            t0 = time.perf_counter()
            failed += build(pipeline, [row], data_root, indexed=set())["failed"]
            times.append(time.perf_counter() - t0)
        sample += picked
        if not times:
            print(f"{source}: 고른 행 없음")
            continue
        per = statistics.median(times)
        count = sum(r["source"] == source for r in rows)
        total_min += per * count / 60
        print(
            f"{source}: {len(times)}장, 장당 중앙값 {per:.2f}초, 평균 {statistics.mean(times):.2f}초 "
            f"(첫 장 {times[0]:.2f}초, 모델 읽기 포함) → 고른 행 {count}장 예상 {per * count / 60:.1f}분",
            flush=True,
        )
    print(f"전체 예상 {total_min:.1f}분 (장당 중앙값 기준)")
    _print_failed(failed)
    # R5: 시간 재기는 synth N장 중 빈 OCR이 2장 이상일 때만 멈춘다. verify는 비율이 문턱을 넘어야(>) 문제로 본다
    n_synth = sum(r["source"] == "synth" for r in sample)
    problems = _check(pipeline, sample, gnn_enabled=need_gnn, max_empty_ocr_rate=1 / max(n_synth, 1))

    del pipeline
    gc.collect()
    try:
        shutil.rmtree(tmp)
    except OSError as e:  # Windows: chromadb·SQLite가 파일을 열어 둔다
        print(f"임시 폴더를 지우지 못함(결과에는 영향 없음): {tmp}: {e}")
    return 1 if problems or failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="매니페스트의 행으로 벡터DB 색인을 만든다")
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--sources", nargs="+", required=True)
    ap.add_argument("--splits", nargs="+", required=True)
    ap.add_argument("--source-limit", type=_source_limit, nargs="+", default=[], metavar="NAME=N",
                    help="출처마다 N행만 고정 seed로 뽑는다")
    ap.add_argument("--limit", type=int, default=0, help="앞에서 N행만")
    ap.add_argument("--time-only", type=int, default=0, metavar="N", help="출처마다 N장을 임시 저장소에서 잰다")
    ap.add_argument("--reset", action="store_true", help="레코드 저장소와 벡터DB를 비우고 시작한다")
    ap.add_argument("--verify", action="store_true", help="색인을 고치지 않고 검증만 한다")
    ap.add_argument("--no-gnn", action="store_true", help="구조 채널을 끈다")
    args = ap.parse_args(argv)
    limits = dict(args.source_limit)
    unknown = sorted(set(limits) - set(args.sources))
    if unknown:
        ap.error(f"--source-limit의 출처가 --sources에 없다: {', '.join(unknown)}")

    from config.settings import settings
    from core import dependencies

    data_root = args.data_root.resolve()
    rows = limit_per_source(load_rows(data_root / "manifest.csv", args.sources, args.splits), limits)
    if args.limit:
        rows = rows[:args.limit]
    print(f"고른 행 {len(rows)}행: " + ", ".join(
        f"{s} {n}" for s, n in sorted(Counter(r["source"] for r in rows).items())
    ), flush=True)

    need_gnn = not args.no_gnn
    overrides = {"ocr_fast_mode": True, "gnn_device": "cpu"}
    if args.no_gnn:
        overrides["gnn_model"] = ""

    if args.time_only:
        return _time_only(dependencies.make_pipeline, overrides, rows, args.sources, args.time_only,
                          data_root, need_gnn)

    if args.verify:
        pipeline = dependencies.make_pipeline(**overrides)
        return 1 if _check(pipeline, rows, gnn_enabled=need_gnn) else 0

    if args.reset:
        # 파이프라인이 records.db를 열기 전에 지운다(Windows는 연 파일을 못 지운다)
        store_dir = Path(settings.chroma_persist_dir)
        db = Path(settings.sqlite_db_path) if settings.sqlite_db_path else store_dir / "records.db"
        # WAL 모드라 곁 파일도 지운다. 남은 -wal은 새 records.db에 옛 페이지를 되살릴 수 있다
        for p in (db, db.with_name(db.name + "-wal"), db.with_name(db.name + "-shm"), store_dir / "records.json"):
            p.unlink(missing_ok=True)
        # 다른 모델로 만든 색인이면 파이프라인의 VectorStore(expected=…)가 IndexModelMismatch를 내므로,
        # 모델 대조 없이 열어 먼저 비운다. 경로는 make_pipeline이 넘기는 값, 컬렉션 이름은 파이프라인과 같은 기본값
        from core.vector_store import VectorStore
        VectorStore(persist_dir=str(settings.chroma_persist_dir), expected=None).reset()
    pipeline = dependencies.make_pipeline(**overrides)
    require_components(pipeline, need_gnn=need_gnn)
    if args.reset:
        pipeline._vector_store.reset()

    t0 = time.perf_counter()
    result = build(pipeline, rows, data_root, indexed=indexed_paths(pipeline))
    print(
        f"등록 {result['added']}, 건너뜀 {result['skipped']}, 실패 {len(result['failed'])}, "
        f"{time.perf_counter() - t0:.0f}초",
        flush=True,
    )
    _print_failed(result["failed"])
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
