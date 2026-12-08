"""
사진 도면 정리.

휴대폰으로 찍은 종이 도면에서 종이를 찾아 펴고, 조명을 고르고, 대비를 늘려
벡터화 모델에 넣을 "정리본"(종이가 밝은 회색 그림)을 만든다.

그림 파일은 cv2.imread/imwrite로 다루지 않는다(한글 경로를 못 읽는다). Pillow를 쓴다.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

MAX_PIXELS = 60_000_000
WARP_LONG_SIDE = 4096
MIN_PAPER_AREA, MAX_PAPER_AREA = 0.20, 0.95
RECIPES = ("gray", "binary")

_LOW_RES_LONG_SIDE = 2000
_MODEL_PAD_GRAY = 127  # 모델 카드의 ImageOps.pad 채움색


@dataclass
class CleanResult:
    image: np.ndarray  # uint8 회색 H×W, 종이가 밝다
    corners: list[list[float]]  # 원본 좌표 [x, y] 넷, 왼쪽 위부터 시계 방향
    paper_found: bool
    quality: dict  # {"long_side": int, "low_res": bool, "blur": float, "inverted": bool}


def load_photo(path: Path) -> np.ndarray:
    """BGR uint8, EXIF 방향 적용. 못 읽거나 MAX_PIXELS를 넘으면 ValueError."""
    try:
        # Pillow의 한도(약 8,950만)는 MAX_PIXELS보다 커서, 넘는 그림은 어차피 거절 대상이다.
        # 1~2배 사이의 경고는 오류로 올려 ValueError로 모으고, 2배 넘는 예외도 함께 잡는다.
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as im:
                if im.width * im.height > MAX_PIXELS:
                    raise ValueError(f"사진이 너무 큽니다: {im.width}x{im.height}")
                rgb = ImageOps.exif_transpose(im).convert("RGB")
    except (OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as e:  # 못 읽는 파일, 잘린 파일, 폭탄 검사
        raise ValueError(f"그림으로 읽을 수 없습니다: {e}") from e
    return cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)


def save_original(bgr: np.ndarray, path: Path) -> None:
    """JPEG 품질 95, 메타데이터 없음(exif를 넘기지 않으면 Pillow는 쓰지 않는다)."""
    Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).save(path, "JPEG", quality=95)


def find_paper(bgr: np.ndarray) -> tuple[list[list[float]], bool]:
    h, w = bgr.shape[:2]
    whole = [[0, 0], [w, 0], [w, h], [0, h]]

    s = min(1.0, 1000 / max(h, w))
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    # 닫기로 가는 선(잉크)을 지운 뒤 종이/책상을 가른다
    closed = cv2.morphologyEx(
        small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    )
    if int(closed.max()) - int(closed.min()) < 40:  # 책상이 안 보이는 스캔
        return whole, False
    _, mask = cv2.threshold(cv2.GaussianBlur(closed, (9, 9), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if n < 2:
        return whole, False
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    # 넓이는 윤곽이 두른 넓이가 아니라 덩어리의 픽셀 수(선으로만 된 테두리를 종이로 보지 않게)
    area = stats[k, cv2.CC_STAT_AREA] / (small.shape[0] * small.shape[1])
    if not MIN_PAPER_AREA <= area <= MAX_PAPER_AREA:
        return whole, False

    contours, _ = cv2.findContours((labels == k).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hull = cv2.convexHull(max(contours, key=cv2.contourArea))
    quad = cv2.approxPolyDP(hull, 0.02 * cv2.arcLength(hull, True), True)
    if len(quad) != 4:
        return whole, False
    return _order_corners((quad.reshape(4, 2) / s).tolist()), True


def _order_corners(pts: list[list[float]]) -> list[list[float]]:
    """왼쪽 위부터 시계 방향."""
    p = np.array(pts, np.float32)
    tl = p[np.argmin(p.sum(axis=1))]
    br = p[np.argmax(p.sum(axis=1))]
    tr = p[np.argmin(p[:, 1] - p[:, 0])]
    bl = p[np.argmax(p[:, 1] - p[:, 0])]
    return [[float(x), float(y)] for x, y in (tl, tr, br, bl)]


def _warp(gray: np.ndarray, corners: list[list[float]]) -> np.ndarray:
    src = np.float32(corners)
    top, bottom = np.linalg.norm(src[1] - src[0]), np.linalg.norm(src[2] - src[3])
    left, right = np.linalg.norm(src[3] - src[0]), np.linalg.norm(src[2] - src[1])
    w, h = max(top, bottom), max(left, right)
    s = min(1.0, WARP_LONG_SIDE / max(w, h))  # 줄이기만 하고 키우지 않는다
    ow, oh = max(1, round(w * s)), max(1, round(h * s))
    dst = np.float32([[0, 0], [ow, 0], [ow, oh], [0, oh]])
    return cv2.warpPerspective(gray, cv2.getPerspectiveTransform(src, dst), (ow, oh), flags=cv2.INTER_LINEAR)


def _flatten_light(gray: np.ndarray) -> np.ndarray:
    """배경(종이의 밝기 얼룩)을 구해 나눈다. float32 0~255."""
    h, w = gray.shape
    s = min(1.0, 512 / max(h, w))
    small = cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    bg = cv2.morphologyEx(small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    bg = cv2.medianBlur(bg, 21)
    bg = cv2.resize(bg, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.clip(gray.astype(np.float32) / np.maximum(bg, 1).astype(np.float32) * 255, 0, 255)


def clean_photo(
    bgr: np.ndarray, corners: list[list[float]] | None = None, recipe: str = "gray"
) -> CleanResult:
    if recipe not in RECIPES:
        raise ValueError(f"알 수 없는 정리 방식: {recipe}")
    if corners is None:
        corners, found = find_paper(bgr)
    else:
        found = True

    flat = _warp(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), corners)
    long_side = max(flat.shape)

    r = min(1.0, 1024 / long_side)
    probe = cv2.resize(flat, None, fx=r, fy=r, interpolation=cv2.INTER_AREA)
    blur = float(cv2.Laplacian(probe, cv2.CV_64F).var())

    inverted = bool(np.median(flat) < 128)
    if inverted:
        flat = 255 - flat

    div = _flatten_light(flat)
    if recipe == "gray":
        # 검은 점은 잉크의 가장 짙은 쪽(0.1 백분위)이다. 0.5는 잉크의 밝은 가장자리에 걸려 흐린 도면의 획을 뭉갰다(val, RESULTS.md)
        lo = float(np.percentile(div, 0.1))
        out = np.clip((div - lo) / max(255 - lo, 1) * 255, 0, 255).astype(np.uint8)
    else:
        window = max(3, (long_side // 80) | 1)
        out = cv2.adaptiveThreshold(
            div.astype(np.uint8), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, window, 10
        )

    quality = {
        "long_side": int(long_side),
        "low_res": bool(long_side < _LOW_RES_LONG_SIDE),
        "blur": blur,
        "inverted": inverted,
    }
    return CleanResult(image=out, corners=corners, paper_found=found, quality=quality)


def pad_box(w: int, h: int, size: int = 2048) -> tuple[int, int, int, int]:
    """model_input의 정사각 틀 안에서 그림이 놓인 (x0, y0, w2, h2). ImageOps.pad와 같은 반올림."""
    if w / h > 1:
        w2, h2 = size, round(h / w * size)
    elif w / h < 1:
        w2, h2 = round(w / h * size), size
    else:
        w2, h2 = size, size
    x0 = round((size - w2) * 0.5) if w2 != size else 0
    y0 = round((size - h2) * 0.5) if h2 != size else 0
    return x0, y0, w2, h2


def model_input(gray: np.ndarray, size: int = 2048) -> Image.Image:
    """모델 카드와 같은 전처리: 가운데 맞춤, BICUBIC, 회색 127으로 채운 size×size 'L' 그림."""
    return ImageOps.pad(
        Image.fromarray(gray), (size, size), method=Image.Resampling.BICUBIC, color=_MODEL_PAD_GRAY
    )
