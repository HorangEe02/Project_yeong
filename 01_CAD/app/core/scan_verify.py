"""
사진 도면 대조.

기준(정답)과 결과를 견주는 순수 함수 모음이다. 파일을 읽거나 쓰지 않는다.

- 숫자 토큰: 글에서 숫자가 든 조각을 골라 세고, 재현율(M1)과 지어낸 비율(M2)을 낸다.
- 선 겹침: 두 이진 그림의 잉크가 허용 거리 안에서 서로 덮는 비율(M3)을 낸다.
"""

from __future__ import annotations

import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter

import cv2
import numpy as np

_DIAMETER_MARKS = str.maketrans({c: "Ø" for c in "φΦ⌀∅"})
_STRIP_CHARS = ".,;:()[]{}<>\"'*"
_MIN_INK_RANGE = 30  # 명암 차가 이보다 작으면 잉크가 없는 그림으로 본다
_GRAY = (160, 160, 160)


def number_tokens(text: str) -> Counter[str]:
    """공백으로 나눈 조각 가운데 숫자가 든 것을 NFKC·대문자·Ø 통일·앞뒤 기호 제거 뒤 센다."""
    text = unicodedata.normalize("NFKC", text).upper().translate(_DIAMETER_MARKS)
    pieces = (p.strip(_STRIP_CHARS) for p in text.split())
    return Counter(p for p in pieces if any(c.isdigit() for c in p))


def token_recall(ref: Counter, got: Counter) -> float | None:
    """정답 토큰 가운데 읽힌 비율(개수까지 센다). 정답이 비면 None."""
    total = sum(ref.values())
    return sum((ref & got).values()) / total if total else None


def invented_ratio(ref: Counter, got: Counter) -> float | None:
    """읽힌 토큰 가운데 정답에 없는 비율. 읽힌 것이 없으면 None."""
    total = sum(got.values())
    return (total - sum((ref & got).values())) / total if total else None


def token_diff(a: Counter, b: Counter) -> dict:
    return {"only_a": dict(a - b), "only_b": dict(b - a)}


def line_tol(h: int, w: int) -> int:
    """허용 거리(픽셀). 긴 변 2048에서 3이고 비례해 늘고 준다."""
    return max(1, round(3 * max(h, w) / 2048))


def binarize(gray: np.ndarray) -> np.ndarray:
    """Otsu로 가른 잉크(문턱보다 어두운 쪽)가 참인 그림. 명암 차가 작으면 전부 거짓."""
    if int(gray.max()) - int(gray.min()) < _MIN_INK_RANGE:
        return np.zeros(gray.shape, bool)
    _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    return ink > 0


def _widen(ink: np.ndarray, tol: int) -> np.ndarray:
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * tol + 1, 2 * tol + 1))
    return cv2.dilate(ink.astype(np.uint8), kernel) > 0


def _covered(ref_ink: np.ndarray, test_ink: np.ndarray, tol: int | None) -> tuple[np.ndarray, np.ndarray]:
    """(정답 잉크 중 견줄 잉크가 덮은 곳, 견줄 잉크 중 정답 잉크가 덮은 곳)."""
    if tol is None:
        tol = line_tol(*ref_ink.shape)
    return ref_ink & _widen(test_ink, tol), test_ink & _widen(ref_ink, tol)


def line_overlap(ref_ink: np.ndarray, test_ink: np.ndarray, tol: int | None = None) -> tuple[float | None, float | None]:
    """(재현율, 정밀도). 분모가 0인 쪽은 None."""
    ref_hit, test_hit = _covered(ref_ink, test_ink, tol)
    n_ref, n_test = int(ref_ink.sum()), int(test_ink.sum())
    return (ref_hit.sum() / n_ref if n_ref else None, test_hit.sum() / n_test if n_test else None)


def diff_image(ref_ink: np.ndarray, test_ink: np.ndarray, tol: int | None = None) -> np.ndarray:
    """BGR 그림. 흰 바탕, 서로 덮인 잉크는 회색, 정답에만 있으면 파랑, 견줄 그림에만 있으면 빨강."""
    ref_hit, test_hit = _covered(ref_ink, test_ink, tol)
    out = np.full((*ref_ink.shape, 3), 255, np.uint8)
    out[ref_hit | test_hit] = _GRAY
    out[ref_ink & ~ref_hit] = (255, 0, 0)
    out[test_ink & ~test_hit] = (0, 0, 255)
    return out


def svg_texts(svg: str) -> list[str]:
    """<text> 요소마다 그 안의 글을 이어 붙인 문자열(빈 것은 뺀다). sanitize_svg를 거친 SVG만 받는다."""
    root = ET.fromstring(svg)
    texts = ("".join(el.itertext()) for el in root.iter() if el.tag.rpartition("}")[2] == "text")
    return [t for t in texts if t]
