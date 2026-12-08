"""SVG 변환 워커 호출 모듈 테스트. 진짜 워커·WSL·GPU는 부르지 않고 가짜 워커 스크립트를 쓴다."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from core.vectorizer_client import render_svg, run_vectorizer, to_worker_path

FAKE_WORKER = '''
import json, os, struct, sys, zlib
from pathlib import Path

args = sys.argv[1:]
mode = os.environ.get("FAKE_MODE", "")
if mode == "sleep":
    import time
    time.sleep(5)
if mode == "nojson":
    sys.exit(1)

def opt(name):
    return args[args.index(name) + 1]

if "--image" in args:
    out = Path(opt("--out"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "vector.raw.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8")
    (out / "result.json").write_text(json.dumps({"ok": True, "closed": True}), encoding="utf-8")
    sys.exit(0)

if "--render" in args:
    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))
    row = b"\\x00" + b"\\xff" * 3
    png = (b"\\x89PNG\\r\\n\\x1a\\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(row)) + chunk(b"IEND", b""))
    Path(opt("--out")).write_bytes(png)
    sys.exit(0)
sys.exit(1)
'''


@pytest.fixture
def cmd(tmp_path):
    fake = tmp_path / "fake worker.py"
    fake.write_text(FAKE_WORKER, encoding="utf-8")
    return [sys.executable, str(fake)]


@pytest.fixture
def img(tmp_path):
    p = tmp_path / "도면 사진.png"
    p.write_bytes(b"x")
    return p


def test_to_worker_path_keeps_spaces_and_korean():
    assert to_worker_path(Path(r"C:\Users\x\도면 사진\a.png"), ["wsl.exe", "-d", "Ubuntu-24.04"]) == "/mnt/c/Users/x/도면 사진/a.png"
    assert to_worker_path(Path(r"C:\Users\x\a.png"), [r"C:\Windows\System32\wsl.exe"]) == "/mnt/c/Users/x/a.png"


def test_to_worker_path_native(tmp_path):
    assert to_worker_path(tmp_path / "a.png", [sys.executable]) == str((tmp_path / "a.png").resolve())


def test_run_vectorizer_ok(tmp_path, cmd, img):
    out = tmp_path / "결과 폴더"
    r = run_vectorizer(cmd, img, out)
    assert r["ok"] is True and (out / "vector.raw.svg").exists()


def test_run_vectorizer_timeout(tmp_path, monkeypatch, cmd, img):
    monkeypatch.setenv("FAKE_MODE", "sleep")
    assert run_vectorizer(cmd, img, tmp_path / "결과 폴더", timeout_s=1, grace_s=1) == {"ok": False, "error": "timeout"}


def test_run_vectorizer_missing_result(tmp_path, monkeypatch, cmd, img):
    monkeypatch.setenv("FAKE_MODE", "nojson")
    r = run_vectorizer(cmd, img, tmp_path / "결과 폴더")
    assert r["ok"] is False and "result.json" in r["error"]


def test_run_vectorizer_empty_cmd(tmp_path, img):
    with pytest.raises(ValueError):
        run_vectorizer([], img, tmp_path / "결과 폴더")


def test_render_svg(tmp_path, cmd):
    svg = tmp_path / "그림 1.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8")
    png = tmp_path / "그림 1.png"
    assert render_svg(cmd, svg, png) is True and png.exists()
