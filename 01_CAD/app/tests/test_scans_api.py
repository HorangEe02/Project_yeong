"""사진 스캔 라우터(/api/v1/scans) 시험. 파이프라인은 가짜로 끼운다."""

from __future__ import annotations

import asyncio
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from config.settings import settings
from core import scan_store, scan_vectorize
from core.ocr import DrawingOCR


def photo_bytes(w=1200, h=900, paper=True, fmt="JPEG") -> bytes:
    img = np.full((h, w, 3), 40, np.uint8)  # 어두운 책상
    if paper:
        cv2.rectangle(img, (150, 100), (w - 150, h - 100), (235, 235, 235), -1)  # 종이
        cv2.line(img, (300, 300), (w - 300, 300), (30, 30, 30), 3)  # 잉크
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, fmt)
    return buf.getvalue()


@pytest.fixture
def pipeline(tmp_path):
    p = MagicMock()
    p.calls = []
    store = tmp_path / "store"

    def fake_register(image_path, category="", use_llm=False, copy_to_store=False, extra_metadata=None):
        assert Path(image_path).is_file()  # 부른 그 순간에 임시 파일이 있어야 한다
        p.calls.append((Path(image_path).name, dict(extra_metadata or {})))
        kept = Path(image_path)
        if copy_to_store:  # 실제 파이프라인처럼 보관 폴더에 복사본을 남긴다
            store.mkdir(exist_ok=True)
            kept = store / kept.name
            kept.write_bytes(Path(image_path).read_bytes())
        return SimpleNamespace(
            drawing_id="d-001", file_path=str(kept), file_name=Path(image_path).name, ocr_text="",
            part_numbers=[], dimensions=[], materials=[], category=category, description="",
            yolo_confidence=0.0, yolo_needs_review=False, detected_regions=[],
            metadata=dict(extra_metadata or {}),
        )

    p.register_drawing_async = AsyncMock(side_effect=fake_register)
    return p


@pytest.fixture
def scan_root(tmp_path, monkeypatch):
    root = tmp_path / "scans"
    monkeypatch.setattr(settings, "scan_dir", root)
    return root


@pytest.fixture
def client(pipeline, scan_root):
    from app.api import main
    from app.api.dependencies import get_pipeline

    main._rate_limit_store.clear()
    main.app.dependency_overrides[get_pipeline] = lambda: pipeline
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()
    main._rate_limit_store.clear()


def upload(client, name="p.jpg", data=None):
    return client.post("/api/v1/scans", files={"file": (name, data or photo_bytes(), "image/jpeg")})


def test_upload_makes_scan(client, scan_root):
    r = upload(client, "도면 A-1.jpg")
    body = r.json()
    assert r.status_code == 200
    assert (body["status"], body["file_stem"], body["paper_found"]) == ("cleaned", "도면_A-1", True)
    assert (body["width"], body["height"], body["drawing_id"]) == (1200, 900, "")
    assert "path" not in json.dumps(body) and str(scan_root) not in json.dumps(body)
    assert len(list((scan_root / body["scan_id"]).iterdir())) == 3
    assert client.get(f"/api/v1/scans/{body['scan_id']}").json() == body


def test_upload_rejects_other_extensions(client, scan_root):
    assert upload(client, "a.pdf").status_code == 400
    assert upload(client, "a.tiff").status_code == 400
    assert not scan_root.exists() or list(scan_root.iterdir()) == []


BAD_IMAGE = {"detail": "그림으로 읽을 수 없거나 너무 큽니다."}  # 예외의 글(임시 파일 경로가 들어 있다)을 싣지 않는다


def test_upload_unreadable_image_is_400_and_leaves_nothing(client, scan_root):
    r = upload(client, "a.jpg", b"not an image")
    assert (r.status_code, r.json()) == (400, BAD_IMAGE)
    assert not scan_root.exists() or list(scan_root.iterdir()) == []


@pytest.mark.parametrize("fmt", ["GIF", "BMP", "TIFF"])
def test_upload_other_format_named_jpg_is_400(client, scan_root, fmt):
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 200, 200)).save(buf, fmt)
    r = upload(client, "a.jpg", buf.getvalue())
    assert (r.status_code, r.json()) == (400, BAD_IMAGE)
    assert not scan_root.exists() or list(scan_root.iterdir()) == []


def test_upload_too_many_pixels_is_400(client, scan_root, monkeypatch):
    monkeypatch.setattr("core.scan_cleanup.MAX_PIXELS", 100)
    r = upload(client)
    assert (r.status_code, r.json()) == (400, BAD_IMAGE)
    assert not scan_root.exists() or list(scan_root.iterdir()) == []


def test_original_has_no_exif_and_is_upright(client):
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x010F] = "TestCam"  # 회전 6, 제조사
    buf = io.BytesIO()
    Image.open(io.BytesIO(photo_bytes())).save(buf, "JPEG", exif=exif)
    assert len(Image.open(io.BytesIO(buf.getvalue())).getexif()) >= 2  # 입력에는 EXIF가 있다
    sid = upload(client, "p.jpg", buf.getvalue()).json()["scan_id"]
    out = Image.open(io.BytesIO(client.get(f"/api/v1/scans/{sid}/file/original").content))
    assert out.size == (900, 1200) and len(out.getexif()) == 0


def test_file_kinds_and_tampering(client):
    sid = upload(client).json()["scan_id"]
    r = client.get(f"/api/v1/scans/{sid}/file/clean")
    assert (r.status_code, r.headers["content-type"], r.headers["cache-control"]) == (200, "image/png", "no-store")
    assert client.get(f"/api/v1/scans/{sid}/file/original").headers["content-type"] == "image/jpeg"
    for path in (f"{sid}/file/meta", f"{sid}/file/meta.json", "ZZZ/file/clean", "a" * 32 + "/file/clean", "..%2F..%2Fx/file/clean"):
        assert client.get(f"/api/v1/scans/{path}").status_code == 404


def test_corners(client, scan_root):
    sid = upload(client).json()["scan_id"]
    quad = [[0, 0], [1200, 0], [1200, 900], [0, 900]]
    r = client.put(f"/api/v1/scans/{sid}/corners", json={"corners": quad})
    assert r.status_code == 200 and r.json()["corners"] == quad and r.json()["paper_found"] is True
    assert client.put(f"/api/v1/scans/{sid}/corners", json={"corners": quad[::-1]}).status_code == 422
    assert client.put(f"/api/v1/scans/{'a' * 32}/corners", json={"corners": quad}).status_code == 404
    scan_store.set_status(scan_root, sid, "registered", drawing_id="d1")
    assert client.put(f"/api/v1/scans/{sid}/corners", json={"corners": quad}).status_code == 409


def test_delete_scan(client, scan_root):
    sid = upload(client).json()["scan_id"]
    assert client.delete(f"/api/v1/scans/{sid}").json() == {"status": "deleted", "scan_id": sid}
    assert client.get(f"/api/v1/scans/{sid}").status_code == 404
    kept = upload(client).json()["scan_id"]
    scan_store.set_status(scan_root, kept, "registered", drawing_id="d1")
    assert client.delete(f"/api/v1/scans/{kept}").status_code == 409


def test_register_original_keeps_only_meta(client, pipeline, scan_root):
    sid = upload(client, "도면 A-1.jpg").json()["scan_id"]
    r = client.post(f"/api/v1/scans/{sid}/register", params={"use_llm": "false"})
    assert r.status_code == 200
    assert pipeline.calls == [("photo_도면_A-1.jpg", {"source_kind": "photo", "display_kind": "original"})]
    assert (r.json()["source_kind"], r.json()["has_original"]) == ("photo", False)
    assert [p.name for p in (scan_root / sid).iterdir()] == ["meta.json"]     # 그림은 지우고 등록 사실만 남긴다
    meta = scan_store.read_meta(scan_root, sid)
    assert (meta["status"], meta["drawing_id"]) == ("registered", "d-001")

def test_register_clean_keeps_scan(client, pipeline, scan_root):
    sid = upload(client, "도면 A-1.jpg").json()["scan_id"]
    r = client.post(f"/api/v1/scans/{sid}/register", params={"display": "clean", "use_llm": "false"})
    assert pipeline.calls == [("photo_도면_A-1.png", {"source_kind": "photo", "display_kind": "clean", "scan_id": sid})]
    assert (r.json()["source_kind"], r.json()["has_original"]) == ("photo", True)
    assert len(list((scan_root / sid).iterdir())) == 3
    meta = scan_store.read_meta(scan_root, sid)
    assert (meta["status"], meta["drawing_id"]) == ("registered", "d-001")

@pytest.mark.parametrize("name", ["photo-20261208-213045.jpg", "photo_20261208_213045.jpg", "Photo-1.jpg"])
def test_camera_name_is_not_prefixed_twice(client, pipeline, name):
    sid = upload(client, name).json()["scan_id"]
    client.post(f"/api/v1/scans/{sid}/register")
    assert pipeline.calls[0][0] == name

@pytest.mark.parametrize("display", ["original", "clean"])
def test_register_twice_is_409(client, pipeline, display):
    sid = upload(client).json()["scan_id"]
    assert client.post(f"/api/v1/scans/{sid}/register", params={"display": display}).status_code == 200
    assert client.post(f"/api/v1/scans/{sid}/register", params={"display": display}).status_code == 409
    assert len(pipeline.calls) == 1

def test_cleanup_failure_after_register_does_not_revert(client, pipeline, scan_root, monkeypatch):
    sid = upload(client).json()["scan_id"]
    monkeypatch.setattr(scan_store, "drop_images", Mock(side_effect=PermissionError()))   # 그림이 열려 있어 못 지운 경우
    assert client.post(f"/api/v1/scans/{sid}/register").status_code == 200                # 등록은 이미 됐다
    assert scan_store.read_meta(scan_root, sid)["status"] == "registered"
    assert client.post(f"/api/v1/scans/{sid}/register").status_code == 409
    assert len(pipeline.calls) == 1

def test_register_original_keeps_images_when_mark_fails(client, pipeline, scan_root, monkeypatch):
    sid = upload(client).json()["scan_id"]
    real = scan_store.set_status

    def fail_on_registered(root, scan_id, status, **kw):
        if status == "registered":
            raise OSError("디스크 가득")
        return real(root, scan_id, status, **kw)

    monkeypatch.setattr(scan_store, "set_status", fail_on_registered)
    assert client.post(f"/api/v1/scans/{sid}/register").status_code == 200
    assert len(list((scan_root / sid).iterdir())) == 3   # 등록 표시가 안 됐으면 원본을 지우지 않는다

def test_register_original_keeps_images_when_stored_copy_missing(client, pipeline, scan_root):
    sid = upload(client).json()["scan_id"]
    fake = pipeline.register_drawing_async.side_effect

    def register_without_copy(image_path, **kw):
        record = fake(image_path, **kw)
        record.file_path = str(scan_root / "없는 파일.jpg")  # 보관 폴더로 복사가 실패한 경우
        return record

    pipeline.register_drawing_async.side_effect = register_without_copy
    assert client.post(f"/api/v1/scans/{sid}/register").status_code == 200
    assert len(list((scan_root / sid).iterdir())) == 3   # 서버에 남은 사진이 이것뿐이다

def test_register_unknown_scan_is_404(client, pipeline):
    assert client.post(f"/api/v1/scans/{'a' * 32}/register").status_code == 404
    assert pipeline.calls == []

def test_register_bad_display_is_422(client, pipeline):
    sid = upload(client).json()["scan_id"]
    assert client.post(f"/api/v1/scans/{sid}/register", params={"display": "svg"}).status_code == 422

def test_temp_dir_cleanup_failure_after_register_does_not_revert(client, pipeline, scan_root):
    sid = upload(client).json()["scan_id"]
    fake = pipeline.register_drawing_async.side_effect
    held = []

    def register_and_hold(image_path, **kw):
        record = fake(image_path, **kw)
        held.append(open(image_path, "rb"))  # 열어 둔 파일은 Windows에서 지울 수 없다
        return record

    pipeline.register_drawing_async.side_effect = register_and_hold
    try:
        r = client.post(f"/api/v1/scans/{sid}/register", params={"use_llm": "false"})
    finally:
        for f in held:
            f.close()
    assert r.status_code == 200
    assert scan_store.read_meta(scan_root, sid)["status"] == "registered"
    assert len(pipeline.calls) == 1


def test_register_failure_restores_cleaned(client, pipeline, scan_root):
    sid = upload(client).json()["scan_id"]
    pipeline.register_drawing_async.side_effect = RuntimeError("색인 실패")
    assert client.post(f"/api/v1/scans/{sid}/register").status_code == 500
    assert scan_store.read_meta(scan_root, sid)["status"] == "cleaned"

def test_drawing_original(client, pipeline, scan_root):
    sid = upload(client).json()["scan_id"]
    pipeline.get_record.return_value = SimpleNamespace(metadata={"scan_id": sid})
    r = client.get("/api/v1/drawings/d-001/original")
    assert (r.status_code, r.headers["content-type"]) == (200, "image/jpeg")
    pipeline.get_record.return_value = SimpleNamespace(metadata={})
    assert client.get("/api/v1/drawings/d-001/original").status_code == 404
    pipeline.get_record.return_value = None
    assert client.get("/api/v1/drawings/d-001/original").status_code == 404

def test_delete_drawing_removes_scan_folder(client, pipeline, scan_root):
    sid = upload(client).json()["scan_id"]
    pipeline.get_record.return_value = SimpleNamespace(metadata={"scan_id": sid})
    pipeline.delete_drawing.return_value = True
    assert client.delete("/api/v1/drawings/d-001").status_code == 200
    assert not (scan_root / sid).exists()

def test_delete_drawing_keeps_scan_when_delete_fails(client, pipeline, scan_root):
    sid = upload(client).json()["scan_id"]
    pipeline.get_record.return_value = SimpleNamespace(metadata={"scan_id": sid})
    pipeline.delete_drawing.return_value = False
    assert client.delete("/api/v1/drawings/d-001").status_code == 404
    assert (scan_root / sid).exists()

def test_photo_names_are_not_part_numbers():
    f = DrawingOCR.extract_part_number_from_filename
    assert f("photo-20261209-153012.jpg") == []      # 카메라가 붙이는 이름(양식 13.10절)
    assert f("photo-20261209-153012-2.jpg") == []
    assert f("photo_20261208_213045.jpg") == []
    assert f("8f4100f5_photo_도면_A-1.png") == []    # 등록할 때 붙는 ID 접두사를 뗀 뒤에 본다
    assert f("Photo_IMG_1234.JPG") == []
    assert f("psfcg20.png") == ["PSFCG20"]          # 기존 동작 그대로
    assert f("photograph.png") == ["PHOTOGRAPH"]    # "photo_"나 "photo-"로 시작할 때만이다

def test_dark_image_is_inverted_on_korean_path(tmp_path):
    img = np.full((200, 300, 3), 20, np.uint8); img[80:120, 100:200] = 240
    p = tmp_path / "어두운 도면.png"; Image.fromarray(img).save(p)
    out = DrawingOCR._preprocess_invert_if_dark(str(p))
    assert out is not None                              # 고치기 전에는 None이다(cv2.imread가 한글 경로를 못 읽는다)
    assert np.asarray(Image.open(out)).mean() > 128
    Path(out).unlink()


# ── 복원본(vector) ──

BUSY = "복원본을 만드는 중입니다. 끝난 뒤에 다시 하세요."
NOT_READY = "복원본이 준비되지 않았습니다."


@pytest.fixture
def vclient(client, monkeypatch):
    """복원본 기능을 가짜 워커로 켠 client."""
    from core import scan_vectorize
    monkeypatch.setattr(settings, "vectorizer_cmd", [sys.executable, str(Path(__file__).with_name("fake_vectorizer.py"))])
    monkeypatch.setattr(scan_vectorize, "unload_ollama", lambda *a, **k: 0)
    monkeypatch.setattr(scan_vectorize, "gpu_free_mib", lambda: 12000)
    monkeypatch.setattr(scan_vectorize, "read_clean", lambda p: ("Ø25 12", []))
    scan_vectorize._pending.clear()
    yield client
    scan_vectorize._pending.clear()  # 남은 ID를 다른 시험의 lifespan consumer가 돌리지 않게

def make_ready(client, scan_root, sid):
    assert client.post(f"/api/v1/scans/{sid}/vectorize").status_code == 202
    assert asyncio.run(scan_vectorize.drain(scan_root)) == 1

def test_vectorize_is_409_when_the_feature_is_off(client, monkeypatch):
    monkeypatch.setattr(settings, "vectorizer_cmd", [])  # .env에서 켜 둔 개발 PC에서도 꺼진 상태로 본다
    worker = Mock()
    monkeypatch.setattr("core.scan_vectorize.run_vectorizer", worker)
    body = upload(client).json()
    assert (body["vectorizer_available"], body["vector"]["state"]) == (False, "none")
    assert client.post(f"/api/v1/scans/{body['scan_id']}/vectorize").status_code == 409
    worker.assert_not_called()

def test_vectorize_then_files(vclient, scan_root):
    sid = upload(vclient).json()["scan_id"]
    r = vclient.post(f"/api/v1/scans/{sid}/vectorize")
    assert (r.status_code, r.json()["vector"]["state"], r.json()["vectorizer_available"]) == (202, "queued", True)
    for kind in ("vector.svg", "vector.png", "diff.png"):
        assert vclient.get(f"/api/v1/scans/{sid}/file/{kind}").status_code == 404      # 아직 ready가 아니다
    assert asyncio.run(scan_vectorize.drain(scan_root)) == 1
    v = vclient.get(f"/api/v1/scans/{sid}").json()["vector"]
    assert v["state"] == "ready" and v["only_clean"] == ["12"]
    svg = vclient.get(f"/api/v1/scans/{sid}/file/vector.svg")
    assert svg.headers["content-type"].startswith("image/svg+xml")
    assert svg.headers["content-security-policy"] == "default-src 'none'" and svg.headers["x-content-type-options"] == "nosniff"
    assert vclient.get(f"/api/v1/scans/{sid}/file/diff.png").headers["content-type"] == "image/png"
    for kind in ("vector.raw.svg", "full.svg", "model_input.png", "result.json", "vector"):
        assert vclient.get(f"/api/v1/scans/{sid}/file/{kind}").status_code == 404

def test_register_vector_indexes_the_clean_image(vclient, pipeline, scan_root, tmp_path):
    sid = upload(vclient, "도면 A-1.jpg").json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    clean = (scan_root / sid / "clean.png").read_bytes()
    v = scan_store.read_meta(scan_root, sid)["vector"]
    r = vclient.post(f"/api/v1/scans/{sid}/register", params={"display": "vector", "use_llm": "false"})
    assert r.status_code == 200
    name, extra = pipeline.calls[0]
    assert name == "photo_도면_A-1.png" and (tmp_path / "store" / name).read_bytes() == clean
    assert {k: extra[k] for k in ("source_kind", "display_kind", "scan_id", "vectorizer", "verify_text_diff")} == {
        "source_kind": "photo", "display_kind": "vector", "scan_id": sid,
        "vectorizer": "fake/model@" + scan_store.read_meta(scan_root, sid)["vector"]["revision"][:8], "verify_text_diff": 1}
    assert all(isinstance(v, (str, int, float)) for v in extra.values())
    assert (r.json()["source_kind"], r.json()["has_original"], r.json()["has_svg"]) == ("photo", True, True)
    assert r.json()["text_diff"] == v["only_clean_total"] + v["only_vector_total"] > 0
    assert (scan_root / sid / "vector" / "vector.svg").is_file()

def test_corners_after_ready_clears_vector(vclient, scan_root):
    body = upload(vclient).json()
    sid = body["scan_id"]
    make_ready(vclient, scan_root, sid)
    r = vclient.put(f"/api/v1/scans/{sid}/corners", json={"corners": body["corners"]})
    assert (r.status_code, r.json()["vector"]["state"]) == (200, "none")
    assert not (scan_root / sid / "vector").exists()
    assert vclient.post(f"/api/v1/scans/{sid}/register", params={"display": "vector"}).status_code == 409

def test_list_scans_by_ids(client, scan_root):
    a, b = upload(client).json()["scan_id"], upload(client).json()["scan_id"]
    r = client.get("/api/v1/scans", params={"ids": f"{b},{'0' * 32},zz,{a}"})
    assert r.status_code == 200 and [s["scan_id"] for s in r.json()] == [b, a]
    assert str(scan_root) not in r.text
    assert client.get("/api/v1/scans").status_code == 400
    assert client.get("/api/v1/scans", params={"ids": ""}).status_code == 400
    assert client.get("/api/v1/scans", params={"ids": ",".join(f"{i:032x}" for i in range(51))}).status_code == 400

def test_drawing_svg(vclient, pipeline, scan_root):
    sid = upload(vclient).json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    pipeline.get_record.return_value = SimpleNamespace(metadata={"scan_id": sid, "display_kind": "vector"})
    r = vclient.get("/api/v1/drawings/d-001/svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert r.headers["content-security-policy"] == "default-src 'none'" and r.headers["x-content-type-options"] == "nosniff"
    pipeline.get_record.return_value = SimpleNamespace(metadata={"scan_id": sid, "display_kind": "clean"})
    assert vclient.get("/api/v1/drawings/d-001/svg").status_code == 404
    pipeline.get_record.return_value = SimpleNamespace(metadata={"scan_id": sid, "display_kind": "vector"})
    (scan_root / sid / "vector" / "vector.svg").unlink()
    assert vclient.get("/api/v1/drawings/d-001/svg").status_code == 404

def test_drawing_svg_headers_and_missing_record(vclient, pipeline, scan_root):
    sid = upload(vclient).json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    pipeline.get_record.return_value = SimpleNamespace(metadata={"scan_id": sid, "display_kind": "vector"})
    assert vclient.get("/api/v1/drawings/d-001/svg").headers["cache-control"] == "no-store"
    pipeline.get_record.return_value = None
    assert vclient.get("/api/v1/drawings/d-001/svg").status_code == 404

@pytest.mark.parametrize("state, call, code", [
    ("queued", "vectorize", 409), ("running", "vectorize", 409), ("ready", "vectorize", 202), ("failed", "vectorize", 202),
    ("none", "cancel", 200), ("queued", "cancel", 200), ("running", "cancel", 409), ("ready", "cancel", 200),
    ("queued", "corners", 409), ("running", "corners", 409), ("failed", "corners", 200),
    ("queued", "register_clean", 409), ("running", "register_original", 409), ("ready", "register_clean", 200),
    ("none", "register_vector", 409), ("queued", "register_vector", 409), ("failed", "register_vector", 409), ("ready", "register_vector", 200),
    ("queued", "delete", 200), ("running", "delete", 409), ("ready", "delete", 200),
])
def test_vector_state_rules(vclient, scan_root, state, call, code):
    body = upload(vclient).json()
    sid = body["scan_id"]
    if state == "ready":
        make_ready(vclient, scan_root, sid)
    elif state != "none":
        scan_store.set_vector(scan_root, sid, {"state": state})
    base = f"/api/v1/scans/{sid}"
    if call == "vectorize":
        r = vclient.post(f"{base}/vectorize")
    elif call == "cancel":
        r = vclient.delete(f"{base}/vector")
    elif call == "corners":
        r = vclient.put(f"{base}/corners", json={"corners": body["corners"]})
    elif call.startswith("register_"):
        r = vclient.post(f"{base}/register", params={"display": call.removeprefix("register_")})
    else:
        r = vclient.delete(base)
    assert r.status_code == code
    if code == 409:
        assert r.json()["detail"] == (NOT_READY if state in ("none", "failed") else BUSY)
    if call == "cancel" and code == 200:
        assert r.json()["vector"]["state"] == "none"

def test_vectorize_twice_queues_once(vclient, scan_root):
    sid = upload(vclient).json()["scan_id"]
    assert vclient.post(f"/api/v1/scans/{sid}/vectorize").status_code == 202
    assert vclient.post(f"/api/v1/scans/{sid}/vectorize").status_code == 409
    assert asyncio.run(scan_vectorize.drain(scan_root)) == 1

def test_vectorize_unknown_scan_is_404(vclient):
    assert vclient.post(f"/api/v1/scans/{'a' * 32}/vectorize").status_code == 404
    assert vclient.delete(f"/api/v1/scans/{'a' * 32}/vector").status_code == 404

def test_register_clean_after_ready_drops_vector(vclient, scan_root):
    sid = upload(vclient).json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    r = vclient.post(f"/api/v1/scans/{sid}/register", params={"display": "clean"})
    assert (r.status_code, r.json()["has_svg"], r.json()["text_diff"]) == (200, False, 0)
    assert not (scan_root / sid / "vector").exists()
    assert "vector" not in scan_store.read_meta(scan_root, sid)

def test_register_original_after_ready_keeps_only_meta(vclient, scan_root):
    sid = upload(vclient).json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    assert vclient.post(f"/api/v1/scans/{sid}/register").status_code == 200
    assert [p.name for p in (scan_root / sid).iterdir()] == ["meta.json"]
    assert "vector" not in scan_store.read_meta(scan_root, sid)                      # 묶음도 지운다
    assert vclient.get(f"/api/v1/scans/{sid}").json()["vector"]["state"] == "none"
    assert vclient.get(f"/api/v1/scans/{sid}/file/vector.svg").status_code == 404

def test_register_vector_omits_missing_numbers(vclient, pipeline, scan_root):
    sid = upload(vclient).json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    v = scan_store.read_meta(scan_root, sid)["vector"]
    scan_store.set_vector(scan_root, sid, {**v, "line_recall": None, "line_precision": None})
    assert vclient.post(f"/api/v1/scans/{sid}/register", params={"display": "vector"}).status_code == 200
    extra = pipeline.calls[0][1]
    assert "verify_line_recall" not in extra and "verify_line_precision" not in extra
    assert None not in extra.values()

def test_register_vector_keeps_line_numbers(vclient, pipeline, scan_root):
    sid = upload(vclient).json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    v = scan_store.read_meta(scan_root, sid)["vector"]
    scan_store.set_vector(scan_root, sid, {**v, "line_recall": 0.81, "line_precision": 0.76})
    assert vclient.post(f"/api/v1/scans/{sid}/register", params={"display": "vector"}).status_code == 200
    extra = pipeline.calls[0][1]
    assert (extra["verify_line_recall"], extra["verify_line_precision"]) == (0.81, 0.76)

def test_register_failure_keeps_the_vector(vclient, pipeline, scan_root):
    sid = upload(vclient).json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    pipeline.register_drawing_async.side_effect = RuntimeError("색인 실패")
    r = vclient.post(f"/api/v1/scans/{sid}/register", params={"display": "vector"})
    assert r.status_code == 500 and "색인 실패" not in r.text
    meta = scan_store.read_meta(scan_root, sid)
    assert (meta["status"], scan_store.vector_state(meta)) == ("cleaned", "ready")
    assert (scan_root / sid / "vector" / "vector.svg").is_file()

def test_drawing_image_still_serves_the_indexed_image(vclient, pipeline, scan_root, tmp_path):
    sid = upload(vclient, "a.jpg").json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    clean = (scan_root / sid / "clean.png").read_bytes()
    assert vclient.post(f"/api/v1/scans/{sid}/register", params={"display": "vector"}).status_code == 200
    pipeline.get_record.return_value = SimpleNamespace(
        file_path=str(tmp_path / "store" / "photo_a.png"), dxf_path="", metadata={"scan_id": sid, "display_kind": "vector"})
    r = vclient.get("/api/v1/drawings/d-001/image")
    assert (r.status_code, r.headers["content-type"], r.content) == (200, "image/png", clean)

def test_thumbnail_uses_the_vector_png(vclient, pipeline, scan_root, tmp_path):
    sid = upload(vclient).json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    stored = tmp_path / "store" / "photo_p.png"
    pipeline.get_record.return_value = SimpleNamespace(
        file_path=str(stored), dxf_path="", metadata={"scan_id": sid, "display_kind": "vector"})
    pipeline.renderer.render_thumbnail.return_value = None
    vclient.get("/api/v1/drawings/d-001/thumbnail")
    assert pipeline.renderer.render_thumbnail.call_args[0][0].endswith("vector.png")
    (scan_root / sid / "vector" / "vector.png").unlink()
    vclient.get("/api/v1/drawings/d-001/thumbnail")
    assert pipeline.renderer.render_thumbnail.call_args[0][0] == str(stored)

def test_delete_drawing_removes_vector_too(vclient, pipeline, scan_root):
    sid = upload(vclient).json()["scan_id"]
    make_ready(vclient, scan_root, sid)
    assert vclient.post(f"/api/v1/scans/{sid}/register", params={"display": "vector"}).status_code == 200
    pipeline.get_record.return_value = SimpleNamespace(metadata={"scan_id": sid, "display_kind": "vector"})
    pipeline.delete_drawing.return_value = True
    assert vclient.delete("/api/v1/drawings/d-001").status_code == 200
    assert not (scan_root / sid).exists()

def test_vector_files_need_ready_even_if_a_stale_file_is_left(vclient, scan_root):
    sid = upload(vclient).json()["scan_id"]
    d = scan_root / sid / "vector"
    d.mkdir()
    (d / "vector.svg").write_text("<svg/>", encoding="utf-8")   # Windows에서 지우지 못하고 남은 옛 파일
    assert vclient.get(f"/api/v1/scans/{sid}/file/vector.svg").status_code == 404


def test_text_diff_counts_only_a_positive_int_of_a_restored_record():
    from app.api.schemas import DrawingRecordResponse

    def text_diff(**meta):
        rec = SimpleNamespace(drawing_id="d", file_name="f", file_path="", ocr_text="", part_numbers=[], dimensions=[], materials=[],
                              category="", description="", yolo_confidence=0.0, yolo_needs_review=False,
                              detected_regions=[], metadata=meta)
        return DrawingRecordResponse.from_record(rec).text_diff

    vec = {"display_kind": "vector", "scan_id": "a" * 32}
    assert text_diff(**vec, verify_text_diff=7) == 7
    for bad in ("7", True, -1, 0, 1.5):
        assert text_diff(**vec, verify_text_diff=bad) == 0
    assert text_diff(**vec) == 0
    assert text_diff(display_kind="clean", scan_id="a" * 32, verify_text_diff=7) == 0


@pytest.mark.parametrize("call", ["delete", "vectorize", "cancel", "corners", "register"])
def test_registering_scan_refuses_other_changes(vclient, scan_root, call):
    # 등록을 기다리는 동안 다른 요청이 돌 수 있다. registering인 스캔은 아무도 바꾸지 못한다
    body = upload(vclient).json()
    sid = body["scan_id"]
    make_ready(vclient, scan_root, sid)  # 복원본이 있어 cleaned였다면 모두 받아들여질 요청이다
    scan_store.set_status(scan_root, sid, "registering")
    base = f"/api/v1/scans/{sid}"
    r = {
        "delete": lambda: vclient.delete(base),
        "vectorize": lambda: vclient.post(f"{base}/vectorize"),
        "cancel": lambda: vclient.delete(f"{base}/vector"),
        "corners": lambda: vclient.put(f"{base}/corners", json={"corners": body["corners"]}),
        "register": lambda: vclient.post(f"{base}/register", params={"display": "clean"}),
    }[call]()
    assert r.status_code == 409
    meta = scan_store.read_meta(scan_root, sid)
    assert (meta["status"], scan_store.vector_state(meta)) == ("registering", "ready")
    assert (scan_root / sid / "vector" / "vector.svg").is_file()


def test_cancelled_register_restores_cleaned(client, pipeline, scan_root):
    from app.api.routers.scans import register_scan

    sid = upload(client).json()["scan_id"]
    pipeline.register_drawing_async.side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(register_scan(sid, display="original", category="", use_llm=False, pipeline=pipeline))
    assert scan_store.read_meta(scan_root, sid)["status"] == "cleaned"
