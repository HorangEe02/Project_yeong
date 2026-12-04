import io
import json
import logging
import tarfile
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from cadset.sources import uspto
from cadset.sources.uspto import (
    MAX_PER_CLASS,
    SOURCE_URL,
    extract_patent,
    iter_patent_zips,
    load_meta,
    main,
    parse_grant_xml,
    process_tar,
)


def make_xml(patent_no="12345678", ipcs=("F16C",), appl_type="utility", title="Roller  bearing",
             abstract="A bearing\n  with <b>rollers</b>.", doctype=True) -> bytes:
    ipcr = "".join(
        f"<classification-ipcr><section>{i[0]}</section><class>{i[1:3]}</class>"
        f"<subclass>{i[3]}</subclass></classification-ipcr>"
        for i in ipcs
    )
    dt = '<!DOCTYPE us-patent-grant SYSTEM "us-patent-grant-v47-2022-02-17.dtd" [ ]>\n' if doctype else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n' + dt +
        "<us-patent-grant><us-bibliographic-data-grant>"
        f"<publication-reference><document-id><country>US</country><doc-number>{patent_no}</doc-number>"
        "</document-id></publication-reference>"
        f'<application-reference appl-type="{appl_type}"><document-id><doc-number>1</doc-number>'
        "</document-id></application-reference>"
        f"<classifications-ipcr>{ipcr}</classifications-ipcr>"
        f"<invention-title>{title}</invention-title></us-bibliographic-data-grant>"
        f"<abstract><p>{abstract}</p></abstract></us-patent-grant>"
    ).encode("utf-8")


def make_tiff(w=100, h=80) -> bytes:
    im = Image.new("1", (w, h), 1)
    for x in range(w):
        im.putpixel((x, h // 2), 0)
    buf = io.BytesIO()
    im.save(buf, format="TIFF")
    return buf.getvalue()


def make_zip(patent_no="12345678", sheets=(1, 2, 3), ipcs=("F16C",), xml=None, size=(100, 80),
             extra=None, folder="") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        if xml is not False:
            z.writestr(f"{folder}US{patent_no}-20250107.XML", xml if xml is not None else make_xml(patent_no, ipcs))
        for n in sheets:
            data = sheets[n] if isinstance(sheets, dict) else make_tiff(*size)
            z.writestr(f"{folder}US{patent_no}-20250107-D{n:05d}.TIF", data)
        for name, data in (extra or {}).items():
            z.writestr(folder + name, data)
    return buf.getvalue()


def make_tar(path: Path, zips: list[tuple[str, bytes]]) -> Path:
    with tarfile.open(path, "w") as tf:
        for name, data in zips:
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data))
    return path


def meta_lines(root: Path) -> list[dict]:
    p = root / "meta" / "uspto.jsonl"
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def pngs(root: Path) -> list[Path]:
    return sorted((root / "images" / "uspto").rglob("*.png"))


def three_patent_tar(tmp_path):
    return make_tar(tmp_path / "w.tar", [
        ("I20250107/UTIL1/US11111111-20250107.ZIP", make_zip("11111111", sheets=(1, 2))),
        ("I20250107/UTIL2/US22222222-20250107.ZIP", make_zip("22222222", sheets=(1, 2), ipcs=("A61B",))),
        ("I20250107/UTIL3/US33333333-20250107.ZIP", make_zip("33333333", sheets=(1, 2))),
    ])


# ---- parse_grant_xml ----

def test_parse_keeps_target_ipc():
    m = parse_grant_xml(make_xml())
    assert m == uspto.PatentMeta(patent_no="12345678", title="Roller bearing", abstract="A bearing with rollers.",
                                 ipc="F16C", files=())


def test_parse_skips_other_ipc():
    assert parse_grant_xml(make_xml(ipcs=("A61B",))) is None


def test_parse_uses_main_ipc_only():
    assert parse_grant_xml(make_xml(ipcs=("A61B", "F16C"))) is None


def test_parse_skips_design_patent():
    assert parse_grant_xml(make_xml(appl_type="design")) is None


def test_parse_returns_none_on_broken_xml():
    assert parse_grant_xml(b"<us-patent-grant><oops>") is None


def test_parse_rejects_unsafe_patent_number():
    assert parse_grant_xml(make_xml(patent_no="../evil")) is None
    assert parse_grant_xml(make_xml(patent_no="0123456")).patent_no == "0123456"


def test_broken_xml_logs_warning(tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="cadset.sources.uspto"):
        assert extract_patent(make_zip(xml=b"<broken"), tmp_path, {}, "w.tar") is None
    assert any("XML" in r.getMessage() for r in caplog.records)


# ---- extract_patent ----

def test_extract_writes_png_capped_at_2000(tmp_path):
    z = make_zip(sheets=(1,), size=(3000, 2000))
    meta = extract_patent(z, tmp_path, {}, "w.tar")
    assert meta.files == ("images/uspto/12345678/12345678-D01.png",)
    with Image.open(tmp_path / meta.files[0]) as im:
        assert im.size == (2000, 1333) and im.mode == "L"


def test_extract_does_not_upscale(tmp_path):
    meta = extract_patent(make_zip(sheets=(1,), size=(100, 80)), tmp_path, {}, "w.tar")
    with Image.open(tmp_path / meta.files[0]) as im:
        assert im.size == (100, 80)


def test_extract_limits_sheets_per_patent(tmp_path):
    counts: dict[str, int] = {}
    meta = extract_patent(make_zip(sheets=(5, 4, 3, 2, 1)), tmp_path, counts, "w.tar")
    assert [Path(f).name for f in meta.files] == [f"12345678-D0{n}.png" for n in (1, 2, 3)]
    assert len(pngs(tmp_path)) == 3 and counts == {"F16C": 3}


def test_extract_skips_front_page_and_other_images(tmp_path):
    z = make_zip(sheets=(0, 1), extra={"US12345678-20250107-C00001.TIF": make_tiff(),
                                       "us12345678-20250107-m00001.tif": make_tiff()}, folder="sub/")
    meta = extract_patent(z, tmp_path, {}, "w.tar")
    assert [Path(f).name for f in meta.files] == ["12345678-D01.png"]


def test_extract_respects_class_cap(tmp_path):
    counts = {"F16C": MAX_PER_CLASS}
    assert extract_patent(make_zip(), tmp_path, counts, "w.tar") is None
    assert not (tmp_path / "images").exists() and meta_lines(tmp_path) == []


def test_extract_cap_is_exact(tmp_path):
    counts = {"F16C": MAX_PER_CLASS - 1}
    meta = extract_patent(make_zip(sheets=(1, 2, 3)), tmp_path, counts, "w.tar")
    assert len(meta.files) == 1 and len(pngs(tmp_path)) == 1
    assert counts["F16C"] == MAX_PER_CLASS
    assert len(meta_lines(tmp_path)[0]["files"]) == 1


def test_extract_skips_corrupt_tiff(tmp_path, caplog):
    sheets = {1: make_tiff(), 2: b"not a tiff", 3: make_tiff()}
    counts: dict[str, int] = {}
    with caplog.at_level(logging.WARNING, logger="cadset.sources.uspto"):
        meta = extract_patent(make_zip(sheets=sheets), tmp_path, counts, "w.tar")
    assert [Path(f).name for f in meta.files] == ["12345678-D01.png", "12345678-D03.png"]
    assert len(pngs(tmp_path)) == 2 and counts == {"F16C": 2}
    assert any("D00002" in r.getMessage() for r in caplog.records)


def test_extract_all_sheets_corrupt_writes_nothing(tmp_path):
    counts: dict[str, int] = {}
    assert extract_patent(make_zip(sheets={1: b"bad"}), tmp_path, counts, "w.tar") is None
    assert meta_lines(tmp_path) == [] and pngs(tmp_path) == [] and counts == {}


def test_extract_no_sheets_writes_nothing(tmp_path):
    assert extract_patent(make_zip(sheets=()), tmp_path, {}, "w.tar") is None
    assert meta_lines(tmp_path) == []


def test_extract_skips_zip_without_xml(tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="cadset.sources.uspto"):
        assert extract_patent(make_zip(xml=False), tmp_path, {}, "w.tar") is None
        assert extract_patent(b"this is not a zip", tmp_path, {}, "w.tar") is None
    assert len(caplog.records) == 2


def test_extract_metadata_line(tmp_path):
    extract_patent(make_zip(sheets=(1,)), tmp_path, {}, "w.tar")
    (line,) = meta_lines(tmp_path)
    assert line == {"patent_no": "12345678", "title": "Roller bearing", "abstract": "A bearing with rollers.",
                    "ipc": "F16C", "files": ["images/uspto/12345678/12345678-D01.png"],
                    "source_url": SOURCE_URL, "bulk_file": "w.tar"}


def test_extract_is_idempotent(tmp_path):
    counts: dict[str, int] = {}
    z = make_zip()
    assert extract_patent(z, tmp_path, counts, "w.tar") is not None
    n = len(pngs(tmp_path))
    assert extract_patent(z, tmp_path, counts, "w.tar") is None
    assert len(meta_lines(tmp_path)) == 1 and len(pngs(tmp_path)) == n and counts == {"F16C": 3}


def test_extract_redoes_leftover_pngs_without_meta_line(tmp_path):
    stale = tmp_path / "images" / "uspto" / "12345678"
    stale.mkdir(parents=True)
    (stale / "12345678-D01.png").write_bytes(b"half written")
    (stale / "12345678-D09.png").write_bytes(b"stale")
    counts: dict[str, int] = {}
    meta = extract_patent(make_zip(sheets=(1, 2)), tmp_path, counts, "w.tar")
    assert len(meta.files) == 2 and len(pngs(tmp_path)) == 2 and counts == {"F16C": 2}
    with Image.open(stale / "12345678-D01.png") as im:
        assert im.size == (100, 80)


def test_bad_line_in_meta_names_file_and_line(tmp_path):
    p = tmp_path / "meta" / "uspto.jsonl"
    p.parent.mkdir()
    p.write_text('{"patent_no": "1", "ipc": "F16C", "files": []}\n{broken\n', encoding="utf-8")
    with pytest.raises(ValueError, match=r"uspto\.jsonl.*2"):
        load_meta(tmp_path)


# ---- tar ----

def test_iter_patent_zips_finds_nested_zip_only(tmp_path):
    tar = make_tar(tmp_path / "w.tar", [("a/b/US1.ZIP", b"x"), ("a/readme.txt", b"y"), ("US2.zip", b"z")])
    assert list(iter_patent_zips(tar)) == [("a/b/US1.ZIP", b"x"), ("US2.zip", b"z")]


def test_process_tar_extracts_all_matching(tmp_path, caplog):
    tar = make_tar(tmp_path / "w.tar", [
        ("US1.ZIP", make_zip("11111111")), ("US2.ZIP", make_zip("22222222")),
        ("US3.ZIP", make_zip("33333333", ipcs=("A61B",))),
    ])
    root = tmp_path / "root"
    with caplog.at_level(logging.INFO, logger="cadset.sources.uspto"):
        assert process_tar(tar, root, {}) == (2, False)
    assert any("3" in r.getMessage() and "2" in r.getMessage() for r in caplog.records if r.levelno == logging.INFO)
    assert {m["bulk_file"] for m in meta_lines(root)} == {"w.tar"}


def test_process_tar_handles_truncated_tar(tmp_path):
    full = three_patent_tar(tmp_path)
    raw = full.read_bytes()
    with tarfile.open(full) as tf:
        last = tf.getmembers()[-1]
        data_end = -(-(last.offset_data + last.size) // 512) * 512
    cut = tmp_path / "cut.tar"
    cut.write_bytes(raw[: int(data_end * 0.6)])  # inside the second ZIP; the end padding is not counted
    root = tmp_path / "root"
    counts: dict[str, int] = {}
    n, truncated = process_tar(cut, root, counts)
    assert truncated is True and n == 1
    lines = meta_lines(root)  # every line parses
    assert [m["patent_no"] for m in lines] == ["11111111"]
    assert all((root / f).exists() for m in lines for f in m["files"]) and len(pngs(root)) == 2


def test_process_tar_truncated_at_end_of_last_member(tmp_path):
    full = three_patent_tar(tmp_path)
    with tarfile.open(full) as tf:
        last = tf.getmembers()[-1]
        data_end = -(-(last.offset_data + last.size) // 512) * 512
    cut = tmp_path / "cut.tar"
    cut.write_bytes(full.read_bytes()[:data_end])  # only the end-of-archive blocks are missing
    root = tmp_path / "root"
    assert process_tar(cut, root, {}) == (2, True)
    assert len(meta_lines(root)) == 2


def test_process_tar_truncated_inside_header(tmp_path):
    full = three_patent_tar(tmp_path)
    with tarfile.open(full) as tf:
        second = tf.getmembers()[1]
    cut = tmp_path / "cut.tar"
    cut.write_bytes(full.read_bytes()[: second.offset + 100])
    assert process_tar(cut, tmp_path / "root", {}) == (1, True)


def test_process_tar_complete_tar_is_not_truncated(tmp_path):
    assert process_tar(three_patent_tar(tmp_path), tmp_path / "root", {})[1] is False


def test_process_tar_twice_adds_nothing(tmp_path):
    tar = three_patent_tar(tmp_path)
    root = tmp_path / "root"
    counts: dict[str, int] = {}
    assert process_tar(tar, root, counts) == (2, False)
    lines = len(meta_lines(root))
    assert process_tar(tar, root, counts) == (0, False)
    assert len(meta_lines(root)) == lines and counts == {"F16C": 4}


def test_resume_after_truncated_tar_matches_disk(tmp_path):
    full = three_patent_tar(tmp_path)
    with tarfile.open(full) as tf:
        last = tf.getmembers()[-1]
        data_end = -(-(last.offset_data + last.size) // 512) * 512
    cut = tmp_path / "cut.tar"
    cut.write_bytes(full.read_bytes()[: int(data_end * 0.6)])
    root = tmp_path / "root"
    process_tar(cut, root, load_meta(root)[1])
    done, counts = load_meta(root)
    assert process_tar(full, root, counts) == (1, False)
    done, counts = load_meta(root)
    assert done == {"11111111", "33333333"} and counts == {"F16C": 4} and len(pngs(root)) == 4


def test_counts_restored_from_existing_meta(tmp_path, monkeypatch):
    extract_patent(make_zip("11111111"), tmp_path, {}, "w.tar")
    done, counts = load_meta(tmp_path)
    assert done == {"11111111"} and counts == {"F16C": 3}
    monkeypatch.setattr(uspto, "MAX_PER_CLASS", 4)
    meta = extract_patent(make_zip("22222222"), tmp_path, counts, "w.tar")
    assert len(meta.files) == 1 and counts == {"F16C": 4}


def test_load_meta_missing_file(tmp_path):
    assert load_meta(tmp_path) == (set(), {})


# ---- main ----

def test_main_without_tar_reports_location(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path))
    assert main([]) == 1
    assert str(tmp_path / "raw" / "uspto") in capsys.readouterr().out


def test_main_runs_over_fixture_tar(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path / "root"))
    tar = three_patent_tar(tmp_path)
    assert main(["--tar", str(tar)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "F16C: 4" in lines and "B60B: 0" in lines and "합계: 4" in lines
    assert len(meta_lines(tmp_path / "root")) == 2


def test_main_names_truncated_tar(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path / "root"))
    tar = three_patent_tar(tmp_path)
    tar.write_bytes(tar.read_bytes()[:3000])
    assert main(["--tar", str(tar)]) == 0
    assert "w.tar" in capsys.readouterr().out


def test_main_default_tars_sorted(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path))
    raw = tmp_path / "raw" / "uspto"
    raw.mkdir(parents=True)
    make_tar(raw / "b.tar", [("US2.ZIP", make_zip("22222222"))])
    make_tar(raw / "a.tar", [("US1.ZIP", make_zip("11111111"))])
    assert main([]) == 0
    assert [m["bulk_file"] for m in meta_lines(tmp_path)] == ["a.tar", "b.tar"]


# ---- fix round 1: corrupt compressed data, orphan directories ----

def make_deflated_zip(patent_no="12345678", corrupt=None, tiffs=(1,)) -> bytes:
    xml = make_xml(patent_no, abstract=" ".join(f"word{i * 7919 % 1000}" for i in range(400)))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"US{patent_no}.XML", xml)
        for n in tiffs:
            z.writestr(f"US{patent_no}-D{n:05d}.TIF", make_tiff(300, 200))
    raw = bytearray(buf.getvalue())
    if corrupt:
        with zipfile.ZipFile(io.BytesIO(bytes(raw))) as z:
            info = z.getinfo(corrupt)
        start = info.header_offset + 30 + len(info.filename.encode()) + 20
        raw[start:start + 20] = b"\xff" * 20
    return bytes(raw)


def test_extract_skips_zip_with_corrupt_deflate_xml(tmp_path, caplog):
    z = make_deflated_zip(corrupt="US12345678.XML")
    with caplog.at_level(logging.WARNING, logger="cadset.sources.uspto"):
        assert extract_patent(z, tmp_path, {}, "w.tar", "a.ZIP") is None
    assert any("a.ZIP" in r.getMessage() for r in caplog.records)


def test_extract_skips_truncated_zip_with_intact_xml(tmp_path):
    z = make_deflated_zip()
    assert extract_patent(z[: len(z) - 30], tmp_path, {}, "w.tar") is None


def test_extract_skips_corrupt_deflate_tiff_as_one_bad_sheet(tmp_path):
    z = make_deflated_zip(corrupt="US12345678-D00002.TIF", tiffs=(1, 2))
    meta = extract_patent(z, tmp_path, {}, "w.tar")
    assert [Path(f).name for f in meta.files] == ["12345678-D01.png"]


def test_main_removes_orphan_dirs(tmp_path, monkeypatch, caplog):
    root = tmp_path / "root"
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    tar = three_patent_tar(tmp_path)
    assert main(["--tar", str(tar)]) == 0
    orphan = root / "images" / "uspto" / "99999999"
    orphan.mkdir()
    (orphan / "99999999-D01.png").write_bytes(b"x")
    (root / "images" / "uspto" / "note.txt").write_text("keep")
    other = make_tar(tmp_path / "o.tar", [("US1.ZIP", make_zip("44444444", ipcs=("A61B",)))])
    with caplog.at_level(logging.WARNING, logger="cadset.sources.uspto"):
        assert main(["--tar", str(other)]) == 0
    assert not orphan.exists() and (root / "images" / "uspto" / "note.txt").exists()
    assert {p.parent.name for p in pngs(root)} == {"11111111", "33333333"}
    assert any("99999999" in r.getMessage() for r in caplog.records)


def test_main_refuses_sweep_without_meta_file(tmp_path, monkeypatch):
    root = tmp_path / "root"
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    d = root / "images" / "uspto" / "11111111"
    d.mkdir(parents=True)
    (d / "11111111-D01.png").write_bytes(b"x")
    with pytest.raises(RuntimeError, match=r"uspto\.jsonl"):
        main(["--tar", str(three_patent_tar(tmp_path))])
    assert (d / "11111111-D01.png").exists()


# ---- final fix wave ----

def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("L", (100, 80), 255).save(buf, format="PNG")
    return buf.getvalue()


def test_extract_opens_sheets_as_tiff_only(tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="cadset.sources.uspto"):
        meta = extract_patent(make_zip(sheets={1: png_bytes(), 2: make_tiff()}), tmp_path, {}, "w.tar")
    assert [Path(f).name for f in meta.files] == ["12345678-D02.png"]
    assert any("D00001" in r.getMessage() for r in caplog.records)


def test_extract_skips_patent_whose_old_folder_cannot_be_removed(tmp_path, monkeypatch, caplog):
    stuck = tmp_path / "root" / "images" / "uspto" / "11111111"
    stuck.mkdir(parents=True)
    (stuck / "11111111-D01.png").write_bytes(b"locked")
    real_rmtree = uspto.shutil.rmtree

    def rmtree(path, *a, **k):
        if Path(path) == stuck:
            raise PermissionError(13, "in use", str(path))
        return real_rmtree(path, *a, **k)

    monkeypatch.setattr(uspto.shutil, "rmtree", rmtree)
    with caplog.at_level(logging.WARNING, logger="cadset.sources.uspto"):
        assert process_tar(three_patent_tar(tmp_path), tmp_path / "root", {}) == (1, False)
    assert [m["patent_no"] for m in meta_lines(tmp_path / "root")] == ["33333333"]
    assert any("11111111" in r.getMessage() and "PermissionError" in r.getMessage() for r in caplog.records)


def test_extract_disk_error_while_saving_stops_the_run(tmp_path, monkeypatch):
    z = make_zip(sheets=(1, 2))  # built before save is patched: make_tiff saves too

    def full(self, *a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Image.Image, "save", full)
    with pytest.raises(OSError, match="No space"):
        extract_patent(z, tmp_path, {}, "w.tar")
    assert meta_lines(tmp_path) == []


def test_main_rejects_tar_path_that_is_not_a_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path / "root"))
    for bad in (tmp_path / "missing.tar", tmp_path):
        with pytest.raises(SystemExit) as e:
            main(["--tar", str(bad)])
        assert e.value.code == 2
        err = capsys.readouterr().err
        assert str(bad) in err and "Traceback" not in err
    assert not (tmp_path / "root").exists()


def test_process_tar_truncated_inside_target_zip_keeps_one_line(tmp_path):
    full = three_patent_tar(tmp_path)
    with tarfile.open(full) as tf:
        last = tf.getmembers()[-1]  # the second F16C patent
    cut = tmp_path / "cut.tar"
    cut.write_bytes(full.read_bytes()[: last.offset_data + last.size // 2])
    root = tmp_path / "root"
    assert process_tar(cut, root, {}) == (1, True)
    assert [m["patent_no"] for m in meta_lines(root)] == ["11111111"]
    assert {p.parent.name for p in pngs(root)} == {"11111111"}
