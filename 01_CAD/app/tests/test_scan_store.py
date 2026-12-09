"""사진 스캔 저장소 테스트: 폴더 하나에 original.jpg, clean.png, meta.json"""

from __future__ import annotations

import io
import json
import re
from unittest.mock import Mock

import cv2
import numpy as np
import pytest
from PIL import Image

from core import scan_store
from core.scan_store import (
    InvalidCorners,
    ScanNotFound,
    ScanStateError,
    create_scan,
    delete_scan,
    drop_images,
    read_meta,
    reclean,
    safe_stem,
    set_status,
    sweep,
    valid_quad,
)


def photo_bytes(w=1200, h=900, paper=True, fmt="JPEG") -> bytes:
    img = np.full((h, w, 3), 40, np.uint8)  # 어두운 책상
    if paper:
        cv2.rectangle(img, (150, 100), (w - 150, h - 100), (235, 235, 235), -1)  # 종이
        cv2.line(img, (300, 300), (w - 300, 300), (30, 30, 30), 3)  # 잉크
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, fmt)
    return buf.getvalue()


def fake(root, status, created, images=True) -> str:
    """meta.json(과 빈 그림 파일 둘)을 든 스캔 폴더를 만들어 ID를 돌려준다."""
    scan_id = f"{len(list(root.iterdir())) if root.exists() else 0:032x}"
    d = root / scan_id
    d.mkdir(parents=True)
    (d / "meta.json").write_text(
        json.dumps({"scan_id": scan_id, "status": status, "created": created}), encoding="utf-8"
    )
    if images:
        (d / "original.jpg").write_bytes(b"")
        (d / "clean.png").write_bytes(b"")
    return scan_id


@pytest.fixture
def root(tmp_path):
    return tmp_path / "스캔 폴더"


@pytest.fixture
def scan(root, tmp_path):
    src = tmp_path / "찍은 사진.jpg"
    src.write_bytes(photo_bytes())
    return create_scan(root, src, "도면 A-1.jpg")


def test_safe_stem():
    assert safe_stem("../../etc/passwd.png") == "passwd"
    assert safe_stem("C:\\Users\\x\\도면 A-1.jpg") == "도면_A-1"
    assert safe_stem("...png") == "photo"
    assert safe_stem("CON.png") == "_CON"  # Windows 예약 이름
    assert len(safe_stem("a" * 200 + ".png")) == 80


def test_valid_quad():
    whole = [[0, 0], [100, 0], [100, 50], [0, 50]]
    assert valid_quad(whole, 100, 50)
    assert not valid_quad(whole[::-1], 100, 50)  # 반시계
    assert not valid_quad([[0, 0], [100, 50], [100, 0], [0, 50]], 100, 50)  # 꼬임
    assert not valid_quad(whole[:3], 100, 50)
    assert not valid_quad([[0, 0], [float("nan"), 0], [100, 50], [0, 50]], 100, 50)
    assert not valid_quad([[0, 0], [101, 0], [100, 50], [0, 50]], 100, 50)  # 그림 밖
    assert not valid_quad([[0, 0], [5, 0], [5, 5], [0, 5]], 100, 50)  # 넓이 1% 미만(25 < 50)
    assert not valid_quad([[0, 0], [10**400, 0], [100, 50], [0, 50]], 100, 50)  # 아주 큰 정수


def test_create_scan_writes_three_files(root, tmp_path):
    src = tmp_path / "찍은 사진.jpg"
    src.write_bytes(photo_bytes())
    meta = create_scan(root, src, "도면 A-1.jpg")
    d = root / meta["scan_id"]
    assert sorted(p.name for p in d.iterdir()) == ["clean.png", "meta.json", "original.jpg"]
    assert re.fullmatch(r"[0-9a-f]{32}", meta["scan_id"])
    assert (meta["status"], meta["file_stem"], meta["drawing_id"]) == ("cleaned", "도면_A-1", "")
    assert (meta["width"], meta["height"]) == (1200, 900)
    assert meta["paper_found"] is True and len(meta["corners"]) == 4
    assert read_meta(root, meta["scan_id"]) == meta


def test_no_paper_photo_still_makes_scan(root, tmp_path):
    src = tmp_path / "p.jpg"
    src.write_bytes(photo_bytes(paper=False))
    meta = create_scan(root, src, "p.jpg")
    assert meta["paper_found"] is False
    assert meta["corners"] == [[0, 0], [1200, 0], [1200, 900], [0, 900]]  # 값은 find_paper가 주는 그대로 견준다
    assert (root / meta["scan_id"] / "clean.png").exists()


def test_create_scan_unreadable_leaves_nothing(root, tmp_path):
    src = tmp_path / "x.jpg"
    src.write_bytes(b"not an image")
    with pytest.raises(ValueError):
        create_scan(root, src, "x.jpg")
    assert not root.exists() or list(root.iterdir()) == []


def test_create_scan_failure_after_mkdir_removes_folder(root, tmp_path, monkeypatch):
    src = tmp_path / "p.jpg"
    src.write_bytes(photo_bytes())
    monkeypatch.setattr(scan_store.scan_cleanup, "clean_photo", Mock(side_effect=RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        create_scan(root, src, "p.jpg")
    assert list(root.iterdir()) == []


def test_reclean_uses_given_corners(root, scan):
    quad = [[0, 0], [1200, 0], [1200, 900], [0, 900]]
    meta = reclean(root, scan["scan_id"], quad)
    assert meta["corners"] == quad and meta["paper_found"] is True
    assert Image.open(root / scan["scan_id"] / "clean.png").size == (1200, 900)


def test_reclean_rejects_bad_quad_and_keeps_meta(root, scan):
    with pytest.raises(InvalidCorners):
        reclean(root, scan["scan_id"], [[0, 0], [0, 900], [1200, 900], [1200, 0]])
    assert read_meta(root, scan["scan_id"]) == scan


def test_corrupt_meta_is_not_found(root, scan):
    (root / scan["scan_id"] / "meta.json").write_text("{깨짐", encoding="utf-8")
    with pytest.raises(ScanNotFound):
        read_meta(root, scan["scan_id"])


def test_drop_images_keeps_meta(root, scan):
    drop_images(root, scan["scan_id"])
    drop_images(root, scan["scan_id"])  # 두 번째는 조용히
    assert [p.name for p in (root / scan["scan_id"]).iterdir()] == ["meta.json"]


def test_reclean_only_when_cleaned(root, scan):
    set_status(root, scan["scan_id"], "registered", drawing_id="d1")
    with pytest.raises(ScanStateError):
        reclean(root, scan["scan_id"], [[0, 0], [1200, 0], [1200, 900], [0, 900]])


def test_reclean_busy_file_is_state_error(root, scan, monkeypatch):
    monkeypatch.setattr(scan_store.os, "replace", Mock(side_effect=PermissionError()))
    with pytest.raises(ScanStateError):
        reclean(root, scan["scan_id"], [[0, 0], [1200, 0], [1200, 900], [0, 900]])


@pytest.mark.parametrize("bad", ["", "abc", "../" + "a" * 29, "A" * 32, "g" * 32, "a" * 33])
def test_bad_ids_are_not_found(root, bad):
    with pytest.raises(ScanNotFound):
        read_meta(root, bad)


def test_set_status_and_delete(root, scan):
    assert set_status(root, scan["scan_id"], "registered", drawing_id="d1")["drawing_id"] == "d1"
    with pytest.raises(ValueError):
        set_status(root, scan["scan_id"], "done")
    delete_scan(root, scan["scan_id"])
    delete_scan(root, scan["scan_id"])  # 두 번째는 조용히
    assert not (root / scan["scan_id"]).exists()


def test_sweep_removes_only_what_is_safe(root):
    now, day = 1_000_000.0, 24 * 3600
    a = fake(root, "cleaned", now - day - 1)  # 등록 안 하고 하루 넘음 → 지운다
    b = fake(root, "cleaned", now - 10)
    c = fake(root, "registering", now - 9 * day)  # 등록 중에 죽은 것 → 둔다
    d = fake(root, "registered", now - 9 * day)  # 정리본으로 등록, 원본이 들어 있다 → 둔다
    t = fake(root, "registered", now - day - 1, images=False)  # 원본으로 등록하고 남긴 meta → 지운다
    u = fake(root, "registered", now - 10, images=False)
    (root / "메모").mkdir()
    (root / ("e" * 32)).mkdir()  # 우리 것이 아니거나 meta가 없는 폴더
    assert sweep(root, now=now) == 2
    assert sorted(p.name for p in root.iterdir()) == sorted([b, c, d, u, "메모", "e" * 32])
    assert sweep(root / "없는 폴더") == 0


def test_vector_state_defaults_to_none(root, scan):
    assert scan_store.vector_state(read_meta(root, scan["scan_id"])) == "none"
    assert scan_store.vector_state({"vector": "x"}) == "none"


def test_set_and_clear_vector(root, scan):
    sid = scan["scan_id"]
    assert scan_store.vector_state(scan_store.set_vector(root, sid, {"state": "queued"})) == "queued"
    d = scan_store.vector_dir(root, sid)
    d.mkdir()
    (d / "vector.svg").write_text("<svg/>", encoding="utf-8")
    meta = scan_store.clear_vector(root, sid)
    assert "vector" not in meta and not d.exists() and read_meta(root, sid) == meta
    assert scan_store.clear_vector(root, sid) == meta  # 두 번 불러도 된다


@pytest.mark.parametrize("vector", [{}, {"state": "none"}, {"state": "done"}])
def test_set_vector_rejects_unknown_state(root, scan, vector):
    with pytest.raises(ValueError):
        scan_store.set_vector(root, scan["scan_id"], vector)


@pytest.mark.parametrize("state", ["queued", "running"])
def test_reclean_refused_while_vector_is_being_made(root, scan, state):
    sid = scan["scan_id"]
    before = (root / sid / "clean.png").read_bytes()
    scan_store.set_vector(root, sid, {"state": state})
    with pytest.raises(scan_store.ScanStateError):
        reclean(root, sid, scan["corners"])
    assert (root / sid / "clean.png").read_bytes() == before


@pytest.mark.parametrize("state", ["ready", "failed"])
def test_reclean_clears_vector(root, scan, state):
    sid = scan["scan_id"]
    scan_store.set_vector(root, sid, {"state": state})
    scan_store.vector_dir(root, sid).mkdir()
    meta = reclean(root, sid, scan["corners"])
    assert "vector" not in meta and not scan_store.vector_dir(root, sid).exists()


def test_reclean_with_bad_corners_keeps_vector(root, scan):
    sid = scan["scan_id"]
    scan_store.set_vector(root, sid, {"state": "ready"})
    with pytest.raises(scan_store.InvalidCorners):
        reclean(root, sid, [[0, 0]] * 4)
    assert scan_store.vector_state(read_meta(root, sid)) == "ready"


def test_drop_images_removes_vector_folder(root, scan):
    sid = scan["scan_id"]
    scan_store.vector_dir(root, sid).mkdir()
    drop_images(root, sid)
    assert [p.name for p in (root / sid).iterdir()] == ["meta.json"]


def test_fail_unfinished(root, tmp_path):
    ids = []
    for state in ("queued", "running", "ready"):
        src = tmp_path / f"{state}.jpg"
        src.write_bytes(photo_bytes())
        ids.append(create_scan(root, src, "p.jpg")["scan_id"])
        scan_store.set_vector(root, ids[-1], {"state": state})
    (root / ("f" * 32)).mkdir()  # meta가 없는 폴더는 건너뛴다
    assert scan_store.fail_unfinished(root) == 2
    assert [read_meta(root, i)["vector"] for i in ids[:2]] == [{"state": "failed", "error": scan_store.RESTART_ERROR}] * 2
    assert scan_store.vector_state(read_meta(root, ids[2])) == "ready"
    assert scan_store.fail_unfinished(root / "없는 폴더") == 0


def test_settings_for_the_vectorizer(monkeypatch):
    from config.settings import Settings
    monkeypatch.delenv("VECTORIZER_CMD", raising=False)
    s = Settings(_env_file=None)
    assert (s.vectorizer_cmd, s.vectorizer_timeout_s, s.vectorizer_min_free_mib) == ([], 600, 9500)
    monkeypatch.setenv("VECTORIZER_CMD", '["wsl.exe", "--exec", "x"]')
    assert Settings(_env_file=None).vectorizer_cmd == ["wsl.exe", "--exec", "x"]
    for empty in ("", "  ", "[]"):  # 비우면 기능이 꺼지고 서버는 뜬다
        monkeypatch.setenv("VECTORIZER_CMD", empty)
        assert Settings(_env_file=None).vectorizer_cmd == []
    for bad in ("wsl.exe --exec x", '"wsl.exe"', "[1, 2]", '{"a": 1}'):  # JSON이 아니거나 글 목록이 아니면 뜨지 않는다
        monkeypatch.setenv("VECTORIZER_CMD", bad)
        with pytest.raises(ValueError):
            Settings(_env_file=None)
