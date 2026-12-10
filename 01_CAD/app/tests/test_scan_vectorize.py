"""복원본을 만드는 작업 시험. 워커는 가짜이고 GPU·Ollama·WSL은 부르지 않는다."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
import threading
import xml.etree.ElementTree as ET
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import numpy as np
import pytest
from PIL import Image

from config.settings import settings
from core import scan_store, scan_vectorize
from core.scan_cleanup import pad_box
from core.scan_store import ScanStateError
from tests.test_scan_store import photo_bytes

FAKE = Path(__file__).with_name("fake_vectorizer.py")


def new_scan(root, tmp_path) -> str:
    src = tmp_path / "p.jpg"
    src.write_bytes(photo_bytes())                       # test_scan_store의 것과 같은 그림(1200×900)
    return scan_store.create_scan(root, src, "p.jpg")["scan_id"]


@pytest.fixture
def job(tmp_path, monkeypatch):
    """스캔 하나. 워커는 가짜, GPU와 Ollama는 부르지 않는다."""
    root = tmp_path / "스캔 폴더"
    sid = new_scan(root, tmp_path)
    monkeypatch.setattr(settings, "vectorizer_cmd", [sys.executable, str(FAKE)])
    monkeypatch.setattr(scan_vectorize, "unload_ollama", lambda *a, **k: 0)
    monkeypatch.setattr(scan_vectorize, "gpu_free_mib", lambda: 12000)
    monkeypatch.setattr(scan_vectorize, "read_clean", lambda p: ("", []))  # 진짜 글자 인식 엔진을 올리지 않는다
    scan_vectorize._pending.clear()
    return root, sid


def run(root):
    return asyncio.run(scan_vectorize.drain(root))


def state(root, sid):
    return scan_store.vector_state(scan_store.read_meta(root, sid))


def test_job_makes_cropped_svg_and_png(job):
    root, sid = job
    assert scan_store.vector_state(scan_vectorize.enqueue(root, sid)) == "queued"
    assert run(root) == 1
    v = scan_store.read_meta(root, sid)["vector"]
    assert v["state"] == "ready" and v["model"] == "fake/model" and len(v["revision"]) == 40 and v["seconds"] >= 0
    d = scan_store.vector_dir(root, sid)
    with Image.open(root / sid / "clean.png") as clean, Image.open(d / "vector.png") as png:
        x0, y0, w2, h2 = pad_box(*clean.size)
        assert png.size == (w2, h2)
    svg = (d / "vector.svg").read_text(encoding="utf-8")
    assert svg.startswith("<svg") and "ns0:" not in svg and "<marker" in svg
    el = ET.fromstring(svg)
    assert [float(n) for n in el.get("viewBox").split()] == pytest.approx([x0 / 2, y0 / 2, w2 / 2, h2 / 2])
    assert (el.get("width"), el.get("height")) == (str(w2), str(h2))


def test_served_svg_has_a_white_sheet(job):
    root, sid = job
    scan_vectorize.enqueue(root, sid)
    run(root)
    d = scan_store.vector_dir(root, sid)
    el = ET.fromstring((d / "vector.svg").read_text(encoding="utf-8"))
    sheet = el[0]
    assert sheet.tag == "{http://www.w3.org/2000/svg}rect"
    assert [float(sheet.get(k)) for k in ("x", "y", "width", "height")] == [float(n) for n in el.get("viewBox").split()]
    assert sheet.get("fill") == "#fff" and sheet.get("stroke") in (None, "none")
    (work,) = d.glob("work-*")
    full = ET.fromstring((work / "full.svg").read_text(encoding="utf-8"))
    assert not any(e.get("fill") == "#fff" for e in full.iter("{http://www.w3.org/2000/svg}rect"))


@pytest.mark.parametrize("result, reason", [
    ({"ok": False, "error": "timeout"}, "timeout"),
    ({"ok": False, "error": "no closed svg", "closed": False}, "unclosed"),
    ({"ok": False, "error": "워커를 시작하지 못했다: [WinError 2]"}, "start"),
    ({"ok": False, "error": "result.json이 없다 (종료 코드 1)"}, "other"),
])
def test_worker_failures_become_failed(job, monkeypatch, result, reason):
    root, sid = job
    monkeypatch.setattr(scan_vectorize, "run_vectorizer", lambda *a, **k: result)
    scan_vectorize.enqueue(root, sid)
    assert run(root) == 1
    assert scan_store.read_meta(root, sid)["vector"] == {"state": "failed", "error": scan_vectorize.REASONS[reason]}
    assert not (scan_store.vector_dir(root, sid) / "vector.svg").exists()


def test_low_gpu_memory_fails_before_the_worker(job, monkeypatch):
    root, sid = job
    worker = Mock()
    monkeypatch.setattr(scan_vectorize, "run_vectorizer", worker)
    monkeypatch.setattr(scan_vectorize, "gpu_free_mib", lambda: 9499)
    scan_vectorize.enqueue(root, sid)
    run(root)
    assert scan_store.read_meta(root, sid)["vector"]["error"] == scan_vectorize.REASONS["gpu"]
    worker.assert_not_called()


def test_unknown_gpu_memory_is_not_a_failure(job, monkeypatch):
    root, sid = job
    monkeypatch.setattr(scan_vectorize, "gpu_free_mib", lambda: None)
    scan_vectorize.enqueue(root, sid)
    run(root)
    assert scan_store.vector_state(scan_store.read_meta(root, sid)) == "ready"


@pytest.mark.parametrize("mode", ["dtd", "badbox"])
def test_bad_svg_is_rejected(job, monkeypatch, mode):
    root, sid = job
    monkeypatch.setenv("FAKE_MODE", mode)
    scan_vectorize.enqueue(root, sid)
    run(root)
    assert scan_store.read_meta(root, sid)["vector"]["error"] == scan_vectorize.REASONS["rejected"]


def test_error_text_carries_no_path(job, monkeypatch):
    root, sid = job
    monkeypatch.setattr(scan_vectorize, "run_vectorizer", Mock(side_effect=RuntimeError(str(root))))
    scan_vectorize.enqueue(root, sid)
    run(root)
    assert scan_store.read_meta(root, sid)["vector"] == {"state": "failed", "error": scan_vectorize.REASONS["other"]}


def test_bad_command_is_start(job, monkeypatch):
    root, sid = job
    monkeypatch.setattr(settings, "vectorizer_cmd", ["wsl.exe", "x"])  # --exec가 없어 run_vectorizer가 ValueError
    scan_vectorize.enqueue(root, sid)
    run(root)
    assert scan_store.read_meta(root, sid)["vector"] == {"state": "failed", "error": scan_vectorize.REASONS["start"]}


def test_each_run_gets_its_own_work_folder(job, monkeypatch):
    root, sid = job
    real, seen = scan_vectorize.run_vectorizer, []

    def worker(cmd, image, out_dir, *a, **k):
        seen.append(Path(out_dir))
        return real(cmd, image, out_dir, *a, **k)

    monkeypatch.setattr(scan_vectorize, "run_vectorizer", worker)
    names = []
    for _ in range(2):
        scan_vectorize.enqueue(root, sid)
        run(root)
        assert state(root, sid) == "ready"
        work = list(scan_store.vector_dir(root, sid).glob("work-*"))
        assert len(work) == 1 and work[0] == seen[-1]
        names.append(work[0].name)
    assert names[0] != names[1]


def test_render_failure_is_other(job, monkeypatch):
    root, sid = job
    monkeypatch.setattr(scan_vectorize, "render_svg", lambda *a, **k: False)
    scan_vectorize.enqueue(root, sid)
    run(root)
    assert scan_store.read_meta(root, sid)["vector"] == {"state": "failed", "error": scan_vectorize.REASONS["other"]}


def test_ollama_is_unloaded_before_the_gpu_check(job, monkeypatch):
    root, sid = job
    calls = []
    monkeypatch.setattr(scan_vectorize, "unload_ollama", lambda *a, **k: calls.append("unload") or 0)
    monkeypatch.setattr(scan_vectorize, "gpu_free_mib", lambda: calls.append("gpu") or 12000)
    monkeypatch.setattr(scan_vectorize, "run_vectorizer",
                        lambda *a, **k: calls.append("worker") or {"ok": False, "error": "timeout"})
    scan_vectorize.enqueue(root, sid)
    run(root)
    assert calls == ["unload", "gpu", "worker"]


def test_one_failure_does_not_stop_the_queue(job, monkeypatch, tmp_path):
    root, first = job
    second = new_scan(root, tmp_path)
    real, calls = scan_vectorize.run_vectorizer, []

    def worker(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return real(*a, **k)

    monkeypatch.setattr(scan_vectorize, "run_vectorizer", worker)
    scan_vectorize.enqueue(root, first)
    scan_vectorize.enqueue(root, second)
    assert run(root) == 2
    assert state(root, first) == "failed" and state(root, second) == "ready"


def test_unreadable_queued_scan_does_not_stop_the_queue(job, monkeypatch, tmp_path):
    root, first = job
    second = new_scan(root, tmp_path)
    scan_vectorize.enqueue(root, first)
    scan_vectorize.enqueue(root, second)
    (root / first / scan_store.META_NAME).write_text("[1, 2]", encoding="utf-8")  # JSON이지만 묶음이 아니다
    assert run(root) == 1
    assert state(root, second) == "ready"


def test_unexpected_error_before_the_job_does_not_stop_the_queue(job, monkeypatch, tmp_path):
    root, first = job
    second = new_scan(root, tmp_path)
    scan_vectorize.enqueue(root, first)
    scan_vectorize.enqueue(root, second)
    real = scan_store.read_meta

    def read(r, sid):
        if sid == first:
            raise RuntimeError("boom")
        return real(r, sid)

    monkeypatch.setattr(scan_store, "read_meta", read)
    assert run(root) == 1
    monkeypatch.setattr(scan_store, "read_meta", real)
    assert state(root, first) == "queued" and state(root, second) == "ready"


def test_cancelled_job_is_skipped(job, monkeypatch):
    root, sid = job
    worker = Mock()
    monkeypatch.setattr(scan_vectorize, "run_vectorizer", worker)
    scan_vectorize.enqueue(root, sid)
    assert scan_store.vector_state(scan_vectorize.cancel(root, sid)) == "none"
    assert run(root) == 0
    assert state(root, sid) == "none"
    worker.assert_not_called()


def test_enqueue_rules(job):
    root, sid = job
    scan_vectorize.enqueue(root, sid)
    with pytest.raises(ScanStateError):
        scan_vectorize.enqueue(root, sid)
    run(root)
    d = scan_store.vector_dir(root, sid)
    assert state(root, sid) == "ready" and (d / "vector.svg").exists()
    assert scan_store.vector_state(scan_vectorize.enqueue(root, sid)) == "queued"
    assert not d.exists() or not any(d.iterdir())
    scan_vectorize.cancel(root, sid)
    scan_store.set_status(root, sid, "registered")
    with pytest.raises(ScanStateError):
        scan_vectorize.enqueue(root, sid)


def test_cancel_rules(job):
    root, sid = job
    scan_store.set_vector(root, sid, {"state": "running"})
    with pytest.raises(ScanStateError):
        scan_vectorize.cancel(root, sid)
    scan_store.clear_vector(root, sid)
    scan_vectorize.enqueue(root, sid)
    run(root)
    d = scan_store.vector_dir(root, sid)
    assert state(root, sid) == "ready" and (d / "vector.svg").exists()
    assert scan_store.vector_state(scan_vectorize.cancel(root, sid)) == "none"
    assert not d.exists()
    before = scan_store.read_meta(root, sid)
    assert scan_vectorize.cancel(root, sid) == before


def test_queue_keeps_arrival_order_after_cancel_and_requeue(job, monkeypatch, tmp_path):
    root, a = job
    b = new_scan(root, tmp_path)
    real, seen = scan_vectorize.run_vectorizer, []

    def worker(cmd, image, out_dir, *args, **kw):
        seen.append(Path(out_dir).parent.parent.name)  # <스캔 ID>/vector/work-*
        return real(cmd, image, out_dir, *args, **kw)

    monkeypatch.setattr(scan_vectorize, "run_vectorizer", worker)
    scan_vectorize.enqueue(root, a)
    scan_vectorize.enqueue(root, b)
    scan_vectorize.cancel(root, a)
    scan_vectorize.enqueue(root, a)
    assert run(root) == 2
    assert seen == [b, a]


def test_scan_cleared_while_running_keeps_no_result(job, monkeypatch):
    root, sid = job
    real = scan_vectorize.run_vectorizer

    def worker(*a, **k):
        scan_store.clear_vector(root, sid)  # 작업 중에 묶음이 지워졌다
        return real(*a, **k)

    monkeypatch.setattr(scan_vectorize, "run_vectorizer", worker)
    scan_vectorize.enqueue(root, sid)
    assert run(root) == 1
    assert state(root, sid) == "none"
    assert not (root / sid / scan_store.VECTOR_DIR / scan_store.VECTOR_SVG_NAME).exists()


def test_scan_deleted_while_running(job, monkeypatch):
    root, sid = job
    real = scan_vectorize.run_vectorizer

    def worker(*a, **k):
        shutil.rmtree(root / sid)
        return real(*a, **k)

    monkeypatch.setattr(scan_vectorize, "run_vectorizer", worker)
    scan_vectorize.enqueue(root, sid)
    assert run(root) == 1
    assert not (root / sid / scan_store.VECTOR_DIR).exists()


def test_scan_deleted_while_waiting(job):
    root, sid = job
    scan_vectorize.enqueue(root, sid)
    shutil.rmtree(root / sid)
    assert run(root) == 0


def test_meta_is_written_on_the_calling_thread(job, monkeypatch):
    root, sid = job
    real, threads = scan_store._write_meta, []

    def write(*a, **k):
        threads.append(threading.get_ident())
        return real(*a, **k)

    monkeypatch.setattr(scan_store, "_write_meta", write)
    scan_vectorize.enqueue(root, sid)
    threads.clear()
    caller = []

    async def main():
        caller.append(threading.get_ident())
        return await scan_vectorize.drain(root)

    assert asyncio.run(main()) == 1
    assert state(root, sid) == "ready"
    assert len(threads) >= 2 and set(threads) == set(caller)


def test_consume_wakes_on_enqueue_and_cleans_up(job):
    root, sid = job

    async def main():
        task = asyncio.create_task(scan_vectorize.consume(lambda: root))
        await asyncio.sleep(0)
        scan_vectorize.enqueue(root, sid)
        for _ in range(600):
            if state(root, sid) == "ready":
                break
            await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(main())
    assert state(root, sid) == "ready"
    assert scan_vectorize._wake is None


def mock_ollama(monkeypatch, handler):
    real = httpx.Client
    monkeypatch.setattr(scan_vectorize.httpx, "Client", lambda **k: real(transport=httpx.MockTransport(handler), **k))


def test_unload_ollama(monkeypatch):
    sent = []

    def handler(request):
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": "a:1"}, {"name": "b:2"}]})
        sent.append((request.url.path, request.read()))
        return httpx.Response(200, json={})

    mock_ollama(monkeypatch, handler)
    assert scan_vectorize.unload_ollama("http://ollama.test") == 2
    assert [(p, httpx.Response(200, content=b).json()) for p, b in sent] == [
        ("/api/generate", {"model": "a:1", "keep_alive": 0}),
        ("/api/generate", {"model": "b:2", "keep_alive": 0}),
    ]

    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    mock_ollama(monkeypatch, refuse)
    assert scan_vectorize.unload_ollama("http://ollama.test") == 0


def test_gpu_free_mib(monkeypatch):
    def out(text):
        return lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=text, stderr="")

    monkeypatch.setattr(scan_vectorize.subprocess, "run", out("9791\n16000\n"))
    assert scan_vectorize.gpu_free_mib() == 9791
    monkeypatch.setattr(scan_vectorize.subprocess, "run", out("[N/A]\n"))
    assert scan_vectorize.gpu_free_mib() is None
    monkeypatch.setattr(scan_vectorize.subprocess, "run", Mock(side_effect=FileNotFoundError("nvidia-smi")))
    assert scan_vectorize.gpu_free_mib() is None


@pytest.mark.parametrize("box", ["0 0 1024 512", "10 0 1024 1024", "0 0 0 0", None, "a b c d"])
def test_crop_svg_rejects_other_viewboxes(box):
    attr = "" if box is None else f' viewBox="{box}"'
    svg = f'<svg xmlns="http://www.w3.org/2000/svg"{attr}><line x1="0" y1="0" x2="1" y2="1"/></svg>'
    with pytest.raises(ValueError):
        scan_vectorize.crop_svg(svg, (1200, 900))


def frame(w=2048, h=1024):
    """정리본 2048×1024가 놓인 2048 정사각 틀. 자리는 pad_box가 (0, 512, 2048, 1024)다."""
    img = np.full((2048, 2048), 127, np.uint8)
    img[512:1536] = 255
    return img


def test_compare_masks_text_and_reports_both_sides():
    clean, vector = frame(), frame()
    clean[1000:1004, 200:1800] = 0
    vector[1000:1004, 200:1800] = 0
    vector[700:704, 200:900] = 0                      # 복원본에만 있는 선
    clean[1200:1230, 300:500] = 0                     # 정리본의 글자 덩어리. 상자로 가린다
    boxes = [(300, 1200 - 512, 500, 1230 - 512)]
    out, diff = scan_vectorize.compare(clean, vector, (2048, 1024), boxes, "Ø25 R3 120.5",
                                       '<svg xmlns="http://www.w3.org/2000/svg"><text>Ø25</text><text>R8</text></svg>')
    assert out["line_recall"] == 1.0 and out["line_precision"] < 1.0
    assert (out["only_clean"], out["only_clean_total"]) == (["120.5", "R3"], 2)
    assert (out["only_vector"], out["only_vector_total"]) == (["R8"], 1)
    assert diff.shape == (1024, 2048, 3)
    assert tuple(diff[701 - 512, 500]) == (255, 0, 0) and tuple(diff[1001 - 512, 500]) == (160, 160, 160)


def test_compare_without_boxes_counts_the_text():
    clean, vector = frame(), frame()
    clean[1000:1004, 200:1800] = 0
    vector[1000:1004, 200:1800] = 0
    clean[1200:1230, 300:500] = 0
    out, diff = scan_vectorize.compare(clean, vector, (2048, 1024), [], "", "<svg/>")
    assert out["line_recall"] < 1.0 and tuple(diff[1215 - 512, 400]) == (0, 0, 255)


def test_compare_caps_token_lists():
    text = " ".join(f"A{i}" for i in range(80))
    out, _ = scan_vectorize.compare(frame(), frame(), (2048, 1024), [], text, "<svg/>")
    assert len(out["only_clean"]) == 50 and out["only_clean_total"] == 80 and out["only_vector"] == []


def test_compare_blank_images_give_none():
    out, _ = scan_vectorize.compare(frame(), frame(), (2048, 1024), [], "", "<svg/>")
    assert out["line_recall"] is None and out["line_precision"] is None


def test_read_clean_asks_one_fast_worker_process(monkeypatch, tmp_path):
    start = Mock()
    extract = Mock(return_value=SimpleNamespace(full_text="Ø25", text_blocks=[
        {"text": "Ø25", "confidence": 0.9, "bbox": [[10, 20], [110, 22], [108, 40], [9, 38]]},
        {"text": "x", "confidence": 0.1, "bbox": []},
    ]))
    monkeypatch.setattr(scan_vectorize, "start_ocr_worker", start)
    monkeypatch.setattr(scan_vectorize, "extract_in_worker", extract)
    monkeypatch.setattr(scan_vectorize, "_ocr_worker", None)
    assert scan_vectorize.read_clean(tmp_path / "c.png") == ("Ø25", [(9, 20, 110, 40)])
    scan_vectorize.read_clean(tmp_path / "c.png")
    start.assert_called_once_with(fast_mode=True)  # 워커는 하나, 두 번째도 같은 워커에
    assert [c.args for c in extract.call_args_list] == [(start.return_value, tmp_path / "c.png")] * 2


def test_read_clean_drops_a_dead_worker(monkeypatch, tmp_path):
    start = Mock()
    extract = Mock(side_effect=[BrokenProcessPool("죽음"), SimpleNamespace(full_text="", text_blocks=[])])
    monkeypatch.setattr(scan_vectorize, "start_ocr_worker", start)
    monkeypatch.setattr(scan_vectorize, "extract_in_worker", extract)
    monkeypatch.setattr(scan_vectorize, "_ocr_worker", None)
    with pytest.raises(BrokenProcessPool):
        scan_vectorize.read_clean(tmp_path / "c.png")
    assert scan_vectorize._ocr_worker is None
    assert scan_vectorize.read_clean(tmp_path / "c.png") == ("", [])
    assert start.call_count == 2  # 죽은 워커를 버리고 새로 만들었다


def test_loop_stays_free_while_ocr_runs(job, monkeypatch):
    root, sid = job
    started, release = threading.Event(), threading.Event()

    def slow(p):
        started.set()
        assert release.wait(5)  # 루프가 풀어 준다. 글자 인식이 루프 스레드에서 돌면 아무도 풀지 못한다
        return "", []

    monkeypatch.setattr(scan_vectorize, "read_clean", slow)
    scan_vectorize.enqueue(root, sid)

    async def main():
        task = asyncio.create_task(scan_vectorize.drain(root))
        assert await asyncio.to_thread(started.wait, 5)
        release.set()
        return await task

    assert asyncio.run(main()) == 1
    assert state(root, sid) == "ready"


def test_job_saves_compare_and_diff(job, monkeypatch):
    root, sid = job
    monkeypatch.setattr(scan_vectorize, "read_clean", lambda p: ("Ø25 12", []))
    scan_vectorize.enqueue(root, sid)
    run(root)
    v = scan_store.read_meta(root, sid)["vector"]
    assert v["state"] == "ready" and v["only_clean"] == ["12"] and v["only_vector"] == []
    assert {"line_recall", "line_precision", "only_clean_total", "only_vector_total"} <= v.keys()
    d = scan_store.vector_dir(root, sid)
    with Image.open(d / "diff.png") as diff, Image.open(d / "vector.png") as png:
        assert diff.size == png.size and diff.mode == "RGB"


def test_ocr_failure_is_other(job, monkeypatch):
    root, sid = job
    monkeypatch.setattr(scan_vectorize, "read_clean", Mock(side_effect=RuntimeError(str(root))))
    scan_vectorize.enqueue(root, sid)
    run(root)
    assert scan_store.read_meta(root, sid)["vector"] == {"state": "failed", "error": scan_vectorize.REASONS["other"]}


def test_compare_scales_boxes_to_the_frame():
    clean, vector = frame(), frame()
    clean[1000:1004, 200:1800] = 0
    vector[1000:1004, 200:1800] = 0
    clean[1200:1230, 300:500] = 0                     # 글자 덩어리. 정리본 1024x512의 (150, 344)~(250, 359)가 틀에서 2배
    clean[1400:1430, 1200:1400] = 0                   # 가리지 않는 대조 덩어리
    out, diff = scan_vectorize.compare(clean, vector, (1024, 512), [(150, 344, 250, 359)], "", "<svg/>")
    assert tuple(diff[1215 - 512, 400]) == (255, 255, 255)        # 가려졌다
    assert tuple(diff[1415 - 512, 1300]) == (0, 0, 255) and out["line_recall"] < 1.0
