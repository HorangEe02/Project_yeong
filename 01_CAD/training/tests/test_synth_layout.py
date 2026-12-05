import functools
import json
import random

import ezdxf
import pytest
from ezdxf import bbox
from PIL import Image, ImageDraw

from cadset.paths import COCO_REL, regions_rel
from cadset.synth import generate_layout
from cadset.synth.generate import new_document, write_coco
from cadset.synth.generate_layout import degrade_image, generate_layout_one
from cadset.synth.layout import LAYOUTS, place
from cadset.synth.parts import draw_views
from cadset.synth.sheet import LAYER_DIM, LAYER_PART, Box, to_coco_bbox
from cadset.taxonomy import LAYOUT_OOD_PRESETS, LAYOUT_PRESETS, SYNTH_FAMILIES
from evalkit.regions import RegionIndex
from tests.eval_fixtures import make_layout_index
from tests.synth_asserts import (
    assert_margin_blank,
    assert_no_ink_outside_regions,
    assert_region_boxes_tight,
    assert_regions_contain_ink,
    assert_regions_valid,
    assert_same_output,
    inside,
    overlaps,
)

PRESETS = LAYOUT_PRESETS + LAYOUT_OOD_PRESETS
SOURCE = {**dict.fromkeys(LAYOUT_PRESETS, "synth_layout"), **dict.fromkeys(LAYOUT_OOD_PRESETS, "synth_layout_ood")}
PLACE_SEEDS = range(50)


def frame(layout) -> Box:
    s = layout.sheet
    return Box(s.margin, s.margin, s.width - s.margin, s.height - s.margin)


def make(preset: str, seed: int, root, family: str = "shaft", **kw):
    return generate_layout_one(f"{preset}_{seed:05d}", SOURCE[preset], preset, family, seed, root, **kw)


@pytest.fixture(scope="module")
def pixel_samples(tmp_path_factory):
    r = tmp_path_factory.mktemp("layout") / "with space"
    samples = [make(p, seed, r, SYNTH_FAMILIES[seed % 13], degrade=False) for p in PRESETS for seed in range(3)]
    assert {s.extra["plain_view"] for s in samples} == {True, False}, "seeds must cover a view without dimensions"
    assert {s.extra["n_rows"] > 0 for s in samples} == {True, False}, "seeds must cover sheets with and without parts"
    assert any(len(s.unlabeled) > s.extra["plain_view"] for s in samples), "seeds must cover a notes paragraph"
    return samples


def test_layouts_cover_taxonomy_presets():
    assert set(LAYOUTS) == set(LAYOUT_PRESETS) | set(LAYOUT_OOD_PRESETS)
    assert all(v.name == k for k, v in LAYOUTS.items())


@pytest.mark.parametrize("preset", PRESETS)
def test_place_boxes_inside_frame_and_disjoint(preset):
    layout = LAYOUTS[preset]
    f = frame(layout)
    notes = 0
    for seed in PLACE_SEEDS:
        for n_rows in (0, layout.parts_max_rows):
            p = place(layout, random.Random(seed), n_rows=n_rows, has_notes=True)
            assert (p.parts is None) == (n_rows == 0)
            boxes = [b for b in (p.title, p.parts, p.notes, p.area) if b is not None]
            for i, b in enumerate(boxes):
                assert inside(b, f), (preset, seed, b)
                assert not any(overlaps(b, c) for c in boxes[i + 1 :]), (preset, seed, boxes)
            assert p.area.x1 - p.area.x0 >= 390 and p.area.y1 - p.area.y0 >= 185, (preset, seed, p.area)
            notes += p.notes is not None
    assert notes > 0, "notes never found room"


EDGES = {"br": {"x1", "y0"}, "bl": {"x0", "y0"}, "tr": {"x1", "y1"}, "tl": {"x0", "y1"}, "bc": {"y0"}, "bottom": {"x0", "x1", "y0"}}


@pytest.mark.parametrize("preset", PRESETS)
def test_place_title_touches_its_anchor_edges(preset):
    layout = LAYOUTS[preset]
    f = frame(layout)
    for seed in PLACE_SEEDS:
        t = place(layout, random.Random(seed), n_rows=0, has_notes=False).title
        touched = {e for e in ("x0", "y0", "x1", "y1") if getattr(t, e) == getattr(f, e)}
        assert touched == EDGES[layout.title_anchor], (preset, seed, t)


@pytest.mark.parametrize("preset", PRESETS)
def test_place_respects_ranges(preset):
    layout = LAYOUTS[preset]
    f = frame(layout)
    for seed in PLACE_SEEDS:
        p = place(layout, random.Random(seed), n_rows=layout.parts_max_rows, has_notes=False)
        tw, th, pw = p.title.x1 - p.title.x0, p.title.y1 - p.title.y0, p.parts.x1 - p.parts.x0
        assert tw == (f.x1 - f.x0) if layout.title_w is None else layout.title_w[0] <= tw <= layout.title_w[1]
        assert layout.title_h[0] <= th <= layout.title_h[1]
        assert pw == tw if layout.parts_w is None else layout.parts_w[0] <= pw <= layout.parts_w[1]
        assert layout.row_h[0] <= p.row_h <= layout.row_h[1]
        assert p.parts.y1 - p.parts.y0 == pytest.approx((layout.parts_max_rows + 1) * p.row_h)


def iou(a: Box, b: Box) -> float:
    w, h = min(a.x1, b.x1) - max(a.x0, b.x0), min(a.y1, b.y1) - max(a.y0, b.y0)
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / ((a.x1 - a.x0) * (a.y1 - a.y0) + (b.x1 - b.x0) * (b.y1 - b.y0) - inter)


def normalized_titles(preset: str) -> list[Box]:
    layout = LAYOUTS[preset]
    s = layout.sheet
    out = []
    for seed in PLACE_SEEDS:
        t = place(layout, random.Random(seed), n_rows=0, has_notes=False).title
        out.append(Box(t.x0 / s.width, t.y0 / s.height, t.x1 / s.width, t.y1 / s.height))
    return out


def test_ood_title_positions_never_seen_in_training():
    seen = [b for p in LAYOUT_PRESETS for b in normalized_titles(p)]
    for preset in LAYOUT_OOD_PRESETS:
        worst = max(iou(a, b) for a in normalized_titles(preset) for b in seen)
        assert worst < 0.5, (preset, worst)


def test_regions_valid_and_contain_ink(pixel_samples):
    for s in pixel_samples:
        assert_regions_valid(s)
        assert_regions_contain_ink(s)


def test_no_ink_outside_known_boxes(pixel_samples):
    for s in pixel_samples:
        assert_no_ink_outside_regions(s)
        assert_margin_blank(s)


def test_label_boxes_are_tight(pixel_samples):
    for s in pixel_samples:
        assert_region_boxes_tight(s)


def test_same_seed_same_sample(tmp_path):
    a = make("bc_compact", 4, tmp_path / "a", "gear", px_long_side=600)
    b = make("bc_compact", 4, tmp_path / "b", "gear", px_long_side=600)
    assert_same_output(a, b)
    assert a.unlabeled == b.unlabeled and a.extra == b.extra


def test_plain_view_is_unlabeled(tmp_path):
    s = next(s for seed in range(30) if (s := make("br_grid", seed, tmp_path, px_long_side=300)).extra["plain_view"])
    n_views = len(draw_views(new_document().modelspace(), "shaft", random.Random(0)))
    assert [n for n, _ in s.regions].count("dimension_area") == n_views - 1
    msp = ezdxf.readfile(s.dxf_path).modelspace()
    boxes = lambda layer: [bbox.extents([e]) for e in msp if e.dxf.layer == layer]
    with_part = [u for u in s.unlabeled if any(inside(Box(b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y), u)
                                               for b in boxes(LAYER_PART))]
    assert len(with_part) == 1, s.unlabeled
    plain = with_part[0]
    assert not any(overlaps(Box(b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y), plain) for b in boxes(LAYER_DIM))


@pytest.mark.parametrize("family", SYNTH_FAMILIES)
def test_every_family_fits(family, tmp_path):
    for preset in PRESETS:
        make(preset, 0, tmp_path, family, px_long_side=300)


def test_portrait_sheet_image_size(tmp_path):
    s = make("a2_portrait_strip", 0, tmp_path, px_long_side=600)
    assert s.image_size[1] == 600 and s.image_size[0] < 600
    assert Image.open(s.png_path).size == s.image_size


def drawing() -> Image.Image:
    img = Image.new("RGB", (120, 80), "white")
    ImageDraw.Draw(img).rectangle((10, 10, 100, 60), outline="black", width=2)
    return img


def test_degrade_keeps_size_and_mode():
    out = degrade_image(drawing().convert("RGBA"), random.Random(0))
    assert out.size == (120, 80) and out.mode == "RGB"


def test_degrade_is_deterministic():
    a = degrade_image(drawing(), random.Random(1)).tobytes()
    assert a == degrade_image(drawing(), random.Random(1)).tobytes()
    assert a != degrade_image(drawing(), random.Random(2)).tobytes()


def test_degraded_sample_keeps_regions(tmp_path):
    a = make("tr_grid", 2, tmp_path / "a", "flange", px_long_side=600, degrade=True)
    b = make("tr_grid", 2, tmp_path / "b", "flange", px_long_side=600, degrade=False)
    assert a.regions == b.regions and a.unlabeled == b.unlabeled
    assert a.extra["degraded"] and not b.extra["degraded"]
    assert Image.open(a.png_path).mode == "RGB"
    assert Image.open(a.png_path).tobytes() != Image.open(b.png_path).convert("RGB").tobytes()


def test_coco_uses_each_samples_sheet(tmp_path):
    samples = [make("br_grid", 0, tmp_path, px_long_side=600), make("a2_portrait_strip", 0, tmp_path, px_long_side=600)]
    out = tmp_path / "labels.json"
    write_coco(samples, out, tmp_path)
    coco = json.loads(out.read_text(encoding="utf-8"))
    ids = {im["file_name"]: im["id"] for im in coco["images"]}
    for s in samples:
        image_id = ids[s.png_path.relative_to(tmp_path).as_posix()]
        title = next(a["bbox"] for a in coco["annotations"] if a["image_id"] == image_id and a["category_id"] == 1)
        box = next(b for n, b in s.regions if n == "title_block")
        assert title == pytest.approx(list(to_coco_bbox(box, s.sheet, *s.image_size)))


def test_coco_carries_extra(tmp_path):
    s = make("bl_grid", 1, tmp_path, px_long_side=300)
    out = tmp_path / "labels.json"
    write_coco([s], out, tmp_path)
    image = json.loads(out.read_text(encoding="utf-8"))["images"][0]
    assert {"preset", "family", "plain_view", "degraded"} <= set(image)
    assert image["preset"] == "bl_grid" and image["family"] == "shaft"


def test_wrong_source_for_preset_is_value_error(tmp_path):
    with pytest.raises(ValueError):
        generate_layout_one("tl_grid_00000", "synth_layout", "tl_grid", "shaft", 0, tmp_path)


@pytest.fixture
def small_main(monkeypatch):
    """main이 쓰는 진짜 생성기를 작은 이미지로 돌린다."""
    monkeypatch.setattr(generate_layout, "generate_layout_one", functools.partial(generate_layout_one, px_long_side=300))
    return lambda root, *extra: generate_layout.main(["--root", str(root), "--per-preset", "1", "--ood-per-preset", "1", *extra])


def test_main_writes_both_label_files(tmp_path, small_main, capsys):
    assert small_main(tmp_path) == 0
    out = capsys.readouterr().out
    assert "synth_layout 6" in out and "synth_layout_ood 4" in out
    for source, n in (("synth_layout", 6), ("synth_layout_ood", 4)):
        assert len(list((tmp_path / "images" / source).rglob("*.png"))) == n
        assert len(list((tmp_path / "dxf" / source).rglob("*.dxf"))) == n
        coco = json.loads((tmp_path / regions_rel(source)).read_text(encoding="utf-8"))
        assert len(coco["images"]) == n


def snapshot(root) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_main_refuses_existing_images_without_overwrite(tmp_path, small_main):
    assert small_main(tmp_path) == 0
    before = snapshot(tmp_path)
    assert small_main(tmp_path) == 1
    assert snapshot(tmp_path) == before


def test_main_overwrite_removes_only_layout_sources(tmp_path, small_main):
    synth_png = tmp_path / "images" / "synth" / "shaft" / "shaft_00000.png"
    synth_png.parent.mkdir(parents=True)
    synth_png.write_bytes(b"png")
    (tmp_path / COCO_REL).parent.mkdir(parents=True)
    (tmp_path / COCO_REL).write_text("{}", encoding="utf-8")
    stale = tmp_path / "images" / "synth_layout" / "br_grid" / "br_grid_00099.png"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"old")
    assert small_main(tmp_path) == 1
    assert small_main(tmp_path, "--overwrite") == 0
    assert not stale.exists()
    assert synth_png.read_bytes() == b"png" and (tmp_path / COCO_REL).read_text(encoding="utf-8") == "{}"
    assert len(list((tmp_path / "images" / "synth_layout").rglob("*.png"))) == 6


def test_make_layout_index_builds_manifest(tmp_path):
    index = make_layout_index(tmp_path, [("synth_layout", "br_grid", "train"), ("synth_layout_ood", "tl_grid", "test")])
    rows = list(index.rows)
    assert [(r.source, r.raw_label, r.split) for r in rows] == [("synth_layout", "br_grid", "train"),
                                                               ("synth_layout_ood", "tl_grid", "test")]
    regions = RegionIndex.load(tmp_path)
    assert all(r.path in regions for r in rows)
