import dataclasses
import shutil

import pytest

from cadset.manifest import (
    ALLOWED_LICENSE,
    ManifestError,
    ManifestIndex,
    ManifestRow,
    read_manifest,
    validate_manifest,
    write_manifest,
)

CATS = frozenset({"shafts", "gears"})


def make_row(root, rel="images/synth/shaft/a.png", **kw):
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b"x")
    base = dict(
        path=rel, source="synth", source_id="s1", source_url="", license="own",
        raw_label="shaft", category="shafts", split="train", group="g1", dxf_path="",
    )
    base.update(kw)
    return ManifestRow(**base)


def test_roundtrip_in_path_with_space_and_korean(tmp_path):
    root = tmp_path / "indecent idea" / "데이터"
    rows = [make_row(root, source_url="https://example.org/a?b=1,2", raw_label='say "hi", ok')]
    write_manifest(rows, root)
    assert read_manifest(root) == rows
    assert "\\" not in (root / "manifest.csv").read_text(encoding="utf-8")


def test_write_is_byte_identical_and_header_first(tmp_path):
    root = tmp_path / "r"
    rows = [make_row(root), make_row(root, rel="images/synth/shaft/b.png", group="g2")]
    p = write_manifest(rows, root)
    first = p.read_bytes()
    write_manifest(rows, root)
    assert p.read_bytes() == first
    header = first.decode("utf-8").split("\n")[0]
    assert header == ",".join(f.name for f in dataclasses.fields(ManifestRow))
    assert b"\r" not in first and not first.startswith(b"\xef\xbb\xbf")


def test_manifest_moves_with_root(tmp_path):
    root = tmp_path / "a"
    row = make_row(root)
    write_manifest([row], root)
    new_root = tmp_path / "b"
    shutil.move(str(root), str(new_root))
    assert ManifestIndex.load(new_root).abspath(row).exists()


def test_validate_accepts_valid_rows(tmp_path):
    rows = [make_row(tmp_path), make_row(tmp_path, rel="images/synth/shaft/b.png", category="")]
    validate_manifest(rows, tmp_path, CATS)


def test_validate_rejects_wrong_license(tmp_path):
    row = make_row(tmp_path, rel="images/uspto/a.png", source="uspto", license="CC0")
    with pytest.raises(ManifestError, match="license 'CC0' != 'PD'"):
        validate_manifest([row], tmp_path, CATS)


def test_validate_rejects_unknown_source(tmp_path):
    row = make_row(tmp_path, source="grabcad", license="own")
    with pytest.raises(ManifestError):
        validate_manifest([row], tmp_path, CATS)


def test_validate_rejects_banned_marker(tmp_path):
    row = make_row(tmp_path, rel="images/uspto/MiSUMi_x.png", source="uspto", license="PD")
    with pytest.raises(ManifestError, match="banned marker 'misumi' in path"):
        validate_manifest([row], tmp_path, CATS)


def test_validate_rejects_nsk_marker_case_insensitive(tmp_path):
    row = make_row(tmp_path, rel="images/uspto/NSK_x.png", source="uspto", license="PD")
    with pytest.raises(ManifestError, match="banned marker 'nsk' in path"):
        validate_manifest([row], tmp_path, CATS)


def test_validate_rejects_banned_marker_in_url(tmp_path):
    row = make_row(tmp_path, source_url="https://www.partcommunity.com/x")
    with pytest.raises(ManifestError, match="banned marker 'partcommunity' in source_url"):
        validate_manifest([row], tmp_path, CATS)


def test_validate_rejects_missing_file(tmp_path):
    row = make_row(tmp_path)
    (tmp_path / row.path).unlink()
    with pytest.raises(ManifestError):
        validate_manifest([row], tmp_path, CATS)


def test_validate_rejects_duplicate_path(tmp_path):
    row = make_row(tmp_path)
    with pytest.raises(ManifestError):
        validate_manifest([row, row], tmp_path, CATS)


def test_validate_rejects_bad_split(tmp_path):
    row = make_row(tmp_path, split="dev")
    with pytest.raises(ManifestError, match="bad split 'dev'"):
        validate_manifest([row], tmp_path, CATS)


def test_validate_rejects_group_across_splits(tmp_path):
    a = make_row(tmp_path, split="train")
    b = make_row(tmp_path, rel="images/synth/shaft/b.png", split="test")
    with pytest.raises(ManifestError):
        validate_manifest([a, b], tmp_path, CATS)


def test_validate_rejects_unknown_category(tmp_path):
    row = make_row(tmp_path, category="bolt")
    with pytest.raises(ManifestError):
        validate_manifest([row], tmp_path, CATS)


def test_validate_rejects_backslash_absolute_and_dotdot_paths(tmp_path):
    # every target file really exists, so only the path-format rule can reject these
    for target in (tmp_path / "images/synth/a.png", tmp_path.parent / "outside.png", tmp_path / "abs.png"):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")
    cases = (
        ("images\\synth\\a.png", "backslash"),
        ("../outside.png", "'..'"),
        ((tmp_path / "abs.png").as_posix(), "absolute"),
        ("C:abs.png", "drive"),
    )
    for bad, rule in cases:
        row = dataclasses.replace(make_row(tmp_path), path=bad)
        with pytest.raises(ManifestError) as e:
            validate_manifest([row], tmp_path, CATS)
        assert rule in str(e.value), bad
        assert "not found" not in str(e.value), bad


def test_validate_checks_dxf_path(tmp_path):
    ok = make_row(tmp_path, dxf_path="dxf/a.dxf")
    with pytest.raises(ManifestError):  # dxf file not created
        validate_manifest([ok], tmp_path, CATS)
    (tmp_path / "dxf").mkdir()
    (tmp_path / "dxf" / "a.dxf").write_bytes(b"x")
    validate_manifest([ok], tmp_path, CATS)


def test_validate_reports_all_problems(tmp_path):
    a = make_row(tmp_path, rel="images/synth/shaft/first.png", split="dev")
    b = make_row(tmp_path, rel="images/synth/shaft/second.png", category="bolt", group="g2")
    with pytest.raises(ManifestError) as e:
        validate_manifest([a, b], tmp_path, CATS)
    msg = str(e.value)
    assert "images/synth/shaft/first.png" in msg
    assert "images/synth/shaft/second.png" in msg


def test_require_rejects_file_not_in_manifest(tmp_path):
    row = make_row(tmp_path)
    write_manifest([row], tmp_path)
    idx = ManifestIndex.load(tmp_path)
    with pytest.raises(ManifestError):
        idx.require("images/x.png")
    with pytest.raises(ManifestError):
        idx.require(tmp_path.parent / "elsewhere.png")


def test_require_accepts_absolute_path(tmp_path):
    row = make_row(tmp_path)
    write_manifest([row], tmp_path)
    idx = ManifestIndex.load(tmp_path)
    assert idx.require(tmp_path / row.path) == row
    assert idx.require(row.path.replace("/", "\\")) == row
    assert idx.require(row.path) == row


def test_load_defaults_to_data_root(monkeypatch, tmp_path):
    row = make_row(tmp_path)
    write_manifest([row], tmp_path)
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path))
    assert ManifestIndex.load().rows == [row]


def test_select_filters(tmp_path):
    rows = [
        make_row(tmp_path, rel="images/synth/shaft/a.png", group="g1"),
        make_row(tmp_path, rel="images/synth/shaft/b.png", group="g2", category=""),
        make_row(tmp_path, rel="images/synth/shaft/c.png", group="g3", split="val"),
        make_row(tmp_path, rel="images/uspto/d.png", source="uspto", license="PD", group="g4"),
    ]
    write_manifest(rows, tmp_path)
    idx = ManifestIndex.load(tmp_path)
    assert idx.select(source="synth", split="train", labeled=True) == [rows[0]]
    assert idx.select(labeled=False) == [rows[1]]
    assert idx.select() == rows
    assert idx.select(source="uspto") == [rows[3]]


def test_validate_rejects_path_outside_its_source_folder(tmp_path):
    row = make_row(tmp_path, rel="images/archive_tm/x/a.png")  # source is synth
    with pytest.raises(ManifestError, match="not under images/synth/"):
        validate_manifest([row], tmp_path, CATS)


def write_rows(tmp_path, n=2):
    rows = [make_row(tmp_path, rel=f"images/synth/shaft/{i}.png", group=f"g{i}") for i in range(n)]
    write_manifest(rows, tmp_path)
    return rows


def test_read_rejects_bom_and_wrong_header(tmp_path):
    write_rows(tmp_path)
    p = tmp_path / "manifest.csv"
    good = p.read_bytes()
    p.write_bytes(b"\xef\xbb\xbf" + good)
    with pytest.raises(ManifestError, match="header"):
        read_manifest(tmp_path)
    p.write_bytes(good.replace(b"dxf_path", b"dxf", 1))
    with pytest.raises(ManifestError, match="header"):
        read_manifest(tmp_path)


def test_read_rejects_row_with_wrong_cell_count(tmp_path):
    write_rows(tmp_path)
    p = tmp_path / "manifest.csv"
    p.write_bytes(p.read_bytes()[:-20])  # cut mid-row, as an interrupted write would
    with pytest.raises(ManifestError, match="cells"):
        read_manifest(tmp_path)
    with pytest.raises(ManifestError, match="cells"):
        ManifestIndex.load(tmp_path)


def test_empty_manifest_is_error_and_header_only_is_zero_rows(tmp_path):
    (tmp_path / "manifest.csv").write_bytes(b"")
    with pytest.raises(ManifestError, match="empty"):
        ManifestIndex.load(tmp_path)
    write_manifest([], tmp_path)
    assert ManifestIndex.load(tmp_path).rows == []


def test_load_validates_rows(tmp_path):
    rows = write_rows(tmp_path)
    p = tmp_path / "manifest.csv"
    good = p.read_text(encoding="utf-8")
    p.write_text(good.replace(",own,", ",CC-BY-NC-4.0,", 1), encoding="utf-8")
    with pytest.raises(ManifestError, match="CC-BY-NC-4.0"):
        ManifestIndex.load(tmp_path)
    p.write_text(good.replace(",shafts,", ",shaft,", 1), encoding="utf-8")  # real taxonomy is used
    with pytest.raises(ManifestError, match="unknown category 'shaft'"):
        ManifestIndex.load(tmp_path)
    p.write_text(good + good.splitlines()[1] + "\n", encoding="utf-8")
    with pytest.raises(ManifestError, match="duplicate path"):
        ManifestIndex.load(tmp_path)
    p.write_text(good, encoding="utf-8")
    assert ManifestIndex.load(tmp_path).rows == rows


def test_interrupted_write_keeps_previous_manifest(tmp_path):
    rows = write_rows(tmp_path)
    before = (tmp_path / "manifest.csv").read_bytes()
    with pytest.raises(TypeError):
        write_manifest([rows[0], "not a row"], tmp_path)
    assert (tmp_path / "manifest.csv").read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["images", "manifest.csv"]


def test_layout_sources_are_own_license():
    assert ALLOWED_LICENSE["synth_layout"] == ALLOWED_LICENSE["synth_layout_ood"] == "own"
