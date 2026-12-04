import json

import pytest
from PIL import Image

from cadset.synth.generate import COCO_REL
from evalkit.regions import RegionIndex, load_eval_image, mask_regions
from tests.eval_fixtures import make_index, make_synth_index


def test_mask_whitens_box_and_leaves_rest():
    img = Image.new("RGB", (100, 100), (0, 0, 0))
    out = mask_regions(img, [(10, 20, 30, 40)])
    assert out.size == (100, 100)
    assert all(out.getpixel((x, y)) == (255, 255, 255) for x in range(10, 40) for y in range(20, 60))
    assert out.getpixel((60, 80)) == (0, 0, 0)
    assert set(img.getdata()) == {(0, 0, 0)}


def test_mask_pad_and_clipping():
    img = Image.new("RGB", (100, 100), (0, 0, 0))
    assert mask_regions(img, [(10, 20, 30, 40)]).getpixel((8, 18)) == (255, 255, 255)
    assert mask_regions(img, [(10, 20, 30, 40)], pad=0).getpixel((8, 18)) == (0, 0, 0)
    out = mask_regions(img, [(0, 0, 100, 100), (95, 95, 30, 30), (-5, -5, 10, 10)])
    assert out.getpixel((99, 99)) == (255, 255, 255)


def test_region_index_reads_real_generator_output(tmp_path):
    idx = make_synth_index(tmp_path, [("shaft", "train")])
    regions = RegionIndex.load(idx.root)
    path = idx.rows[0].path
    assert path in regions
    assert "images/synth/nope.png" not in regions
    boxes = regions.boxes(path)
    assert [n for n, _ in boxes].count("title_block") == 1
    assert {n for n, _ in boxes} <= set(regions.class_names())
    assert regions.class_names() == ("title_block", "dimension_area", "parts_table")
    assert [n for n, _ in regions.boxes(path, ("title_block",))] == ["title_block"]
    with Image.open(idx.abspath(idx.rows[0])) as im:
        assert regions.size(path) == im.size


def test_load_eval_image_masks_synth(tmp_path):
    idx = make_synth_index(tmp_path, [("shaft", "train")])
    row = idx.rows[0]
    regions = RegionIndex.load(idx.root)
    out = load_eval_image(row, idx.root, regions)
    assert out.mode == "RGB"
    (_, (x, y, w, h)), = regions.boxes(row.path, ("title_block",))
    assert out.getpixel((int(x + w / 2), int(y + h / 2))) == (255, 255, 255)
    for name, (bx, by, bw, bh) in regions.boxes(row.path, ("parts_table",)):
        assert out.getpixel((int(bx + bw / 2), int(by + bh / 2))) == (255, 255, 255)


def test_load_eval_image_keeps_other_sources(tmp_path):
    idx = make_index(tmp_path, [("uspto", "F16B", "train")])
    row = idx.rows[0]
    out = load_eval_image(row, idx.root, None)
    with Image.open(idx.abspath(row)) as orig:
        assert out.mode == "RGB"
        assert list(out.getdata()) == list(orig.convert("RGB").getdata())


def test_synth_without_regions_is_error(tmp_path):
    idx = make_synth_index(tmp_path, [("shaft", "train")])
    with pytest.raises(ValueError):
        load_eval_image(idx.rows[0], idx.root, None)


def test_synth_missing_from_regions_is_error(tmp_path):
    idx = make_synth_index(tmp_path / "real", [("shaft", "train")])
    other = make_index(tmp_path / "plain", [("synth", "shaft", "train")])
    with pytest.raises(ValueError):
        load_eval_image(other.rows[0], other.root, RegionIndex.load(idx.root))


def test_size_mismatch_is_error(tmp_path):
    idx = make_synth_index(tmp_path, [("shaft", "train")])
    row = idx.rows[0]
    p = idx.abspath(row)
    with Image.open(p) as im:
        im.resize((im.width // 2, im.height // 2)).save(p)
    with pytest.raises(ValueError):
        load_eval_image(row, idx.root, RegionIndex.load(idx.root))


def test_original_file_untouched(tmp_path):
    idx = make_synth_index(tmp_path, [("shaft", "train")])
    row = idx.rows[0]
    before = idx.abspath(row).read_bytes()
    load_eval_image(row, idx.root, RegionIndex.load(idx.root))
    assert idx.abspath(row).read_bytes() == before


def test_synth_without_title_block_is_error(tmp_path):
    idx = make_synth_index(tmp_path, [("shaft", "train")])
    coco_path = idx.root / COCO_REL
    coco = json.loads(coco_path.read_text(encoding="utf-8"))
    title_id = next(c["id"] for c in coco["categories"] if c["name"] == "title_block")
    coco["annotations"] = [a for a in coco["annotations"] if a["category_id"] != title_id]
    coco_path.write_text(json.dumps(coco), encoding="utf-8")
    regions = RegionIndex.load(idx.root)
    assert idx.rows[0].path in regions
    with pytest.raises(ValueError, match="title_block"):
        load_eval_image(idx.rows[0], idx.root, regions)
