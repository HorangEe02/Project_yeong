"""매니페스트 기반 색인 구축 스크립트(scripts/build_index.py)."""

import csv
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from scripts.build_index import (
    build, indexed_paths, limit_per_source, load_rows, main, require_components, row_metadata, verify,
)

HEADER = ["path", "source", "source_id", "source_url", "license", "raw_label",
          "category", "split", "group", "dxf_path"]


def _row(path, source="synth", split="train", category="shafts", license="own", dxf_path=""):
    return {"path": path, "source": source, "source_id": Path(path).stem, "source_url": "",
            "license": license, "raw_label": "", "category": category, "split": split,
            "group": "g", "dxf_path": dxf_path}


def _write_manifest(root: Path, rows: list[dict]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = root / "manifest.csv"
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
        w.writerows(rows)
    return path


# ─────────────────────────────────────────────
# 매니페스트 읽기
# ─────────────────────────────────────────────

def test_require_components_names_what_is_off():
    no_det = SimpleNamespace(_detector=None, _classifier=object(), _gnn_embedder=object())
    with pytest.raises(RuntimeError, match="탐지기"):
        require_components(no_det, need_gnn=True)

    no_gnn = SimpleNamespace(_detector=object(), _classifier=object(), _gnn_embedder=None)
    require_components(no_gnn, need_gnn=False)
    with pytest.raises(RuntimeError, match="구조 임베더"):
        require_components(no_gnn, need_gnn=True)


def test_load_rows_filters_source_and_split(tmp_path):
    csv_path = _write_manifest(tmp_path, [
        _row("images/synth/a/a_1.png", split="train"),
        _row("images/synth/a/a_2.png", split="test"),
        _row("images/archive_tm/b/b_1.png", source="archive_tm", split="val", category="", license="PD"),
        _row("images/synth_layout/c/c_1.png", source="synth_layout", split="train", category=""),
    ])
    rows = load_rows(csv_path, ["synth", "archive_tm"], ["train", "val"])
    assert [r["path"] for r in rows] == ["images/synth/a/a_1.png", "images/archive_tm/b/b_1.png"]


@pytest.mark.parametrize("field", ["license", "source"])
def test_load_rows_rejects_missing_license(tmp_path, field):
    bad = _row("images/synth/a/a_2.png")
    bad[field] = ""
    csv_path = _write_manifest(tmp_path, [_row("images/synth/a/a_1.png"), bad])
    with pytest.raises(ValueError, match=field):
        load_rows(csv_path, ["synth"], ["train"])


@pytest.mark.parametrize("path", [
    "images/synth/MiSUMi/a.png", "images/synth/grabcad_x/a.png", "images/synth/a/nsk_6204.png",
    "images/synth/PartCommunity/a.png",
])
def test_load_rows_rejects_banned_marker(tmp_path, path):
    csv_path = _write_manifest(tmp_path, [_row(path)])
    with pytest.raises(ValueError, match="금지"):
        load_rows(csv_path, ["synth"], ["train"])


def test_row_metadata_fields():
    row = _row("images/synth/a/a_1.png", split="val")
    row["source_url"] = "https://example.org/a"
    assert row_metadata(row) == {
        "source": "synth", "license": "own", "source_url": "https://example.org/a",
        "source_id": "a_1", "split": "val", "manifest_path": "images/synth/a/a_1.png",
    }


# ─────────────────────────────────────────────
# 등록
# ─────────────────────────────────────────────

def test_build_passes_manifest_metadata_and_dxf(tmp_path):
    pipeline = MagicMock()
    synth = _row("images/synth/a/a_1.png", dxf_path="dxf/synth/a/a_1.dxf")
    archive = _row("images/archive_tm/b/b_1.png", source="archive_tm", category="", license="PD")

    result = build(pipeline, [synth, archive], tmp_path / "data", indexed=set())

    assert result == {"added": 2, "skipped": 0, "failed": []}
    first, second = (c.kwargs for c in pipeline.register_drawing.call_args_list)
    assert first["use_llm"] is False and first["copy_to_store"] is False and first["strict"] is True
    assert Path(first["image_path"]).is_absolute()
    assert Path(first["image_path"]) == (tmp_path / "data" / synth["path"]).resolve()
    assert Path(first["dxf_path"]) == (tmp_path / "data" / synth["dxf_path"]).resolve()
    assert first["extra_metadata"] == row_metadata(synth)
    assert first["category"] == "shafts"
    assert second["dxf_path"] == ""
    assert second["extra_metadata"] == row_metadata(archive)


def test_unlabeled_rows_get_unlabeled_category(tmp_path):
    pipeline = MagicMock()
    build(pipeline, [_row("images/archive_tm/b/b_1.png", source="archive_tm", category="")],
          tmp_path, indexed=set())
    assert pipeline.register_drawing.call_args.kwargs["category"] == "unlabeled"


def test_build_skips_only_rows_in_both_stores(tmp_path):
    pipeline = MagicMock()
    rows = [_row("images/synth/a/a_1.png"), _row("images/synth/a/a_2.png")]
    result = build(pipeline, rows, tmp_path, indexed={"images/synth/a/a_1.png"})
    assert result["skipped"] == 1 and result["added"] == 1
    pipeline.register_drawing.assert_called_once()
    assert pipeline.register_drawing.call_args.kwargs["extra_metadata"]["manifest_path"] == "images/synth/a/a_2.png"

    # 이미지 컬렉션에만 있는 id(레코드 저장 전에 죽은 행), 레코드 저장소에만 있는 id는 지우고 집합에서 뺀다
    store = MagicMock()
    store._vector_store.image_metadata.return_value = {
        "both": {"manifest_path": "images/synth/a/a_1.png"},
        "image_only": {"manifest_path": "images/synth/a/a_2.png"},
    }
    store.get_all_records.return_value = [SimpleNamespace(drawing_id="both"),
                                          SimpleNamespace(drawing_id="record_only")]
    assert indexed_paths(store) == {"images/synth/a/a_1.png"}
    deleted = sorted(c.args[0] for c in store.delete_drawing.call_args_list)
    assert deleted == ["image_only", "record_only"]


def test_build_records_failures_and_continues(tmp_path):
    pipeline = MagicMock()
    pipeline.register_drawing.side_effect = [None, RuntimeError("OCR 고장"), None]
    rows = [_row(f"images/synth/a/a_{i}.png") for i in range(3)]
    result = build(pipeline, rows, tmp_path, indexed=set())
    assert result["added"] == 2
    assert pipeline.register_drawing.call_count == 3
    assert len(result["failed"]) == 1
    assert result["failed"][0]["path"] == "images/synth/a/a_1.png"
    assert "OCR 고장" in result["failed"][0]["reason"]


# ─────────────────────────────────────────────
# 검증 (R5 채널 관문)
# ─────────────────────────────────────────────

def _index_of(rows, ocr=lambda row: "TITLE"):
    """rows를 빠짐없이 바르게 넣은 색인: (store_ids, image_meta, record_ids)"""
    by_id = {f"id{i}": r for i, r in enumerate(rows)}
    meta = {i: {**row_metadata(r), "file_name": Path(r["path"]).name, "ocr_text": ocr(r)}
            for i, r in by_id.items()}
    store = {
        "image": set(by_id),
        "text": {i for i, m in meta.items() if m["ocr_text"].strip()},
        "gnn": {i for i, r in by_id.items() if r["dxf_path"]},
    }
    return store, meta, set(by_id)


ROWS = [
    _row("images/synth/a/a_1.png", dxf_path="dxf/synth/a/a_1.dxf"),
    _row("images/synth/a/a_2.png", dxf_path="dxf/synth/a/a_2.dxf"),
    _row("images/archive_tm/b/b_1.png", source="archive_tm", category="", license="PD"),
]


def _problems(store, meta, records, rows=ROWS, gnn_enabled=True):
    return "\n".join(verify(store, meta, records, rows, gnn_enabled=gnn_enabled))


def test_verify_flags_record_not_in_manifest_and_missing_license():
    store, meta, records = _index_of(ROWS)
    assert verify(store, meta, records, ROWS, gnn_enabled=True) == []

    store, meta, records = _index_of(ROWS)
    meta["id0"]["manifest_path"] = "images/synth/z/unknown.png"
    assert "매니페스트에 없는 manifest_path" in _problems(store, meta, records)

    store, meta, records = _index_of(ROWS)
    meta["id0"]["license"] = ""
    assert "license가 빈 id" in _problems(store, meta, records)

    store, meta, records = _index_of(ROWS)
    meta["id1"] = {"_placeholder": "true"}  # 메타데이터 없이 넣은 도면
    assert "manifest_path·license 없는 id" in _problems(store, meta, records)

    store, meta, records = _index_of(ROWS)
    meta["id0"]["source"] = "archive_tm"
    assert "source가 매니페스트와 다른 id" in _problems(store, meta, records)

    store, meta, records = _index_of(ROWS)
    meta["dup"] = dict(meta["id0"])
    store["image"].add("dup")
    store["text"].add("dup")
    store["gnn"].add("dup")
    records.add("dup")
    found = _problems(store, meta, records)
    assert "같은 manifest_path를 가진 id가 여럿" in found
    assert "개수가 다르다" in found

    store, meta, records = _index_of(ROWS[:2])
    found = _problems(store, meta, records)
    assert "개수가 다르다" in found
    assert "색인에 없는 매니페스트 행 1행" in found


def test_verify_flags_missing_text_or_gnn_channel():
    store, meta, records = _index_of(ROWS)
    store["text"].discard("id0")
    assert "OCR 글이 있는데 텍스트 컬렉션에 없는 id" in _problems(store, meta, records)

    store, meta, records = _index_of(ROWS)
    store["gnn"].discard("id1")
    assert "dxf_path가 있는데 구조 컬렉션에 없는 id" in _problems(store, meta, records)

    store, meta, records = _index_of(ROWS)
    assert "구조 채널을 껐는데" in _problems(store, meta, records, gnn_enabled=False)
    store["gnn"] = set()
    assert verify(store, meta, records, ROWS, gnn_enabled=False) == []

    store, meta, records = _index_of(ROWS, ocr=lambda r: "  \n" if r["source"] == "archive_tm" else "TITLE")
    assert "id2" not in store["text"]
    assert verify(store, meta, records, ROWS, gnn_enabled=True) == []


def test_verify_flags_store_and_sqlite_id_mismatch():
    store, meta, records = _index_of(ROWS)
    records.discard("id0")
    assert "이미지 컬렉션에만 있는 id" in _problems(store, meta, records)

    store, meta, records = _index_of(ROWS)
    records.add("ghost")
    assert "레코드 저장소에만 있는 id" in _problems(store, meta, records)


def test_verify_flags_empty_ocr_rate():
    synth = [_row(f"images/synth/a/a_{i}.png") for i in range(200)]
    archive = [_row(f"images/archive_tm/b/b_{i}.png", source="archive_tm", category="", license="PD")
               for i in range(5)]
    rows = synth + archive

    def empty_first(k):
        empty = {r["path"] for r in synth[:k]} | {r["path"] for r in archive}
        return lambda r: "" if r["path"] in empty else "TITLE"

    store, meta, records = _index_of(rows, ocr=empty_first(3))
    found = verify(store, meta, records, rows, gnn_enabled=True)
    assert len(found) == 1 and "synth" in found[0] and "3/200" in found[0]

    store, meta, records = _index_of(rows, ocr=empty_first(2))
    assert verify(store, meta, records, rows, gnn_enabled=True) == []


# ─────────────────────────────────────────────
# --reset
# ─────────────────────────────────────────────

def test_reset_removes_sqlite_and_legacy_json(tmp_path, monkeypatch):
    from config.settings import settings

    vs_dir = tmp_path / "vector_store"
    vs_dir.mkdir()
    db, legacy = vs_dir / "records.db", vs_dir / "records.json"
    db.write_bytes(b"db")
    legacy.write_text("{}")
    monkeypatch.setattr(settings, "chroma_persist_dir", vs_dir)
    monkeypatch.setattr(settings, "sqlite_db_path", str(db))
    data_root = tmp_path / "datasets"
    _write_manifest(data_root, [_row("images/synth/a/a_1.png")])

    calls = []
    pipeline = MagicMock()
    pipeline._vector_store.image_metadata.return_value = {}
    pipeline._vector_store.reset.side_effect = lambda: calls.append("reset")
    pipeline.get_all_records.return_value = []

    def fake_make_pipeline(**overrides):
        calls.append(("make", db.exists(), legacy.exists()))
        return pipeline

    with patch("core.dependencies.make_pipeline", side_effect=fake_make_pipeline):
        rc = main(["--data-root", str(data_root), "--sources", "synth", "--splits", "train", "--reset"])

    assert rc == 0
    assert calls == [("make", False, False), "reset"]
    pipeline.register_drawing.assert_called_once()


def test_reset_clears_index_built_with_other_model(tmp_path, monkeypatch):
    """--reset은 다른 모델로 만든 색인(IndexModelMismatch)도 비운다. 실제 Chroma를 쓴다"""
    import numpy as np

    from config.settings import settings
    from core.vector_store import VectorStore

    def model(name):
        return {c: {"model": name, "revision": "r", "dim": 4} for c in ("image", "text", "gnn")}

    vs_dir = tmp_path / "vector_store"
    old = VectorStore(str(vs_dir), expected=model("A"))
    v = np.ones(4, dtype=np.float32)
    old.add_drawing("old1", image_embedding=v, text_embedding=v, gnn_embedding=v, metadata={"file_path": "x"})
    del old
    monkeypatch.setattr(settings, "chroma_persist_dir", vs_dir)
    monkeypatch.setattr(settings, "sqlite_db_path", str(vs_dir / "records.db"))
    data_root = tmp_path / "datasets"
    _write_manifest(data_root, [_row("images/synth/a/a_1.png")])

    pipeline = MagicMock()
    pipeline.get_all_records.return_value = []

    def fake_make_pipeline(**overrides):
        pipeline._vector_store = VectorStore(str(vs_dir), expected=model("B"))
        return pipeline

    with patch("core.dependencies.make_pipeline", side_effect=fake_make_pipeline):
        rc = main(["--data-root", str(data_root), "--sources", "synth", "--splits", "train", "--reset"])

    assert rc == 0
    assert pipeline._vector_store.channel_ids() == {"image": set(), "text": set(), "gnn": set()}
    pipeline.register_drawing.assert_called_once()


# ─────────────────────────────────────────────
# --time-only
# ─────────────────────────────────────────────

@pytest.mark.parametrize("n_empty,want_rc", [(1, 0), (2, 1)])
def test_time_only_stops_at_two_empty_synth_ocr(tmp_path, monkeypatch, n_empty, want_rc, capsys):
    """R5: 시간 재기의 synth N장 중 OCR 글이 빈 것이 2장 이상일 때만 문제다"""
    from scripts import build_index

    rows = [_row(f"images/synth/a/a_{i}.png") for i in range(10)]
    store, meta, records = _index_of(rows, ocr=lambda r: "" if r in rows[:n_empty] else "TITLE")
    pipeline = MagicMock()
    pipeline._vector_store.channel_ids.return_value = store
    pipeline._vector_store.image_metadata.return_value = meta
    pipeline.get_all_records.return_value = [SimpleNamespace(drawing_id=d) for d in records]
    tmp = tmp_path / "t"
    tmp.mkdir()
    monkeypatch.setattr(build_index.tempfile, "mkdtemp", lambda prefix: str(tmp))

    rc = build_index._time_only(lambda **kw: pipeline, {}, rows, ["synth"], 10, tmp_path, False)

    assert rc == want_rc
    assert ("synth OCR 글이 빈 도면" in capsys.readouterr().out) is bool(want_rc)


# ─────────────────────────────────────────────
# --source-limit
# ─────────────────────────────────────────────

SYNTH5 = [_row(f"images/synth/a/a_{i}.png") for i in range(5)]
ARCHIVE20 = [_row(f"images/archive_tm/b/b_{i:02d}.png", source="archive_tm", category="", license="PD")
             for i in range(20)]


def test_limit_per_source_is_deterministic_sample():
    import random

    rows = [r for pair in zip(ARCHIVE20[:5], SYNTH5) for r in pair] + ARCHIVE20[5:]
    got = limit_per_source(rows, {"archive_tm": 7})
    assert [r for r in got if r["source"] == "synth"] == SYNTH5
    assert sum(r["source"] == "archive_tm" for r in got) == 7
    assert limit_per_source(rows, {"archive_tm": 7}) == got
    assert got == [r for r in rows if r in got]

    shuffled = rows[:]
    random.Random(1).shuffle(shuffled)
    assert {r["path"] for r in limit_per_source(shuffled, {"archive_tm": 7})} == {r["path"] for r in got}


def test_limit_per_source_keeps_all_when_fewer():
    rows = SYNTH5 + ARCHIVE20
    assert limit_per_source(rows, {"archive_tm": 20}) == rows
    assert limit_per_source(rows, {"archive_tm": 50}) == rows
    assert limit_per_source(rows, {}) == rows


def test_limit_per_source_is_not_a_head_cut():
    got = {r["path"] for r in limit_per_source(ARCHIVE20, {"archive_tm": 7})}
    head = {r["path"] for r in sorted(ARCHIVE20, key=lambda r: r["path"])[:7]}
    assert len(got) == 7 and got != head


def test_source_limit_argument_reaches_build_and_verify(tmp_path):
    data_root = tmp_path / "datasets"
    _write_manifest(data_root, SYNTH5 + ARCHIVE20)
    args = ["--data-root", str(data_root), "--sources", "synth", "archive_tm", "--splits", "train",
            "--source-limit", "archive_tm=3"]
    pipeline = MagicMock()
    pipeline._vector_store.image_metadata.return_value = {}
    pipeline.get_all_records.return_value = []
    checked = []

    def fake_check(_pipeline, rows, **kw):
        checked.extend(rows)
        return []

    with patch("core.dependencies.make_pipeline", return_value=pipeline),          patch("scripts.build_index._check", side_effect=fake_check):
        assert main(args) == 0
        assert main(args + ["--verify"]) == 0

    built = {c.kwargs["extra_metadata"]["manifest_path"] for c in pipeline.register_drawing.call_args_list}
    assert len(built) == 8
    assert sum("archive_tm" in p for p in built) == 3
    assert built == {r["path"] for r in checked}


@pytest.mark.parametrize("value", ["archive_tm", "archive_tm=abc", "archive_tm=0", "archive_tm=-1", "nope=3"])
def test_source_limit_rejects_bad_value(tmp_path, value):
    data_root = tmp_path / "datasets"
    _write_manifest(data_root, SYNTH5 + ARCHIVE20)
    with patch("core.dependencies.make_pipeline") as make:
        with pytest.raises(SystemExit) as exc:
            main(["--data-root", str(data_root), "--sources", "synth", "archive_tm", "--splits", "train",
                  "--source-limit", value, "--verify"])
    assert exc.value.code == 2
    make.assert_not_called()
