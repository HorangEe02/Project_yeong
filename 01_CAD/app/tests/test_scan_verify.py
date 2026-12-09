"""사진 도면 대조 모듈 테스트: 숫자 토큰(M1·M2)과 선 잉크 겹침(M3)"""

from __future__ import annotations

from collections import Counter

import numpy as np

from core.scan_verify import (
    binarize,
    diff_image,
    invented_ratio,
    line_overlap,
    line_tol,
    number_tokens,
    svg_texts,
    token_diff,
    token_recall,
)


def hline(h, w, y, x0=100, x1=None):
    """그 높이에 두께 3의 가로선이 참인 bool 그림."""
    img = np.zeros((h, w), bool)
    img[y - 1:y + 2, x0:(w - 100 if x1 is None else x1)] = True
    return img


def test_number_tokens():
    assert number_tokens("Ø25 R3 100 ±0.05 SYN-ADA-00000 PART NAME (2X) 1:1.") == Counter(
        {"Ø25": 1, "R3": 1, "100": 1, "±0.05": 1, "SYN-ADA-00000": 1, "2X": 1, "1:1": 1})


def test_number_tokens_normalise():
    assert number_tokens("φ25 ⌀30 r3 １００\n100") == Counter({"Ø25": 1, "Ø30": 1, "R3": 1, "100": 2})


def test_number_tokens_empty():
    assert number_tokens("PART NAME") == Counter() and number_tokens("") == Counter()


def test_recall_and_invented_count_multiplicity():
    assert token_recall(Counter({"100": 2}), Counter({"100": 1})) == 0.5
    assert invented_ratio(Counter({"100": 1}), Counter({"100": 1, "26": 1})) == 0.5
    assert token_recall(Counter(), Counter({"1": 1})) is None and invented_ratio(Counter({"1": 1}), Counter()) is None


def test_token_diff():
    assert token_diff(Counter({"Ø25": 1, "R3": 1}), Counter({"Ø26": 1, "R3": 1})) == {"only_a": {"Ø25": 1}, "only_b": {"Ø26": 1}}


def test_line_tol_scales():
    assert (line_tol(2048, 2048), line_tol(1024, 700), line_tol(4096, 2896), line_tol(100, 100)) == (3, 2, 6, 1)


def test_binarize():
    g = np.full((100, 100), 240, np.uint8); g[50] = 20
    assert binarize(g).sum() == 100 and binarize(np.full((100, 100), 240, np.uint8)).sum() == 0


def test_line_overlap_identical_and_small_shift():
    a = hline(2048, 2048, 1000)
    assert line_overlap(a, a) == (1.0, 1.0) and line_overlap(a, hline(2048, 2048, 1002)) == (1.0, 1.0)


def test_line_overlap_far_shift_is_low():
    r, p = line_overlap(hline(2048, 2048, 1000), hline(2048, 2048, 1020))
    assert r < 0.2 and p < 0.2


def test_line_overlap_extra_and_missing():
    a = hline(2048, 2048, 1000); both = a | hline(2048, 2048, 1500)
    assert line_overlap(a, both)[0] == 1.0 and line_overlap(a, both)[1] < 0.6      # 없던 선: 정밀도가 떨어진다
    assert line_overlap(both, a)[0] < 0.6 and line_overlap(both, a)[1] == 1.0      # 빠진 선: 재현율이 떨어진다


def test_line_overlap_blank():
    blank = np.zeros((100, 100), bool)
    assert line_overlap(blank, blank) == (None, None)


def test_diff_image_colours():
    a = hline(200, 200, 50, 20, 180); b = hline(200, 200, 150, 20, 180); d = diff_image(a, b)
    assert d.shape == (200, 200, 3) and tuple(d[50, 100]) == (255, 0, 0) and tuple(d[150, 100]) == (0, 0, 255) and tuple(d[10, 10]) == (255, 255, 255)


def test_svg_texts():
    svg = '<svg xmlns="http://www.w3.org/2000/svg"><text>Ø25</text><g><text><tspan>R</tspan><tspan>3</tspan></text></g><path d="M0 0"/></svg>'
    assert svg_texts(svg) == ["Ø25", "R3"] and svg_texts('<svg xmlns="http://www.w3.org/2000/svg"/>') == []
