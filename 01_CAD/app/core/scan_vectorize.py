"""
복원본(vector)을 만드는 작업.

기다리는 스캔을 한 장씩 차례로 돌린다: GPU 준비 → 워커 → 거르기 → 그리기 → 자르기.
meta.json은 이벤트 루프 스레드에서 scan_store로만 쓰고, 스레드로 넘긴 일은 vector/ 안의 파일만 쓴다.
meta.json에는 REASONS의 글만 남긴다. 예외 글과 경로는 로그에만 둔다.
정리본의 글자 인식은 따로 띄운 워커 프로세스에서 돈다(엔진이 GIL을 쥐고 돌아 같은 프로세스의 스레드로는 이벤트 루프가 굶는다).

계약: enqueue, cancel, drain은 이벤트 루프 스레드에서 부른다(경로는 async def). 시험에서는 루프가 돌지 않을 때 불러도 된다.
consume이 도는 동안 다른 스레드에서 부르면 안전하지 않다(상태를 읽고 쓰는 사이에 await가 없다는 보장이 깨진다).
"""

from __future__ import annotations

import asyncio
import math
import shutil
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from typing import Callable

import httpx
import numpy as np
from loguru import logger
from PIL import Image

from config.settings import settings
from core import scan_store
from core.ocr import extract_in_worker, start_ocr_worker
from core.scan_cleanup import model_input, pad_box
from core.scan_store import ScanNotFound, ScanStateError
from core.scan_verify import binarize, diff_image, line_overlap, number_tokens, svg_texts, token_diff
from core.svg_sanitize import SVG_NS, sanitize_svg
from core.vectorizer_client import render_svg, run_vectorizer

REASONS = {
    "timeout": "시간 안에 끝나지 않았습니다.",
    "unclosed": "그림을 끝까지 그리지 못했습니다.",
    "rejected": "받아들일 수 없는 SVG가 나왔습니다.",
    "gpu": "GPU 메모리가 부족합니다.",
    "start": "복원 도구를 시작하지 못했습니다.",
    "other": "복원본을 만들지 못했습니다.",
}
RENDER_SIZE = 2048
TEXT_PAD = 8  # 글 상자를 2048 틀에서 사방으로 넓히는 픽셀
TOKEN_CAP = 50

_ocr_worker: ProcessPoolExecutor | None = None  # read_clean이 처음 부를 때 만드는 fast 엔진 워커 프로세스

_pending: deque[str] = deque()
_wake: asyncio.Event | None = None  # consume이 도는 동안만 있다


class _Failed(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def available() -> bool:
    return bool(settings.vectorizer_cmd)


def enqueue(root: Path, scan_id: str) -> dict:
    """이벤트 루프 스레드에서만 부른다(모듈 docstring의 계약)."""
    meta = scan_store.read_meta(root, scan_id)
    state = scan_store.vector_state(meta)
    if meta.get("status") != "cleaned" or state in ("queued", "running"):
        raise ScanStateError(state)
    if state != "none":  # 앞 결과(묶음과 파일)를 버리고 다시 만든다
        scan_store.clear_vector(root, scan_id)
    meta = scan_store.set_vector(root, scan_id, {"state": "queued"})
    if scan_id in _pending:  # 취소된 채 남은 옛 자리를 빼고 맨 뒤에 하나만 둔다(들어온 순서)
        _pending.remove(scan_id)
    _pending.append(scan_id)
    if _wake is not None:
        _wake.set()
    return meta


def cancel(root: Path, scan_id: str) -> dict:
    """이벤트 루프 스레드에서만 부른다(모듈 docstring의 계약)."""
    meta = scan_store.read_meta(root, scan_id)
    if scan_store.vector_state(meta) == "running":
        raise ScanStateError("running")
    return scan_store.clear_vector(root, scan_id)  # 목록에서는 빼지 않는다. drain이 queued가 아니면 건너뛴다


async def drain(root: Path) -> int:
    """이벤트 루프 스레드에서만 부른다(모듈 docstring의 계약)."""
    n = 0
    while _pending:
        scan_id = _pending.popleft()
        try:
            if scan_store.vector_state(scan_store.read_meta(root, scan_id)) != "queued":
                continue
            scan_store.set_vector(root, scan_id, {"state": "running"})  # 읽기와 쓰기 사이에 await가 없다
        except Exception as e:  # 한 장을 못 읽어도 뒤의 장은 돈다
            logger.info(f"복원본 대기열에서 건너뜀: {scan_id} {e!r}")
            continue
        n += 1
        try:
            vector = await _make(root, scan_id)
        except _Failed as e:
            vector = {"state": "failed", "error": REASONS[e.reason]}
        except Exception:
            logger.exception(f"복원본을 만들지 못함: {scan_id}")
            vector = {"state": "failed", "error": REASONS["other"]}
        _record(root, scan_id, vector)
    return n


def _record(root: Path, scan_id: str, vector: dict) -> None:
    """결과를 쓴다. 다시 읽은 상태가 아직 running일 때만 쓰고, 아니면 버린다. 읽기와 쓰기 사이에 await가 없다."""
    try:
        current = scan_store.vector_state(scan_store.read_meta(root, scan_id))
    except (ScanNotFound, OSError):
        current = None  # 만드는 사이에 스캔이 지워졌다
    try:
        if current == "running":
            scan_store.set_vector(root, scan_id, vector)
            return
        logger.info(f"복원본 결과를 버림: {scan_id} 지금 상태 {current}")
        if current != "ready":  # 지켜야 할 복원본이 없으니 이번 실행이 남긴 것을 지운다
            shutil.rmtree(root / scan_id / scan_store.VECTOR_DIR, ignore_errors=True)
        if current is None:
            (root / scan_id).rmdir()  # 이번 실행이 되살린 빈 폴더만. 다른 것이 남았으면 OSError로 그대로 둔다
    except (ScanNotFound, OSError) as e:
        logger.info(f"복원본 결과를 정리하지 못함: {scan_id} {e!r}")


async def consume(root_of: Callable[[], Path]) -> None:
    global _wake
    event = _wake = asyncio.Event()
    try:
        while True:
            event.clear()
            try:
                await drain(root_of())
            except Exception:
                logger.exception("복원본 대기열 처리 실패")
            await event.wait()
    finally:
        _wake = None  # 닫힌 루프의 Event를 enqueue가 건드리지 않게


def unload_ollama(base_url: str, timeout_s: float = 5.0) -> int:
    try:
        with httpx.Client(base_url=base_url, timeout=timeout_s) as client:
            r = client.get("/api/ps")
            r.raise_for_status()
            names = [m["name"] for m in r.json().get("models", [])]
            for name in names:
                client.post("/api/generate", json={"model": name, "keep_alive": 0}).raise_for_status()
            return len(names)
    except Exception as e:
        logger.info(f"Ollama 모델을 내리지 못함: {e!r}")
        return 0


def gpu_free_mib() -> int | None:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            shell=False, timeout=10, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        ).stdout
        return int(out.splitlines()[0].strip())
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def crop_svg(svg: str, clean_wh: tuple[int, int]) -> str:
    """sanitize_svg를 거친 글만 받는다. 정사각 viewBox를 model_input 안의 정리본 자리로 줄이고,
    그 자리를 덮는 흰 사각형을 맨 앞에 깐다(모델은 배경 없이 짙은 회색으로 그려 어두운 화면에서 안 보인다)."""
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as e:
        raise ValueError("SVG를 읽지 못했다") from e
    if root.tag != f"{{{SVG_NS}}}svg":
        raise ValueError("루트가 svg가 아니다")
    try:
        box = [float(v) for v in (root.get("viewBox") or "").replace(",", " ").split()]
    except ValueError as e:
        raise ValueError("viewBox가 숫자가 아니다") from e
    if len(box) != 4 or box[0] != 0 or box[1] != 0 or box[2] != box[3] or not 0 < box[2] < math.inf:
        raise ValueError("viewBox가 0 0 S S 꼴이 아니다")
    k = box[2] / RENDER_SIZE
    x0, y0, w2, h2 = pad_box(*clean_wh, size=RENDER_SIZE)
    sx, sy, sw, sh = (str(round(v * k, 4)) for v in (x0, y0, w2, h2))
    root.set("viewBox", f"{sx} {sy} {sw} {sh}")
    root.insert(0, ET.Element(f"{{{SVG_NS}}}rect",
                              {"x": sx, "y": sy, "width": sw, "height": sh, "fill": "#fff", "stroke": "none"}))
    root.set("width", str(w2))
    root.set("height", str(h2))
    for el in root.iter():  # default_namespace는 접두사 없는 속성을 거절하므로 sanitize_svg처럼 xmlns를 직접 단다
        el.tag = el.tag.rpartition("}")[2]
    root.set("xmlns", SVG_NS)
    return ET.tostring(root, encoding="unicode")


async def _make(root: Path, scan_id: str) -> dict:
    """2~6단계. 다 되면 ready 묶음, 이유가 있는 실패는 _Failed."""
    t0 = time.monotonic()
    cmd = list(settings.vectorizer_cmd)
    await asyncio.to_thread(unload_ollama, settings.ollama_base_url)
    free = await asyncio.to_thread(gpu_free_mib)
    if free is None:
        logger.info("GPU 여유를 알 수 없어 확인을 건너뜀")
    elif free < settings.vectorizer_min_free_mib:
        logger.warning(f"GPU 여유 {free} MiB가 하한 {settings.vectorizer_min_free_mib} MiB보다 적어 복원본을 만들지 않음")
        raise _Failed("gpu")
    d = scan_store.vector_dir(root, scan_id)
    work, clean_wh = await asyncio.to_thread(_prepare, d, root / scan_id / scan_store.CLEAN_NAME)
    try:
        result = await asyncio.to_thread(
            run_vectorizer, cmd, work / "model_input.png", work, settings.vectorizer_timeout_s)
    except ValueError as e:  # 명령이나 경로 확인에서 거절
        logger.info(f"워커 명령 거절: {e}")
        raise _Failed("start") from e
    if not result.get("ok"):
        error = str(result.get("error", ""))
        logger.info(f"워커 실패: {error}")
        if error == "timeout":
            raise _Failed("timeout")
        if error.startswith("워커를 시작하지 못했다"):
            raise _Failed("start")
        if error == "no closed svg":
            raise _Failed("unclosed")
        raise _Failed("other")
    await asyncio.to_thread(_finish, cmd, d, work, clean_wh)
    text, boxes = await asyncio.to_thread(read_clean, root / scan_id / scan_store.CLEAN_NAME)
    compared = await asyncio.to_thread(_compare_files, d, work, clean_wh, boxes, text)
    return {"state": "ready", "seconds": round(time.monotonic() - t0, 1),
            "model": str(result.get("model", "")), "revision": str(result.get("revision", "")), **compared}


def _prepare(d: Path, clean: Path) -> tuple[Path, tuple[int, int]]:
    """3단계. vector/를 비우고 이번 실행의 작업 폴더에 모델 입력을 쓴다."""
    shutil.rmtree(d, ignore_errors=True)  # 지우지 못한 것은 남아도 된다. 이번 결과는 새 작업 폴더와 새로 쓴 파일뿐이다
    work = d / f"work-{uuid.uuid4().hex[:8]}"
    work.mkdir(parents=True)
    with Image.open(clean) as im:
        gray = np.asarray(im.convert("L"))
    model_input(gray, size=RENDER_SIZE).save(work / "model_input.png", "PNG")
    return work, (gray.shape[1], gray.shape[0])


def _finish(cmd: list[str], d: Path, work: Path, clean_wh: tuple[int, int]) -> None:
    """5~6단계. 걸러 그리고, 정리본 자리로 잘라 vector.svg와 vector.png를 쓴다."""
    raw = (work / "vector.raw.svg").read_text(encoding="utf-8")
    try:
        full = sanitize_svg(raw)
        cropped = crop_svg(full, clean_wh)
    except ValueError as e:  # SvgRejected도 ValueError다
        logger.info(f"SVG 거절: {e}")
        raise _Failed("rejected") from e
    (work / "full.svg").write_text(full, encoding="utf-8")
    if not render_svg(cmd, work / "full.svg", work / "full.png", size=RENDER_SIZE):
        raise _Failed("other")
    x0, y0, w2, h2 = pad_box(*clean_wh, size=RENDER_SIZE)
    with Image.open(work / "full.png") as im:
        im.crop((x0, y0, x0 + w2, y0 + h2)).save(d / scan_store.VECTOR_PNG_NAME, "PNG")
    (d / scan_store.VECTOR_SVG_NAME).write_text(cropped, encoding="utf-8")


def read_clean(path: Path) -> tuple[str, list[tuple[int, int, int, int]]]:
    """fast 방식 글자 인식을 워커 프로세스에서 돌린다. (전체 글, 글 상자 목록). 상자는 (x1, y1, x2, y2)이고 정리본의 픽셀 좌표다. 끝날 때까지 기다리므로 이벤트 루프 스레드에서 부르지 않는다."""
    global _ocr_worker
    if _ocr_worker is None:
        _ocr_worker = start_ocr_worker(fast_mode=True)
    try:
        result = extract_in_worker(_ocr_worker, path)
    except BrokenProcessPool:
        _ocr_worker = None  # 죽은 워커는 버린다. 다음 작업이 새로 만든다
        raise
    boxes = []
    for block in result.text_blocks:
        pts = block.get("bbox")
        if not pts:
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        boxes.append((int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))))
    return result.full_text, boxes


def compare(model_input: np.ndarray, rendered: np.ndarray, clean_wh: tuple[int, int],
            boxes: list[tuple[int, int, int, int]], ocr_text: str, svg: str) -> tuple[dict, np.ndarray]:
    """(vector 묶음에 더할 여섯 값, 정리본 자리로 자른 다른 곳 그림 RGB). 자르기를 이진화보다 먼저 한다(채운 띠가 잉크가 되지 않게)."""
    w, h = clean_wh
    x0, y0, w2, h2 = pad_box(w, h, size=RENDER_SIZE)
    clean_ink = binarize(model_input[y0:y0 + h2, x0:x0 + w2])
    vector_ink = binarize(rendered[y0:y0 + h2, x0:x0 + w2])
    k = w2 / w
    for bx1, by1, bx2, by2 in boxes:  # 글자는 두 그림에서 모두 지운다
        sl = (slice(max(0, int(by1 * k) - TEXT_PAD), max(0, int(by2 * k) + TEXT_PAD + 1)),
              slice(max(0, int(bx1 * k) - TEXT_PAD), max(0, int(bx2 * k) + TEXT_PAD + 1)))
        clean_ink[sl] = False
        vector_ink[sl] = False
    recall, precision = line_overlap(clean_ink, vector_ink)
    diff = token_diff(number_tokens(ocr_text), number_tokens("\n".join(svg_texts(svg))))
    only_clean, only_vector = diff["only_a"], diff["only_b"]
    out = {
        "line_recall": None if recall is None else round(float(recall), 3),
        "line_precision": None if precision is None else round(float(precision), 3),
        "only_clean": sorted(only_clean)[:TOKEN_CAP], "only_vector": sorted(only_vector)[:TOKEN_CAP],
        "only_clean_total": sum(only_clean.values()), "only_vector_total": sum(only_vector.values()),
    }
    return out, diff_image(clean_ink, vector_ink)[:, :, ::-1].copy()


def _compare_files(d: Path, work: Path, clean_wh: tuple[int, int],
                   boxes: list[tuple[int, int, int, int]], text: str) -> dict:
    """작업 폴더의 파일로 compare를 돌리고 diff.png를 vector/에 쓴다."""
    with Image.open(work / "model_input.png") as a, Image.open(work / "full.png") as b:
        model_in, rendered = np.asarray(a.convert("L")), np.asarray(b.convert("L"))
    svg = (work / "full.svg").read_text(encoding="utf-8")
    out, diff = compare(model_in, rendered, clean_wh, boxes, text, svg)
    Image.fromarray(diff, "RGB").save(d / scan_store.DIFF_NAME, "PNG")
    return out
