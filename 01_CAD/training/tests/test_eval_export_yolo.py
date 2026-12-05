import json

import pytest
import yaml
from PIL import Image

from evalkit.export_yolo import export_cls, export_det, flat_name, main
from evalkit.regions import MASK_CLASSES, RegionIndex
from tests.eval_fixtures import assert_box_whitened, make_index, make_synth_index, write_region_file

NAMES = ("title_block", "dimension_area", "parts_table")
SPLITS = ("train", "val", "test")


def _cls_index(tmp_path):
    return make_index(tmp_path, [("kaggle_airbag", "a", "train"), ("kaggle_airbag", "b", "train"),
                                 ("kaggle_airbag", "c", "val"), ("kaggle_airbag", "d", "test"),
                                 ("archive_tm", "", "train")])


def _hand_regions(index):
    path = index.select(source="kaggle_airbag")[0].path
    regions = RegionIndex({path: (1000, 500)}, {path: [("title_block", (100, 200, 50, 20))]}, NAMES)
    return path, regions


def test_flat_name_is_unique_and_reversible_via_files_json(tmp_path):
    assert flat_name("images/synth/shaft/shaft_00001.png") == "synth__shaft__shaft_00001.png"
    index = make_synth_index(tmp_path, [("shaft", "train"), ("shaft", "val"), ("flange", "test")], px_long_side=300)
    export_cls(index, RegionIndex.load(index.root), tmp_path / "out")
    files = json.loads((tmp_path / "out" / "files.json").read_text(encoding="utf-8"))
    assert len(files) == 3
    assert sorted(files.values()) == sorted(r.path for r in index.rows)
    assert all((tmp_path / "out" / k).is_file() for k in files)


def test_export_cls_layout_and_counts(tmp_path):
    index = _cls_index(tmp_path / "root")
    out = tmp_path / "out"
    assert export_cls(index, None, out) == {"train": 2, "val": 1, "test": 1}
    for split, n in (("train", 2), ("val", 1), ("test", 1)):
        assert len(list((out / split / "airbag_module").glob("*.png"))) == n
    assert json.loads((out / "class_names.json").read_text(encoding="utf-8")) == ["airbag_module"]


def test_export_cls_masks_synth(tmp_path):
    index = make_synth_index(tmp_path / "root", [("shaft_assembly", "train")], px_long_side=300)
    regions = RegionIndex.load(index.root)
    row = index.rows[0]
    export_cls(index, regions, tmp_path / "out")
    (name,) = [p for p in (tmp_path / "out" / "train").rglob("*.png")]
    boxes = regions.boxes(row.path, MASK_CLASSES)
    assert sorted(n for n, _ in boxes) == ["parts_table", "title_block"]  # 조립 유형은 늘 부품표가 있다
    with Image.open(name) as im, Image.open(index.abspath(row)) as orig:
        assert im.size == orig.size
        for _, box in boxes:
            assert_box_whitened(orig, im, box)


def test_export_cls_synth_without_regions_is_error(tmp_path):
    index = make_synth_index(tmp_path / "root", [("shaft", "train")], px_long_side=300)
    with pytest.raises(ValueError):
        export_cls(index, None, tmp_path / "out")


def test_export_cls_skips_unlabeled(tmp_path):
    index = _cls_index(tmp_path / "root")
    export_cls(index, None, tmp_path / "out")
    files = json.loads((tmp_path / "out" / "files.json").read_text(encoding="utf-8"))
    assert len(files) == 4
    assert not any("archive_tm" in v for v in files.values())


def test_export_det_files_json_maps_back(tmp_path):
    index = make_synth_index(tmp_path / "root", [("shaft", "train"), ("flange", "val"), ("gear", "test")], px_long_side=300)
    out = tmp_path / "out"
    assert export_det(index, RegionIndex.load(index.root), out) == {"train": 1, "val": 1, "test": 1}
    files = json.loads((out / "files.json").read_text(encoding="utf-8"))
    assert sorted(files.values()) == sorted(r.path for r in index.rows)
    assert all((out / k).is_file() and k.startswith("images/") for k in files)


def test_export_det_copies_bytes(tmp_path):
    index = make_synth_index(tmp_path / "root", [("shaft", "train")], px_long_side=300)
    out = tmp_path / "out"
    export_det(index, RegionIndex.load(index.root), out)
    row = index.rows[0]
    assert (out / "images" / "train" / flat_name(row.path)).read_bytes() == index.abspath(row).read_bytes()


def test_export_det_label_values(tmp_path):
    index = _cls_index(tmp_path / "root")
    path, regions = _hand_regions(index)
    out = tmp_path / "out"
    counts = export_det(index, regions, out)
    assert counts == {"train": 1, "val": 0, "test": 0}
    stem = flat_name(path).removesuffix(".png")
    assert (out / "labels" / "train" / f"{stem}.txt").read_text(encoding="utf-8").split("\n") == [
        "0 0.125000 0.420000 0.050000 0.040000", ""]


def test_export_det_yaml_parses_and_points_at_out_dir(tmp_path):
    index = _cls_index(tmp_path / "root")
    _, regions = _hand_regions(index)
    out = tmp_path / "out"
    export_det(index, regions, out)
    cfg = yaml.safe_load((out / "dataset.yaml").read_text(encoding="utf-8"))
    assert cfg["path"] == out.resolve().as_posix()
    assert (cfg["train"], cfg["val"], cfg["test"], cfg["nc"]) == ("images/train", "images/val", "images/test", 3)
    assert cfg["names"] == dict(enumerate(NAMES))


def test_path_with_space_and_korean(tmp_path):
    base = tmp_path / "데이터 루트"
    index = make_synth_index(base / "root", [("shaft", "train"), ("flange", "val")], px_long_side=300)
    regions = RegionIndex.load(index.root)
    export_cls(index, regions, base / "cls")
    export_det(index, regions, base / "det")
    cfg = yaml.safe_load((base / "det" / "dataset.yaml").read_text(encoding="utf-8"))
    assert cfg["path"] == (base / "det").resolve().as_posix()
    assert (base / "cls" / "train" / "shafts").is_dir()


def test_refuses_non_empty_out_dir(tmp_path):
    index = _cls_index(tmp_path / "root")
    _, regions = _hand_regions(index)
    out = tmp_path / "out"
    out.mkdir()
    (out / "x.txt").write_text("x", encoding="utf-8")
    with pytest.raises(FileExistsError):
        export_cls(index, None, out)
    with pytest.raises(FileExistsError):
        export_det(index, regions, out)
    assert [p.name for p in out.iterdir()] == ["x.txt"]
    empty = tmp_path / "empty"
    empty.mkdir()
    assert export_cls(index, None, empty)["train"] == 2


def test_main_prints_counts(tmp_path, monkeypatch, capsys):
    index = make_synth_index(tmp_path / "root", [("shaft", "train"), ("shaft", "val"), ("shaft", "test")], px_long_side=300)
    monkeypatch.setenv("CAD_DATA_ROOT", str(index.root))
    assert main(["--task", "cls", "--out", str(tmp_path / "c")]) == 0
    out = capsys.readouterr().out
    assert "train=1" in out and "val=1" in out and "test=1" in out
    assert main(["--task", "det", "--out", str(tmp_path / "d")]) == 0
    assert "train=1" in capsys.readouterr().out


def _layout_setup(tmp_path):
    index = make_index(tmp_path, [("synth_layout", "br_grid", "train"), ("synth_layout", "br_grid", "val"),
                                  ("synth_layout_ood", "tl_grid", "test")])
    for source in ("synth_layout", "synth_layout_ood"):
        paths = [r.path for r in index.select(source=source)]
        write_region_file(index.root, source, {p: (8, 8) for p in paths}, {p: [("title_block", (1, 1, 4, 4))] for p in paths})
    return index, RegionIndex.load(index.root)


def test_export_det_source_filter(tmp_path):
    index, regions = _layout_setup(tmp_path / "root")
    out = tmp_path / "out"
    assert export_det(index, regions, out, source="synth_layout") == {"train": 1, "val": 1, "test": 0}
    mapped = json.loads((out / "files.json").read_text(encoding="utf-8")).values()
    assert set(mapped) == {r.path for r in index.select(source="synth_layout")}


def test_export_det_default_exports_all(tmp_path):
    index, regions = _layout_setup(tmp_path / "root")
    out = tmp_path / "out"
    assert export_det(index, regions, out) == {"train": 1, "val": 1, "test": 1}
    assert set(json.loads((out / "files.json").read_text(encoding="utf-8")).values()) == {r.path for r in index.rows}


def test_export_det_test_only_source(tmp_path):
    index, regions = _layout_setup(tmp_path / "root")
    out = tmp_path / "out"
    assert export_det(index, regions, out, source="synth_layout_ood") == {"train": 0, "val": 0, "test": 1}
    assert len(list((out / "images" / "test").iterdir())) == 1
    assert not (out / "images" / "train").exists() and not (out / "images" / "val").exists()


def test_main_source_with_cls_is_error(tmp_path):
    with pytest.raises(SystemExit) as e:
        main(["--task", "cls", "--source", "synth", "--out", str(tmp_path / "c")])
    assert e.value.code == 2
