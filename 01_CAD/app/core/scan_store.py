"""
사진 스캔 저장소.

사진 한 장을 폴더 하나(original.jpg, clean.png, meta.json)로 보관한다.
스캔 폴더의 모양을 아는 곳은 이 모듈뿐이다. 라우터는 여기를 거쳐서만 스캔을 만진다.
meta.json에는 서버의 파일 경로를 넣지 않는다.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import time
import uuid
from pathlib import Path, PureWindowsPath

from PIL import Image

from core import scan_cleanup

ORIGINAL_NAME, CLEAN_NAME, META_NAME = "original.jpg", "clean.png", "meta.json"
VECTOR_DIR = "vector"
VECTOR_SVG_NAME, VECTOR_PNG_NAME, DIFF_NAME = "vector.svg", "vector.png", "diff.png"
RESTART_ERROR = "서버가 다시 시작되어 멈췄습니다."
UNREGISTERED_TTL_S = 24 * 3600

_ID_RE = re.compile(r"[0-9a-f]{32}")
_STATUSES = ("cleaned", "registering", "registered")
_VECTOR_STATES = ("queued", "running", "ready", "failed")
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


class ScanNotFound(Exception):
    """ID 모양이 틀리거나 폴더가 없거나 meta를 읽을 수 없다."""


class ScanStateError(Exception):
    """지금 상태에서는 할 수 없다."""


class InvalidCorners(Exception):
    """모서리 네 점이 valid_quad가 아니다."""


def safe_stem(file_name: str) -> str:
    stem = PureWindowsPath(file_name).stem
    stem = re.sub(r"[^\w.\-]", "_", stem).strip("._ ")[:80]
    if not stem:
        return "photo"
    return f"_{stem}" if stem.upper() in _RESERVED else stem


def _is_num(v) -> bool:
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:  # 아주 큰 정수
        return False


def valid_quad(corners, width: int, height: int) -> bool:
    """왼쪽 위부터 시계 방향(y가 아래로 느는 좌표)인 볼록 사각형이 그림 안에 있고 넓이가 1% 이상인가."""
    if not isinstance(corners, (list, tuple)) or len(corners) != 4:
        return False
    pts = []
    for p in corners:
        if not isinstance(p, (list, tuple)) or len(p) != 2 or not all(_is_num(v) for v in p):
            return False
        x, y = p
        if not (0 <= x <= width and 0 <= y <= height):
            return False
        pts.append((float(x), float(y)))
    for i in range(4):
        (x0, y0), (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % 4], pts[(i + 2) % 4]
        if (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1) <= 0:
            return False
    area = abs(sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1] for i in range(4))) / 2
    return area >= 0.01 * width * height


def scan_path(root: Path, scan_id: str) -> Path:
    if not isinstance(scan_id, str) or not _ID_RE.fullmatch(scan_id):
        raise ScanNotFound(scan_id if isinstance(scan_id, str) else "")
    d = root / scan_id
    if not d.is_dir():
        raise ScanNotFound(scan_id)
    return d


def read_meta(root: Path, scan_id: str) -> dict:
    d = scan_path(root, scan_id)
    try:
        meta = json.loads((d / META_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ScanNotFound(scan_id) from e
    if not isinstance(meta, dict):
        raise ScanNotFound(scan_id)
    return meta


def _write_meta(d: Path, meta: dict) -> None:
    tmp = d / (META_NAME + ".tmp")
    tmp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, d / META_NAME)


def _result_fields(res: scan_cleanup.CleanResult) -> dict:
    return {
        "corners": [[float(x), float(y)] for x, y in res.corners],
        "paper_found": bool(res.paper_found),
        "quality": res.quality,
    }


def create_scan(root: Path, photo_path: Path, file_name: str) -> dict:
    bgr = scan_cleanup.load_photo(photo_path)  # 못 읽으면 ValueError. 폴더를 만들기 전에 부른다
    height, width = bgr.shape[:2]
    scan_id = uuid.uuid4().hex
    d = root / scan_id
    d.mkdir(parents=True)
    try:
        scan_cleanup.save_original(bgr, d / ORIGINAL_NAME)
        res = scan_cleanup.clean_photo(bgr)
        Image.fromarray(res.image).save(d / CLEAN_NAME, "PNG")
        meta = {
            "scan_id": scan_id,
            "status": "cleaned",
            "created": time.time(),
            "file_stem": safe_stem(file_name),
            "width": int(width),
            "height": int(height),
            **_result_fields(res),
            "drawing_id": "",
        }
        _write_meta(d, meta)
    except BaseException:
        shutil.rmtree(d, ignore_errors=True)
        raise
    return meta


def reclean(root: Path, scan_id: str, corners: list[list[float]]) -> dict:
    meta = read_meta(root, scan_id)
    if meta.get("status") != "cleaned":
        raise ScanStateError(meta.get("status", ""))
    if vector_state(meta) in ("queued", "running"):
        raise ScanStateError("복원본 작업 중")
    if not valid_quad(corners, meta["width"], meta["height"]):
        raise InvalidCorners()
    d = root / scan_id
    try:
        bgr = scan_cleanup.load_photo(d / ORIGINAL_NAME)
    except ValueError as e:  # 원본이 없거나 못 읽는다
        raise ScanStateError("원본 없음") from e
    res = scan_cleanup.clean_photo(bgr, [[float(x), float(y)] for x, y in corners])
    tmp = d / "clean.tmp.png"
    try:
        Image.fromarray(res.image).save(tmp, "PNG")
        os.replace(tmp, d / CLEAN_NAME)
    except OSError as e:  # 정리본을 내려받는 중이면 Windows는 바꾸기를 거절한다
        tmp.unlink(missing_ok=True)
        raise ScanStateError("정리본이 사용 중") from e
    meta.update(_result_fields(res))
    meta.pop("vector", None)  # 정리본이 바뀌었으니 옛 복원본은 무효다
    _write_meta(d, meta)  # 그림을 바꾼 뒤에 meta를 쓴다
    shutil.rmtree(d / VECTOR_DIR, ignore_errors=True)
    return meta


def vector_state(meta: dict) -> str:
    v = meta.get("vector")
    state = v.get("state") if isinstance(v, dict) else None
    return state if state in _VECTOR_STATES else "none"


def vector_dir(root: Path, scan_id: str) -> Path:
    return scan_path(root, scan_id) / VECTOR_DIR


def set_vector(root: Path, scan_id: str, vector: dict) -> dict:
    if vector.get("state") not in _VECTOR_STATES:
        raise ValueError(f"알 수 없는 복원본 상태: {vector.get('state')}")
    meta = read_meta(root, scan_id)
    meta["vector"] = vector
    _write_meta(root / scan_id, meta)
    return meta


def clear_vector(root: Path, scan_id: str) -> dict:
    meta = read_meta(root, scan_id)
    if meta.pop("vector", None) is not None:
        _write_meta(root / scan_id, meta)
    shutil.rmtree(root / scan_id / VECTOR_DIR, ignore_errors=True)
    return meta


def fail_unfinished(root: Path) -> int:
    """서버가 뜰 때 부른다. 만들던 중이던 복원본을 실패로 돌린다."""
    if not root.is_dir():
        return 0
    n = 0
    for d in root.iterdir():
        try:
            if vector_state(read_meta(root, d.name)) in ("queued", "running"):
                set_vector(root, d.name, {"state": "failed", "error": RESTART_ERROR})
                n += 1
        except (ScanNotFound, OSError):
            continue
    return n


def set_status(root: Path, scan_id: str, status: str, drawing_id: str = "") -> dict:
    if status not in _STATUSES:
        raise ValueError(f"알 수 없는 상태: {status}")
    meta = read_meta(root, scan_id)
    meta["status"] = status
    if drawing_id:
        meta["drawing_id"] = drawing_id
    _write_meta(root / scan_id, meta)
    return meta


def drop_images(root: Path, scan_id: str) -> None:
    d = scan_path(root, scan_id)
    for name in (ORIGINAL_NAME, CLEAN_NAME):
        (d / name).unlink(missing_ok=True)
    shutil.rmtree(d / VECTOR_DIR, ignore_errors=True)


def delete_scan(root: Path, scan_id: str) -> None:
    try:
        d = scan_path(root, scan_id)
    except ScanNotFound:
        return
    shutil.rmtree(d)


def sweep(root: Path, now: float | None = None) -> int:
    if not root.is_dir():
        return 0
    now = time.time() if now is None else now
    removed = 0
    for d in root.iterdir():
        try:
            meta = read_meta(root, d.name)
            if now - float(meta["created"]) <= UNREGISTERED_TTL_S:
                continue
            status = meta.get("status")
            # 등록하지 않은 것, 그리고 원본으로 등록하고 meta만 남은 것
            if status == "cleaned" or (status == "registered" and not (d / ORIGINAL_NAME).exists()):
                shutil.rmtree(d)
                removed += 1
        except (ScanNotFound, KeyError, TypeError, ValueError, OSError):
            continue
    return removed
