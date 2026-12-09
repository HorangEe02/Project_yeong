"""사진 스캔 라우터(/api/v1/scans) 시험. 파이프라인은 가짜로 끼운다."""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from unittest.mock import MagicMock

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from config.settings import settings
from core import scan_store


def photo_bytes(w=1200, h=900, paper=True, fmt="JPEG") -> bytes:
    img = np.full((h, w, 3), 40, np.uint8)  # 어두운 책상
    if paper:
        cv2.rectangle(img, (150, 100), (w - 150, h - 100), (235, 235, 235), -1)  # 종이
        cv2.line(img, (300, 300), (w - 300, 300), (30, 30, 30), 3)  # 잉크
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, fmt)
    return buf.getvalue()


@pytest.fixture
def pipeline():
    return MagicMock()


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


def test_request_path_does_not_touch_vector_modules():
    app_dir = Path(__file__).resolve().parents[1]
    for rel in ("app/api/routers/scans.py", "app/api/main.py", "core/scan_store.py"):
        text = (app_dir / rel).read_text(encoding="utf-8")
        assert not re.search(r"vectorizer_client|svg_sanitize|scan_verify", text), rel
