"""합성 도면 한 장에 대한 공통 단언. test_synth_generate(shaft)와 test_synth_families(13종)가 함께 쓴다."""

import math
import sys
from pathlib import Path

import ezdxf
import numpy as np
from PIL import Image

from cadset.synth.sheet import LAYER_DIM, LAYER_PART, LAYER_SHEET, Box, drawing_area, to_coco_bbox

REPO = Path(__file__).resolve().parents[3]


def dark(s):
    return np.asarray(Image.open(s.png_path).convert("L")) < 128


def pixel_rect(box, s):
    """Box → 픽셀 (x0, y0, x1, y1), 바깥으로 반올림."""
    x, y, w, h = to_coco_bbox(box, s.sheet, *s.image_size)
    return math.floor(x), math.floor(y), math.ceil(x + w), math.ceil(y + h)


def inside(a: Box, b: Box) -> bool:
    return b.x0 <= a.x0 < a.x1 <= b.x1 and b.y0 <= a.y0 < a.y1 <= b.y1


def overlaps(a: Box, b: Box) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1


def assert_regions_valid(s):
    """DXF가 읽히고, 영역 종류·개수가 맞고, 영역·라벨 없는 상자가 시트 안에서 서로 겹치지 않는다.
    기본 표본(extra 없음)은 뷰가 drawing_area 안에 있다. 배치 표본의 뷰 영역은 프리셋이 정한다."""
    assert ezdxf.readfile(s.dxf_path)
    assert Image.open(s.png_path).size == s.image_size
    names = [n for n, _ in s.regions]
    assert names.count("title_block") == 1 and names.count("dimension_area") >= 1
    assert names.count("parts_table") in (0, 1)
    sheet = s.sheet
    boxes = [b for _, b in s.regions] + list(s.unlabeled)
    for i, b in enumerate(boxes):
        assert 0 <= b.x0 < b.x1 <= sheet.width and 0 <= b.y0 < b.y1 <= sheet.height
        assert not any(overlaps(b, c) for c in boxes[i + 1 :])
    if not s.extra:
        area = drawing_area(sheet, "parts_table" in names)
        assert all(inside(b, area) for n, b in s.regions if n == "dimension_area")


def assert_regions_contain_ink(s):
    d = dark(s)
    for name, b in s.regions:
        x0, y0, x1, y1 = pixel_rect(b, s)
        assert d[y0:y1, x0:x1].any(), name


def assert_margin_blank(s):
    W, H = s.image_size
    d = dark(s)
    bx, by = math.floor(8 / s.sheet.width * W), math.floor(8 / s.sheet.height * H)
    assert not d[:by].any() and not d[H - by :].any()
    assert not d[:, :bx].any() and not d[:, W - bx :].any()


def assert_no_ink_outside_regions(s):
    """테두리 안쪽(2 mm 들인 곳)의 검은 픽셀은 모두 어떤 영역 상자나 라벨 없는 상자(3 px 키운 것) 안에 있다."""
    d = dark(s)
    allowed = np.zeros_like(d)
    for b in [b for _, b in s.regions] + list(s.unlabeled):
        x0, y0, x1, y1 = pixel_rect(b, s)
        allowed[max(y0 - 3, 0) : y1 + 3, max(x0 - 3, 0) : x1 + 3] = True
    m = s.sheet.margin + 2
    fx0, fy0, fx1, fy1 = pixel_rect(Box(m, m, s.sheet.width - m, s.sheet.height - m), s)
    stray = d & ~allowed
    ys, xs = np.nonzero(stray[fy0:fy1, fx0:fx1])
    assert len(xs) == 0, f"{s.sample_id}: {len(xs)} stray dark px, e.g. {list(zip(xs + fx0, ys + fy0))[:5]}"


def assert_region_boxes_tight(s):
    """영역 상자마다 그 안 검은 픽셀의 외접 사각형이 네 변 모두 3 mm 안에 닿는다."""
    W, H = s.image_size
    tol_x, tol_y = 3 / s.sheet.width * W, 3 / s.sheet.height * H
    d = dark(s)
    for name, b in s.regions:
        x0, y0, x1, y1 = pixel_rect(b, s)
        ys, xs = np.nonzero(d[y0:y1, x0:x1])
        gaps = (xs.min(), ys.min(), (x1 - x0) - 1 - xs.max(), (y1 - y0) - 1 - ys.max())
        assert gaps[0] <= tol_x and gaps[2] <= tol_x and gaps[1] <= tol_y and gaps[3] <= tol_y, (
            f"{s.sample_id} {name}: gaps px (left, top, right, bottom) = {gaps}"
        )


def assert_same_output(a, b):
    """같은 인자로 두 번 만든 표본: 영역과 PNG 픽셀이 똑같다."""
    assert a.regions == b.regions
    assert np.array_equal(np.asarray(Image.open(a.png_path)), np.asarray(Image.open(b.png_path)))


def assert_entities_on_known_layers(s):
    msp = ezdxf.readfile(s.dxf_path).modelspace()
    assert {e.dxf.layer for e in msp} <= {LAYER_SHEET, LAYER_PART, LAYER_DIM}
    part_types = {e.dxftype() for e in msp if e.dxf.layer == LAYER_PART}
    assert part_types & {"LINE", "CIRCLE", "ARC", "LWPOLYLINE"}


def assert_graph_nonempty(s):
    app = str(REPO / "01_CAD" / "app")
    if app not in sys.path:
        sys.path.insert(0, app)
    from core.gnn import DXFGraphBuilder

    assert DXFGraphBuilder().build_graph(str(s.dxf_path)).x.shape[0] > 0
