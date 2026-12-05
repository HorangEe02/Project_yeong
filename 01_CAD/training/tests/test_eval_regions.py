import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from cadset.synth.generate import COCO_REL
from evalkit.regions import MASK_CLASSES, RegionIndex, load_eval_image, mask_regions
from tests.eval_fixtures import assert_box_whitened, make_index, make_synth_index, write_region_file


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
    idx = make_synth_index(tmp_path, [("shaft_assembly", "train")])  # 조립 유형은 늘 부품표가 있다
    row = idx.rows[0]
    regions = RegionIndex.load(idx.root)
    out = load_eval_image(row, idx.root, regions)
    assert out.mode == "RGB"
    boxes = regions.boxes(row.path, MASK_CLASSES)
    assert sorted(n for n, _ in boxes) == ["parts_table", "title_block"]
    with Image.open(idx.abspath(row)) as orig:
        for _, box in boxes:
            assert_box_whitened(orig, out, box)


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


def test_mask_classes_are_pinned():
    assert MASK_CLASSES == ("title_block", "parts_table")


def test_regions_import_does_not_load_drawing_stack():
    code = "import sys, evalkit.regions; print(sorted(m for m in ('matplotlib', 'ezdxf') if m in sys.modules))"
    out = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1],
                         capture_output=True, text=True, check=True).stdout
    assert out.strip() == "[]"


A, B = "images/synth/a.png", "images/synth_layout/br_grid/b.png"


def test_region_index_merges_source_files(tmp_path):
    write_region_file(tmp_path, "synth", {A: (100, 50)}, {A: [("title_block", (1, 2, 3, 4))]})
    write_region_file(tmp_path, "synth_layout", {B: (200, 80)}, {B: [("parts_table", (5, 6, 7, 8))]})
    regions = RegionIndex.load(tmp_path)
    assert A in regions and B in regions
    assert (regions.size(A), regions.size(B)) == ((100, 50), (200, 80))
    assert regions.boxes(A) == [("title_block", (1, 2, 3, 4))]
    assert regions.boxes(B) == [("parts_table", (5, 6, 7, 8))]


def test_region_index_loads_when_only_layout_file_exists(tmp_path):
    write_region_file(tmp_path, "synth_layout", {B: (200, 80)}, {B: []})
    regions = RegionIndex.load(tmp_path)
    assert B in regions and A not in regions


def test_region_index_no_files_is_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        RegionIndex.load(tmp_path)


def test_region_index_category_mismatch_is_error(tmp_path):
    write_region_file(tmp_path, "synth", {A: (10, 10)}, {A: []})
    path = write_region_file(tmp_path, "synth_layout", {B: (10, 10)}, {B: []})
    coco = json.loads(path.read_text(encoding="utf-8"))
    coco["categories"][0]["name"] = "other"
    path.write_text(json.dumps(coco), encoding="utf-8")
    with pytest.raises(ValueError, match="categories"):
        RegionIndex.load(tmp_path)


def test_region_index_duplicate_image_is_error(tmp_path):
    write_region_file(tmp_path, "synth", {A: (10, 10)}, {A: []})
    write_region_file(tmp_path, "synth_layout", {A: (10, 10)}, {A: []})
    with pytest.raises(ValueError, match="images/synth/a.png"):
        RegionIndex.load(tmp_path)
