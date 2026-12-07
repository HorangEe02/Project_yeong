"""저장된 OCR 글에서 메타데이터를 다시 뽑는 스크립트(scripts/reextract_metadata.py)."""

from scripts.reextract_metadata import reextract
from tests.test_ocr import SYNTH_OCR_TEXT


def _record(**fields):
    return {"ocr_text": "", "file_name": "a.png", "part_numbers": [], "materials": [],
            "title_block_data": {}, "revision": 1, "registered_at": "2026-12-06T00:00:00", **fields}


# 고치기 전 코드가 flange_00003.png에 남긴 값
BROKEN = _record(
    ocr_text=SYNTH_OCR_TEXT,
    file_name="flange_00003.png",
    part_numbers=["DATE", "FLA-00003", "SCM440", "SHEET1", "SUS304", "00003", "PCD94", "SS400", "NAME"],
    materials=["SCALE", "A6061", "SS400", "SCM440", "S45C", "SUS304"],
    title_block_data={"drawing_number": "DATE", "part_name": "FLANGE", "material": "SCALE"},
    revision=729,
)


def test_record_left_by_the_old_parser_is_repaired():
    new = reextract({"d1": BROKEN})["d1"]
    assert new["part_numbers"] == ["SYN-FLA-00003"]
    assert new["materials"][0] == "SS400"
    assert sorted(new["materials"]) == ["A6061", "S45C", "SCM440", "SS400", "SUS304"]
    assert new["title_block_data"] == {
        "drawing_number": "SYN-FLA-00003", "part_name": "FLANGE", "material": "SS400",
        "scale": "1:1", "date": "2024-04-01",
    }
    assert new["revision"] == 1


def test_repaired_record_does_not_change_again():
    repaired = {**BROKEN, **reextract({"d1": BROKEN})["d1"]}
    assert reextract({"d1": repaired}) == {}


def test_title_block_without_a_label_as_value_is_kept():
    """표제란 글은 저장돼 있지 않으므로, 오류의 흔적이 없는 표제란 값은 다시 읽지 않는다."""
    rec = _record(ocr_text="FIGURE 130\nTM9-1710", part_numbers=["FIGURE130", "TM9-1710"],
                  title_block_data={"drawing_number": "FIGURE130"})
    assert reextract({"d1": rec}) == {}


def test_revision_follows_registration_order():
    """같은 번호가 또 나오면 나중에 등록한 쪽이 다음 개정이다 (딕셔너리 순서와 무관)."""
    later = _record(ocr_text="AB-12345", part_numbers=["AB-12345"], registered_at="2026-12-06T00:00:02")
    first = _record(ocr_text="AB-12345", part_numbers=["AB-12345"], registered_at="2026-12-06T00:00:01", revision=7)
    changes = reextract({"later": later, "first": first})
    assert changes == {"first": {"revision": 1}, "later": {"revision": 2}}


def test_text_without_a_number_falls_back_to_the_file_name():
    rec = _record(ocr_text="일반 텍스트", file_name="ucp204.png")
    assert reextract({"d1": rec}) == {"d1": {"part_numbers": ["UCP204"]}}


def test_stored_title_block_value_wins_over_the_whole_page():
    """남은 값은 표제란만 OCR한 결과다. 전체 글에서 읽은 값은 버린 칸만 채운다."""
    rec = _record(ocr_text="NAME\nSOMETHING ELSE\nDRAWN BY\nLEE\nMATERIAL: SS400",
                  title_block_data={"part_name": "FLANGE", "drawn_by": "KIM", "material": "SCALE"})
    assert reextract({"d1": rec})["d1"]["title_block_data"] == {
        "part_name": "FLANGE", "drawn_by": "KIM", "material": "SS400",
    }


class _FakeVectors:
    calls: list = []
    fail = False

    def __init__(self, persist_dir):
        pass

    def update_metadata(self, drawing_id, changes):
        if _FakeVectors.fail:
            raise RuntimeError("chroma down")
        _FakeVectors.calls.append((drawing_id, changes))


def test_apply_writes_only_the_changed_columns_and_survives_a_crash(tmp_path, monkeypatch):
    import sqlite3

    from config.settings import settings
    from core.record_store import RecordStore
    from scripts.reextract_metadata import main

    db = str(tmp_path / "records.db")
    monkeypatch.setattr(settings, "sqlite_db_path", db)
    monkeypatch.setattr("core.vector_store.VectorStore", _FakeVectors)
    monkeypatch.setattr(_FakeVectors, "calls", [])
    RecordStore(db_path=db).add("d1", {**BROKEN, "description": "손으로 쓴 설명"})
    con = sqlite3.connect(db)
    con.execute("UPDATE drawings SET dimensions = NULL")  # 손대지 않는 칸은 NULL이어도 그대로 남아야 한다
    con.commit()

    # 벡터 쪽에서 멈추면 기록도 그대로여야, 다시 돌렸을 때 같은 도면을 또 고친다
    monkeypatch.setattr(_FakeVectors, "fail", True)
    try:
        main(["--apply"])
    except RuntimeError:
        pass
    assert RecordStore(db_path=db).get("d1")["part_numbers"] == BROKEN["part_numbers"]

    monkeypatch.setattr(_FakeVectors, "fail", False)
    assert main(["--apply"]) == 0
    assert _FakeVectors.calls == [("d1", {"part_numbers": ["SYN-FLA-00003"]})]
    row = con.execute("SELECT part_numbers, revision, description, dimensions FROM drawings").fetchone()
    assert row == ('["SYN-FLA-00003"]', 1, "손으로 쓴 설명", None)
    assert main(["--apply"]) == 0
    assert len(_FakeVectors.calls) == 1  # 두 번째에는 바뀔 것이 없다


def test_shared_secondary_number_is_not_a_revision():
    """맨 앞 번호가 다르면, 부품표의 부품이나 OCR 잡음이 겹쳐도 다른 도면이다."""
    a = _record(ocr_text="AB-12345\nOC0", part_numbers=["AB-12345", "OC0"], registered_at="2026-12-06T00:00:01")
    b = _record(ocr_text="CD-67890\nOC0", part_numbers=["CD-67890", "OC0"], registered_at="2026-12-06T00:00:02")
    assert reextract({"a": a, "b": b}) == {}
