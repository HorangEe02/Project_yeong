import json
import math
import random
import sys
import time
from pathlib import Path

import ezdxf
import numpy as np
import pytest
from PIL import Image

from cadset.synth.generate import REGION_CLASSES, generate_one, new_document, write_coco
from cadset.synth.parts import _FAMILIES, draw_part
from cadset.synth.sheet import (
    LAYER_DIM,
    LAYER_PART,
    LAYER_SHEET,
    Box,
    Sheet,
    drawing_area,
    to_coco_bbox,
)

REPO = Path(__file__).resolve().parents[3]
PIXEL_SEEDS = range(6)


@pytest.fixture
def root(tmp_path):
    return tmp_path / "with space"


@pytest.fixture(scope="module")
def pixel_samples(tmp_path_factory):
    r = tmp_path_factory.mktemp("pixel") / "with space"
    samples = [generate_one(f"shaft_{i:05d}", "shaft", seed=i, root=r) for i in PIXEL_SEEDS]
    has_table = {any(n == "parts_table" for n, _ in s.regions) for s in samples}
    assert has_table == {True, False}, "pixel seeds must cover sheets with and without a parts table"
    return samples


def dark(s):
    return np.asarray(Image.open(s.png_path).convert("L")) < 128


def pixel_rect(box, s):
    """Box → 픽셀 (x0, y0, x1, y1), 바깥으로 반올림."""
    x, y, w, h = to_coco_bbox(box, Sheet(), *s.image_size)
    return math.floor(x), math.floor(y), math.ceil(x + w), math.ceil(y + h)


def inside(a: Box, b: Box) -> bool:
    return b.x0 <= a.x0 < a.x1 <= b.x1 and b.y0 <= a.y0 < a.y1 <= b.y1


def overlaps(a: Box, b: Box) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1


def test_generate_shaft_writes_dxf_png_and_regions(root):
    s = generate_one("shaft_00000", "shaft", seed=0, root=root)
    assert s.dxf_path == root / "dxf" / "synth" / "shaft" / "shaft_00000.dxf"
    assert s.png_path == root / "images" / "synth" / "shaft" / "shaft_00000.png"
    assert ezdxf.readfile(s.dxf_path)
    assert max(s.image_size) == 2000 and Image.open(s.png_path).size == s.image_size
    names = [n for n, _ in s.regions]
    assert names.count("title_block") == 1 and names.count("dimension_area") >= 1
    assert names.count("parts_table") in (0, 1)
    sheet = Sheet()
    for _, b in s.regions:
        assert 0 <= b.x0 < b.x1 <= sheet.width and 0 <= b.y0 < b.y1 <= sheet.height
    area = drawing_area(sheet, "parts_table" in names)
    views = [b for n, b in s.regions if n == "dimension_area"]
    for i, v in enumerate(views):
        assert inside(v, area)
        assert not any(overlaps(v, w) for w in views[i + 1 :])


def test_same_seed_same_regions(root):
    a = generate_one("shaft_00000", "shaft", seed=3, root=root / "a")
    b = generate_one("shaft_00000", "shaft", seed=3, root=root / "b")
    assert a.regions == b.regions
    assert np.array_equal(np.asarray(Image.open(a.png_path)), np.asarray(Image.open(b.png_path)))


def part_geometry(s):
    msp = ezdxf.readfile(s.dxf_path).modelspace()
    return sorted(str(e.dxf.all_existing_dxf_attribs()) for e in msp if e.dxf.layer == LAYER_PART)


def test_different_seed_changes_geometry(root):
    a = generate_one("shaft_00000", "shaft", seed=0, root=root / "a")
    b = generate_one("shaft_00000", "shaft", seed=1, root=root / "b")
    assert part_geometry(a) != part_geometry(b)
    assert [r for r in a.regions if r[0] == "dimension_area"] != [r for r in b.regions if r[0] == "dimension_area"]


def test_frame_lands_where_mapping_says(root):
    s = generate_one("shaft_00000", "shaft", seed=0, root=root)
    W, H = s.image_size
    d = dark(s)
    top, bottom = round(H - 287 / 297 * H), round(H - 10 / 297 * H)
    left, right = round(10 / 420 * W), round(410 / 420 * W)
    assert d[top:bottom, left - 2 : left + 3].any(axis=1).all()
    assert d[bottom - 2 : bottom + 3, left:right].any(axis=0).all()


def test_regions_contain_ink(root):
    s = generate_one("shaft_00000", "shaft", seed=0, root=root)
    d = dark(s)
    for name, b in s.regions:
        x0, y0, x1, y1 = pixel_rect(b, s)
        assert d[y0:y1, x0:x1].any(), name


def test_margin_outside_frame_is_blank(root):
    s = generate_one("shaft_00000", "shaft", seed=0, root=root)
    W, H = s.image_size
    d = dark(s)
    bx, by = math.floor(8 / 420 * W), math.floor(8 / 297 * H)
    assert not d[:by].any() and not d[H - by :].any()
    assert not d[:, :bx].any() and not d[:, W - bx :].any()


def test_long_side_parameter(root):
    s = generate_one("shaft_00000", "shaft", seed=0, root=root, px_long_side=1000)
    assert max(s.image_size) == 1000 and Image.open(s.png_path).size == s.image_size


def test_coco_has_three_categories_in_order(root):
    samples = [generate_one(f"shaft_{i:05d}", "shaft", seed=i, root=root) for i in (1, 0)]
    out = root / "labels" / "synth_regions.coco.json"
    write_coco(samples, out, root)
    coco = json.loads(out.read_text(encoding="utf-8"))
    assert [c["name"] for c in coco["categories"]] == list(REGION_CLASSES)
    assert [c["id"] for c in coco["categories"]] == [1, 2, 3]
    names = [im["file_name"] for im in coco["images"]]
    assert names == ["images/synth/shaft/shaft_00000.png", "images/synth/shaft/shaft_00001.png"]
    assert [im["id"] for im in coco["images"]] == [1, 2]
    assert len(coco["annotations"]) == sum(len(s.regions) for s in samples)
    assert [a["id"] for a in coco["annotations"]] == list(range(1, len(coco["annotations"]) + 1))
    size = {im["id"]: (im["width"], im["height"]) for im in coco["images"]}
    for a in coco["annotations"]:
        x, y, w, h = a["bbox"]
        W, H = size[a["image_id"]]
        assert 0 <= x and 0 <= y and w > 0 and h > 0 and x + w <= W and y + h <= H
        assert a["area"] == pytest.approx(w * h) and a["iscrowd"] == 0


def test_dxf_builds_nonempty_graph(root):
    pytest.importorskip("torch_geometric")
    sys.path.insert(0, str(REPO / "01_CAD" / "app"))
    from core.gnn import DXFGraphBuilder

    s = generate_one("shaft_00000", "shaft", seed=0, root=root)
    assert DXFGraphBuilder().build_graph(str(s.dxf_path)).x.shape[0] > 0


def test_entities_on_known_layers(root):
    s = generate_one("shaft_00000", "shaft", seed=0, root=root)
    msp = ezdxf.readfile(s.dxf_path).modelspace()
    assert {e.dxf.layer for e in msp} <= {LAYER_SHEET, LAYER_PART, LAYER_DIM}
    part_types = {e.dxftype() for e in msp if e.dxf.layer == LAYER_PART}
    assert part_types & {"LINE", "CIRCLE", "ARC", "LWPOLYLINE"}


def test_unknown_family_raises():
    with pytest.raises(ValueError):
        draw_part(new_document().modelspace(), "bolt", random.Random(0), drawing_area(Sheet(), False))


def test_no_ink_outside_regions(pixel_samples):
    for s in pixel_samples:
        d = dark(s)
        allowed = np.zeros_like(d)
        for _, b in s.regions:
            x0, y0, x1, y1 = pixel_rect(b, s)
            allowed[max(y0 - 3, 0) : y1 + 3, max(x0 - 3, 0) : x1 + 3] = True
        fx0, fy0, fx1, fy1 = pixel_rect(Box(12, 12, 408, 285), s)
        stray = d & ~allowed
        stray_in_frame = stray[fy0:fy1, fx0:fx1]
        ys, xs = np.nonzero(stray_in_frame)
        assert len(xs) == 0, f"{s.sample_id}: {len(xs)} stray dark px, e.g. {list(zip(xs + fx0, ys + fy0))[:5]}"


def test_region_boxes_are_tight(pixel_samples):
    for s in pixel_samples:
        W, H = s.image_size
        tol_x, tol_y = 3 / 420 * W, 3 / 297 * H
        d = dark(s)
        for name, b in s.regions:
            x0, y0, x1, y1 = pixel_rect(b, s)
            ys, xs = np.nonzero(d[y0:y1, x0:x1])
            gaps = (xs.min(), ys.min(), (x1 - x0) - 1 - xs.max(), (y1 - y0) - 1 - ys.max())
            assert gaps[0] <= tol_x and gaps[2] <= tol_x and gaps[1] <= tol_y and gaps[3] <= tol_y, (
                f"{s.sample_id} {name}: gaps px (left, top, right, bottom) = {gaps}"
            )


PLACEMENT_SEEDS = range(300)


@pytest.mark.parametrize("family", sorted(_FAMILIES))
@pytest.mark.parametrize("has_table", [False, True])
def test_views_fit_drawing_area_for_many_seeds(family, has_table):
    # 렌더링 없이 draw_part만: main이 쓰는 seed 범위의 배치 오류를 빠르게 잡는다
    area = drawing_area(Sheet(), has_table)
    msp = new_document().modelspace()
    start = time.perf_counter()
    for seed in PLACEMENT_SEEDS:
        for b in draw_part(msp, family, random.Random(seed), area):
            assert inside(b, area), (family, seed, b, area)
    print(f"{family} has_table={has_table}: {time.perf_counter() - start:.2f}s")


def test_seed_30_regression(root):
    # 중심선 3 mm 돌출이 배치 여유에 빠져 seed 30에서 도면 영역을 넘던 버그
    s = generate_one("shaft_00030", "shaft", 30, root)
    area = drawing_area(Sheet(), any(n == "parts_table" for n, _ in s.regions))
    assert all(inside(b, area) for n, b in s.regions if n == "dimension_area")
