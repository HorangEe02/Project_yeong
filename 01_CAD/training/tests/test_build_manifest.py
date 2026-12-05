import json
import logging
from pathlib import Path

import pytest
from PIL import Image

from cadset.build_manifest import build, main, scan
from cadset.manifest import ManifestError, ManifestIndex, ManifestRow
from cadset.paths import regions_rel
from cadset.sources import archive_tm
from cadset.synth.generate import COCO_REL

LOGGER = "cadset.build_manifest"


def png(root: Path, rel: str) -> str:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    Image.new("L", (4, 4), 255).save(p, format="PNG")
    return rel


def touch(root: Path, rel: str, text: str = "x") -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def add_uspto(root: Path, patent: str, ipc: str = "F16C", names=("a.png",), make_files=True) -> None:
    files = [f"images/uspto/{patent}/{n}" for n in names]
    if make_files:
        for f in files:
            png(root, f)
    rec = {
        "patent_no": patent, "title": "t", "abstract": "a", "ipc": ipc,
        "files": files, "source_url": f"https://example.test/{patent}", "bulk_file": "b.tar",
    }
    (root / "meta").mkdir(parents=True, exist_ok=True)
    with open(root / "meta" / "uspto.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def add_synth(root: Path, family: str, sample: str, dxf: bool = True) -> None:
    rel = png(root, f"images/synth/{family}/{sample}.png")
    if dxf:
        touch(root, f"dxf/synth/{family}/{sample}.dxf")
    coco_path = root / COCO_REL
    coco = json.loads(coco_path.read_text(encoding="utf-8")) if coco_path.exists() else {"images": []}
    coco["images"].append({"id": len(coco["images"]) + 1, "file_name": rel})
    touch(root, COCO_REL.as_posix(), json.dumps(coco))


def add_layout(root: Path, source: str, preset: str, sample: str, dxf: bool = True, coco: bool = True) -> None:
    rel = png(root, f"images/{source}/{preset}/{sample}.png")
    if dxf:
        touch(root, f"dxf/{source}/{preset}/{sample}.dxf")
    if coco:
        coco_path = root / regions_rel(source)
        data = json.loads(coco_path.read_text(encoding="utf-8")) if coco_path.exists() else {"images": []}
        data["images"].append({"id": len(data["images"]) + 1, "file_name": rel})
        touch(root, regions_rel(source).as_posix(), json.dumps(data))


def add_kaggle(root: Path, source: str, rels, files=None, license_="CC0-1.0", slug="own/set") -> None:
    for r in rels:
        png(root, f"images/{source}/{r}")
    touch(root, f"meta/{source}.json", json.dumps({"slug": slug, "license": license_, "files": len(rels) if files is None else files}))


def add_manual(root: Path, ident: str, pages=(1,)) -> None:
    for p in pages:
        png(root, f"images/archive_tm/{ident}/{ident}_p{p:04d}.png")


@pytest.fixture
def root(tmp_path) -> Path:
    return tmp_path / "data"


@pytest.fixture(autouse=True)
def items_file(tmp_path, monkeypatch) -> Path:
    """The committed archive_tm list is the gate; tests use their own list."""
    path = tmp_path / "items.txt"
    path.write_text("TM9-1750K # creator: x\nTM9-1 # creator: x\n", encoding="utf-8")
    monkeypatch.setattr(archive_tm, "ITEMS_PATH", path)
    return path


def full_tree(root: Path) -> None:
    add_uspto(root, "100", "F16C", ("a.png", "b.png"))
    add_manual(root, "TM9-1750K", (1, 30))
    add_kaggle(root, "kaggle_2d", ["sub/x.png"])
    add_synth(root, "shaft", "shaft_00000")


def test_scan_fills_source_license_label_category(root):
    add_uspto(root, "100", "F16C", ("a.png",))
    (row,) = scan(root)
    assert (row.source, row.license, row.raw_label, row.category) == ("uspto", "PD", "F16C", "bearings")
    assert (row.path, row.source_id, row.group, row.split, row.dxf_path) == (
        "images/uspto/100/a.png", "100", "100", "train", "",
    )
    assert row.source_url == "https://example.test/100"


def test_scan_links_synth_png_to_dxf(root):
    add_synth(root, "shaft", "shaft_00000")
    (row,) = scan(root)
    assert row.dxf_path == "dxf/synth/shaft/shaft_00000.dxf"
    assert (row.source_id, row.source_url, row.raw_label, row.category, row.group, row.license) == (
        "shaft_00000", "", "shaft", "shafts", "shaft_00000", "own",
    )


def test_scan_rejects_unknown_source_folder(root):
    png(root, "images/misumi/a.png")
    with pytest.raises(ManifestError, match="misumi"):
        scan(root)


def test_scan_rejects_image_without_meta(root):
    add_uspto(root, "100")
    png(root, "images/uspto/999/x.png")
    with pytest.raises(ManifestError, match="999"):
        scan(root)


def test_scan_rejects_synth_png_without_dxf(root):
    add_synth(root, "shaft", "shaft_00000", dxf=False)
    with pytest.raises(ManifestError, match="shaft_00000"):
        scan(root)


def test_scan_handles_missing_optional_sources(root):
    add_synth(root, "shaft", "shaft_00000")
    assert {r.source for r in scan(root)} == {"synth"}


def test_scan_without_images_dir_is_empty(root):
    assert scan(root) == []


def test_build_writes_valid_manifest(root):
    full_tree(root)
    rows = build(root)
    assert ManifestIndex.load(root).rows == rows
    assert len(rows) == 6


def test_build_is_reproducible(root):
    full_tree(root)
    build(root)
    first = (root / "manifest.csv").read_bytes()
    (root / "manifest.csv").unlink()
    build(root)
    assert (root / "manifest.csv").read_bytes() == first


def test_scan_rows_sorted_by_path(root):
    full_tree(root)
    paths = [r.path for r in scan(root)]
    assert paths == sorted(paths)


def test_archive_tm_row(root):
    add_manual(root, "TM9-1750K", (30,))
    (row,) = scan(root)
    assert (row.source_id, row.source_url, row.group, row.raw_label, row.category, row.license) == (
        "TM9-1750K#p30", "https://archive.org/details/TM9-1750K", "TM9-1750K", "", "", "PD",
    )


def test_kaggle_row_keeps_nested_path_and_manifest_license(root):
    add_kaggle(root, "kaggle_2d", ["a/b/c.PNG"], license_="CC0-1.0")
    (row,) = scan(root)
    assert row.path == "images/kaggle_2d/a/b/c.PNG"
    assert (row.source_id, row.group) == ("own/set/a/b/c.PNG", "a/b/c.PNG")
    assert row.source_url == "https://www.kaggle.com/datasets/own/set"
    assert (row.license, row.category, row.raw_label) == ("CC0", "", "")


def test_kaggle_airbag_category(root):
    add_kaggle(root, "kaggle_airbag", ["a.jpg"], license_="CC-BY-4.0")
    (row,) = scan(root)
    assert (row.category, row.license) == ("airbag_module", "CC-BY-4.0")


@pytest.mark.parametrize("source,recorded", [("kaggle_airbag", "CC BY 4.0"), ("kaggle_2d", "CC-BY-4.0"), ("kaggle_2d", None)])
def test_kaggle_recorded_license_must_match_expected(root, source, recorded):
    add_kaggle(root, source, ["a.png"], license_=recorded)
    with pytest.raises(ManifestError, match=f"meta/{source}.json"):
        scan(root)


def test_kaggle_without_meta_is_error(root):
    png(root, "images/kaggle_2d/a.png")
    with pytest.raises(ManifestError, match="kaggle_2d"):
        scan(root)


def test_kaggle_files_count_mismatch_is_error(root):
    add_kaggle(root, "kaggle_2d", ["a.png", "b.png"], files=3)
    with pytest.raises(ManifestError, match="kaggle_2d"):
        scan(root)


def test_uspto_listed_file_missing_is_error(root):
    add_uspto(root, "100", names=("a.png", "gone.png"), make_files=False)
    png(root, "images/uspto/100/a.png")
    with pytest.raises(ManifestError, match="gone.png"):
        scan(root)


def test_uspto_unknown_ipc_is_error(root):
    add_uspto(root, "100", ipc="Z99Z")
    with pytest.raises(ManifestError, match="Z99Z"):
        scan(root)


def test_uspto_bad_json_line_names_line_number(root):
    add_uspto(root, "100")
    with open(root / "meta" / "uspto.jsonl", "a", encoding="utf-8") as f:
        f.write("{not json\n")
    with pytest.raises(ManifestError, match=r"uspto\.jsonl:2"):
        scan(root)


def test_uspto_duplicate_patent_no_is_error(root):
    add_uspto(root, "100", names=("a.png",))
    add_uspto(root, "100", names=("b.png",))
    with pytest.raises(ManifestError, match="100"):
        scan(root)


def test_stray_file_under_images_is_error(root):
    add_synth(root, "shaft", "shaft_00000")
    touch(root, "images/readme.txt")
    with pytest.raises(ManifestError, match="readme.txt"):
        scan(root)


def test_misnamed_archive_tm_file_is_error(root):
    png(root, "images/archive_tm/TM9-1/page1.png")
    png(root, "images/archive_tm/TM9-1/OTHER_p0001.png")
    with pytest.raises(ManifestError) as e:
        scan(root)
    assert "page1.png" in str(e.value) and "OTHER_p0001.png" in str(e.value)


def test_synth_png_in_wrong_place_is_error(root):
    png(root, "images/synth/shaft/sub/x.png")
    with pytest.raises(ManifestError, match="x.png"):
        scan(root)


def test_non_image_file_is_not_a_row_and_is_warned(root, caplog):
    add_manual(root, "TM9-1")
    touch(root, "images/archive_tm/TM9-1/notes.txt")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        rows = scan(root)
    assert len(rows) == 1
    assert any("archive_tm" in r.getMessage() and "notes.txt" in r.getMessage() for r in caplog.records)


def test_all_problems_are_reported_together(root):
    png(root, "images/misumi/a.png")
    add_synth(root, "shaft", "shaft_00000", dxf=False)
    with pytest.raises(ManifestError) as e:
        scan(root)
    lines = str(e.value).splitlines()
    assert any("misumi" in ln for ln in lines) and any("shaft_00000" in ln for ln in lines)


def test_build_without_images_is_error(root):
    root.mkdir()
    with pytest.raises(ManifestError, match="no images"):
        build(root)
    assert not (root / "manifest.csv").exists()


def test_main_prints_both_tables(root, monkeypatch, capsys):
    full_tree(root)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "uspto" in out and "synth" in out and "train" in out and "val" in out and "test" in out
    assert "bearings" in out and "shafts" in out and "(라벨 없음)" in out
    assert (root / "manifest.csv").is_file()


def test_main_reports_problems_on_stderr(root, monkeypatch, capsys):
    png(root, "images/misumi/a.png")
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    assert main([]) == 1
    cap = capsys.readouterr()
    assert "misumi" in cap.err
    assert "Traceback" not in cap.err


def test_archive_tm_folder_not_in_items_list_is_error(root):
    add_manual(root, "TM9-1750K")
    add_manual(root, "some_catalog", (1, 2))
    with pytest.raises(ManifestError) as e:
        scan(root)
    lines = str(e.value).splitlines()
    assert len(lines) == 1 and "images/archive_tm/some_catalog" in lines[0]


def test_archive_tm_page_number_may_exceed_four_digits(root):
    add_manual(root, "TM9-1", (10000,))
    (row,) = scan(root)
    assert row.source_id == "TM9-1#p10000"


def test_synth_without_coco_file_is_error(root):
    add_synth(root, "shaft", "shaft_00000")
    (root / COCO_REL).unlink()
    with pytest.raises(ManifestError, match="synth_regions.coco.json"):
        scan(root)


@pytest.mark.parametrize("change", ["extra", "missing"])
def test_synth_coco_must_list_exactly_the_synth_pngs(root, change):
    add_synth(root, "shaft", "shaft_00000")
    add_synth(root, "gear", "gear_00000")
    coco_path = root / COCO_REL
    coco = json.loads(coco_path.read_text(encoding="utf-8"))
    if change == "extra":
        coco["images"].append({"id": 9, "file_name": "images/synth/shaft/shaft_00099.png"})
    else:
        coco["images"].pop()
    coco_path.write_text(json.dumps(coco), encoding="utf-8")
    with pytest.raises(ManifestError, match="synth_regions.coco.json"):
        scan(root)


def test_unreadable_coco_file_is_error(root):
    add_synth(root, "shaft", "shaft_00000")
    (root / COCO_REL).write_text("{torn", encoding="utf-8")
    with pytest.raises(ManifestError, match="synth_regions.coco.json"):
        scan(root)


def test_real_writers_feed_the_scan(root, tmp_path):
    """Every collector's own writer into one root, then build: the file-name and meta contract."""
    from collections import Counter

    from cadset.sources.archive_tm import extract_pages
    from cadset.sources.kaggle_sets import ingest
    from cadset.sources.uspto import process_tar
    from cadset.synth.generate import generate_one, write_coco
    from tests.test_archive_tm import make_pdf
    from tests.test_kaggle_sets import make_image
    from tests.test_uspto import make_tar, make_zip

    tar = make_tar(tmp_path / "w.tar", [("I1/UTIL/US11111111-20250107.ZIP", make_zip("11111111", sheets=(1, 2)))])
    process_tar(tar, root, {})
    pdf = tmp_path / "TM9-1.pdf"
    pdf.write_bytes(make_pdf(3))
    extract_pages(pdf, "TM9-1", root)
    for source, slug, license_name, names in (("kaggle_2d", "own/drawings", "CC0-1.0", ("a.png", "sub/b.jpg")),
                                              ("kaggle_airbag", "own/airbag", "CC-BY-4.0", ("c.png",))):
        src = tmp_path / "unpacked" / source
        for n in names:
            make_image(src / n, fmt="JPEG" if n.endswith(".jpg") else "PNG")
        ingest(src, source, slug, root, license_name)
    samples = [generate_one(f"{f}_00000", f, seed=i, root=root, px_long_side=400) for i, f in enumerate(("shaft", "gear"))]
    write_coco(samples, root / COCO_REL, root)

    rows = build(root)
    assert Counter((r.source, r.license) for r in rows) == {
        ("uspto", "PD"): 2, ("archive_tm", "PD"): 3, ("kaggle_2d", "CC0"): 2,
        ("kaggle_airbag", "CC-BY-4.0"): 1, ("synth", "own"): 2,
    }
    assert ManifestIndex.load(root).rows == rows


def test_scan_layout_sources(root):
    add_layout(root, "synth_layout", "br_grid", "br_grid_00000")
    add_layout(root, "synth_layout_ood", "tl_grid", "tl_grid_00000")
    assert scan(root) == [
        ManifestRow("images/synth_layout/br_grid/br_grid_00000.png", "synth_layout", "br_grid_00000", "", "own",
                    "br_grid", "", "train", "br_grid_00000", "dxf/synth_layout/br_grid/br_grid_00000.dxf"),
        ManifestRow("images/synth_layout_ood/tl_grid/tl_grid_00000.png", "synth_layout_ood", "tl_grid_00000", "", "own",
                    "tl_grid", "", "train", "tl_grid_00000", "dxf/synth_layout_ood/tl_grid/tl_grid_00000.dxf"),
    ]


def test_scan_layout_unknown_preset_is_error(root):
    add_layout(root, "synth_layout", "nope", "nope_00000")
    with pytest.raises(ManifestError, match="nope"):
        scan(root)


def test_scan_layout_ood_preset_under_wrong_source_is_error(root):
    add_layout(root, "synth_layout", "tl_grid", "tl_grid_00000")
    with pytest.raises(ManifestError, match="tl_grid"):
        scan(root)


def test_layout_without_coco_file_is_error(root):
    add_layout(root, "synth_layout", "br_grid", "br_grid_00000", coco=False)
    with pytest.raises(ManifestError, match="synth_layout_regions.coco.json"):
        scan(root)


@pytest.mark.parametrize("change", ["extra", "missing"])
def test_layout_coco_must_list_exactly_its_pngs(root, change):
    add_layout(root, "synth_layout_ood", "tl_grid", "tl_grid_00000")
    add_layout(root, "synth_layout_ood", "bc_compact", "bc_compact_00000")
    coco_path = root / regions_rel("synth_layout_ood")
    coco = json.loads(coco_path.read_text(encoding="utf-8"))
    if change == "extra":
        coco["images"].append({"id": 9, "file_name": "images/synth_layout_ood/tl_grid/tl_grid_00099.png"})
    else:
        coco["images"].pop()
    coco_path.write_text(json.dumps(coco), encoding="utf-8")
    with pytest.raises(ManifestError, match="synth_layout_ood_regions.coco.json"):
        scan(root)


def test_synth_scan_unchanged_by_layout_sources(root):
    """기대값은 이 과제의 코드를 고치기 전에 뽑은 것."""
    add_synth(root, "shaft", "shaft_00000")
    add_synth(root, "gear", "gear_00001")
    assert scan(root) == [
        ManifestRow("images/synth/gear/gear_00001.png", "synth", "gear_00001", "", "own", "gear", "gears", "train",
                    "gear_00001", "dxf/synth/gear/gear_00001.dxf"),
        ManifestRow("images/synth/shaft/shaft_00000.png", "synth", "shaft_00000", "", "own", "shaft", "shafts", "train",
                    "shaft_00000", "dxf/synth/shaft/shaft_00000.dxf"),
    ]


def test_synth_scan_problems_unchanged_by_layout_sources(tmp_path):
    add_synth(tmp_path, "shaft", "shaft_00000", dxf=False)
    add_synth(tmp_path, "nope", "nope_00000")
    png(tmp_path, "images/synth/shaft/sub/x.png")
    with pytest.raises(ManifestError) as e:
        scan(tmp_path)
    assert str(e.value).splitlines() == [
        "images/synth/shaft/sub/x.png: labels/synth_regions.coco.json에 없음",
        "images/synth/nope/nope_00000.png: 합성 부품 유형 'nope'를 모름",
        "images/synth/shaft/shaft_00000.png: 짝이 되는 dxf/synth/shaft/shaft_00000.dxf가 없음",
        "images/synth/shaft/sub/x.png: images/synth/{family}/{sample_id}.png 꼴이 아님",
    ]
