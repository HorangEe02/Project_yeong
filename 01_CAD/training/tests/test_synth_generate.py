import hashlib
import json
import random
from pathlib import Path

import ezdxf
import pytest
from PIL import Image

from cadset.synth.generate import REGION_CLASSES, generate_one, new_document, write_coco
from cadset.synth.parts import _FAMILIES, draw_part, draw_views, place_views
from cadset.taxonomy import SYNTH_FAMILIES
from cadset.synth.sheet import LAYER_PART, Sheet, drawing_area
from tests.synth_asserts import (
    assert_entities_on_known_layers,
    assert_graph_nonempty,
    assert_margin_blank,
    assert_no_ink_outside_regions,
    assert_region_boxes_tight,
    assert_regions_contain_ink,
    assert_regions_valid,
    assert_same_output,
    dark,
    inside,
)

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


def test_generate_shaft_writes_dxf_png_and_regions(root):
    s = generate_one("shaft_00000", "shaft", seed=0, root=root)
    assert s.dxf_path == root / "dxf" / "synth" / "shaft" / "shaft_00000.dxf"
    assert s.png_path == root / "images" / "synth" / "shaft" / "shaft_00000.png"
    assert max(s.image_size) == 2000
    assert_regions_valid(s)


def test_same_seed_same_regions(root):
    a = generate_one("shaft_00000", "shaft", seed=3, root=root / "a")
    b = generate_one("shaft_00000", "shaft", seed=3, root=root / "b")
    assert_same_output(a, b)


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
    assert_regions_contain_ink(generate_one("shaft_00000", "shaft", seed=0, root=root))


def test_margin_outside_frame_is_blank(root):
    assert_margin_blank(generate_one("shaft_00000", "shaft", seed=0, root=root))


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
    assert_graph_nonempty(generate_one("shaft_00000", "shaft", seed=0, root=root))


def test_entities_on_known_layers(root):
    assert_entities_on_known_layers(generate_one("shaft_00000", "shaft", seed=0, root=root))


def test_unknown_family_raises():
    with pytest.raises(ValueError):
        draw_part(new_document().modelspace(), "bolt", random.Random(0), drawing_area(Sheet(), False))


def test_no_ink_outside_regions(pixel_samples):
    for s in pixel_samples:
        assert_no_ink_outside_regions(s)


def test_region_boxes_are_tight(pixel_samples):
    for s in pixel_samples:
        assert_region_boxes_tight(s)


PLACEMENT_SEEDS = range(100)


@pytest.mark.parametrize("family", sorted(_FAMILIES))
def test_views_fit_drawing_area_for_many_seeds(family):
    # 부품표 있는 영역은 없는 영역의 부분집합이라 "들어가는가"의 가장 좁은 경우다; 겹침은 영역과 무관
    area = drawing_area(Sheet(), True)
    msp = new_document().modelspace()
    for seed in PLACEMENT_SEEDS:
        for b in draw_part(msp, family, random.Random(seed), area):
            assert inside(b, area), (family, seed, b, area)


def test_seed_30_regression(root):
    # 중심선 3 mm 돌출이 배치 여유에 빠져 seed 30에서 도면 영역을 넘던 버그
    s = generate_one("shaft_00030", "shaft", 30, root)
    area = drawing_area(Sheet(), any(n == "parts_table" for n, _ in s.regions))
    assert all(inside(b, area) for n, b in s.regions if n == "dimension_area")


def test_main_removes_old_coco_before_generating(root, monkeypatch):
    from cadset.synth import generate

    coco = root / generate.COCO_REL
    coco.parent.mkdir(parents=True)
    coco.write_text('{"images": [{"file_name": "images/synth/shaft/old.png"}]}', encoding="utf-8")

    def interrupted(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(generate, "generate_one", interrupted)
    with pytest.raises(KeyboardInterrupt):
        generate.main(["--root", str(root), "--per-family", "1"])
    assert not coco.exists()


def test_synth_coco_bytes_unchanged(root):
    # 배치 생성기를 더하기 전(2d3eebd)에 같은 입력으로 쓴 파일의 sha256
    samples = [generate_one("a", SYNTH_FAMILIES[0], 1, root, 600), generate_one("b", SYNTH_FAMILIES[1], 2, root, 600)]
    out = root / "labels" / "synth_regions.coco.json"
    write_coco(samples, out, root)
    assert hashlib.sha256(out.read_bytes()).hexdigest() == "2c5ef069d9a0fe9ab0832d7581330af4c97bc2065c2983f7f5e537d1005a1b7e"


@pytest.mark.parametrize("family", sorted(_FAMILIES))
def test_draw_views_matches_draw_part(family):
    area = drawing_area(Sheet(), True)
    a = draw_part(new_document().modelspace(), family, random.Random(7), area)
    rng = random.Random(7)
    b = place_views(draw_views(new_document().modelspace(), family, rng), rng, area)
    assert a == b


def test_render_size_check_raises_not_asserts(root, monkeypatch):
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    monkeypatch.setattr(FigureCanvasAgg, "get_width_height", lambda self, **k: (1, 1))
    with pytest.raises(RuntimeError, match="canvas"):
        generate_one("shaft_00000", "shaft", seed=0, root=root)
