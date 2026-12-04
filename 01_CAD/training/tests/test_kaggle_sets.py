import json
import logging
import random
import sys
from pathlib import Path

import pytest
from PIL import Image

from cadset.sources import kaggle_sets
from cadset.sources.kaggle_sets import check_license, ingest, main, sample_files

LOGGER = "cadset.sources.kaggle_sets"
SLUG = "someone/two-dimensional-engineering-drawings"


def make_image(path: Path, size=(40, 30), fmt="PNG") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (200, 10, 10)).save(path, format=fmt)
    return path


def read_meta(root: Path, source: str) -> dict:
    return json.loads((root / "meta" / f"{source}.json").read_text(encoding="utf-8"))


def image_files(root: Path, source: str) -> list[str]:
    base = root / "images" / source
    return sorted(p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file())


def test_module_import_does_not_import_kaggle():
    assert "kaggle" not in sys.modules


# ---- check_license ----

def test_check_license_accepts_expected_and_returns_name():
    assert check_license({"licenses": [{"name": "CC0-1.0"}]}, "kaggle_2d") == "CC0-1.0"
    assert check_license({"licenses": [{"name": " CC-BY-4.0 "}, {"name": "CC-BY-4.0"}]}, "kaggle_airbag") == "CC-BY-4.0"


def test_check_license_rejects_noncommercial():
    with pytest.raises(ValueError, match="CC-BY-NC-SA-4.0"):
        check_license({"licenses": [{"name": "CC-BY-NC-SA-4.0"}]}, "kaggle_airbag")
    with pytest.raises(ValueError, match="CC0-1.0-extra"):
        check_license({"licenses": [{"name": "CC0-1.0-extra"}]}, "kaggle_2d")


def test_check_license_rejects_missing_license():
    with pytest.raises(ValueError):
        check_license({"title": "x"}, "kaggle_2d")
    with pytest.raises(ValueError):
        check_license({"licenses": [{}]}, "kaggle_2d")


def test_check_license_rejects_empty_list_and_mixed_names():
    with pytest.raises(ValueError):
        check_license({"licenses": []}, "kaggle_2d")
    with pytest.raises(ValueError):
        check_license({"licenses": [{"name": "CC0-1.0"}, {"name": "CC-BY-4.0"}]}, "kaggle_2d")


def test_check_license_rejects_unknown_source():
    with pytest.raises(ValueError, match="kaggle_other"):
        check_license({"licenses": [{"name": "CC0-1.0"}]}, "kaggle_other")


# ---- sample_files ----

def test_sample_is_deterministic_and_sized():
    files = [f"d/{i:05d}.png" for i in range(5000)]
    shuffled = files[:]
    random.Random(1).shuffle(shuffled)
    a = sample_files(files, 1000, 42)
    assert len(a) == 1000 == len(set(a)) and a == sorted(a) and set(a) <= set(files)
    assert sample_files(shuffled, 1000, 42) == a
    assert sample_files(files, 1000, 43) != a


def test_sample_returns_all_when_fewer():
    assert sample_files(["b", "a", "c"], 10, 42) == ["a", "b", "c"]
    assert sample_files(["b", "a", "c"], 3, 42) == ["a", "b", "c"]


# ---- ingest ----

def test_ingest_resizes_and_records_slug(tmp_path):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "a.png", (3000, 1000))
    out = ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert out == [root / "images" / "kaggle_2d" / "a.png"]
    with Image.open(out[0]) as im:
        assert max(im.size) == 2000 and im.format == "PNG"
    assert read_meta(root, "kaggle_2d") == {"slug": SLUG, "license": "CC0-1.0", "files": 1}


def test_ingest_small_image_is_byte_identical(tmp_path):
    src, root = tmp_path / "src", tmp_path / "root"
    original = make_image(src / "a.jpg", (400, 300), "JPEG")
    (out,) = ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert out.read_bytes() == original.read_bytes()


def test_ingest_large_jpeg_keeps_format_and_name(tmp_path):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "wide.JPG", (2500, 2500), "JPEG")
    (out,) = ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert out.name == "wide.JPG"
    with Image.open(out) as im:
        assert im.format == "JPEG" and im.size == (2000, 2000)


def test_ingest_skips_non_images(tmp_path):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "a.png")
    make_image(src / "b.TIF", fmt="TIFF")
    (src / "notes.txt").write_text("x")
    (src / "labels.csv").write_text("a,b")
    ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert image_files(root, "kaggle_2d") == ["a.png", "b.TIF"]
    assert read_meta(root, "kaggle_2d")["files"] == 2


def test_ingest_keeps_subfolders(tmp_path):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "x" / "a.png", (10, 10))
    make_image(src / "y" / "z" / "a.png", (20, 20))
    out = ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert image_files(root, "kaggle_2d") == ["x/a.png", "y/z/a.png"]
    assert out == sorted(out)


def test_ingest_samples_airbag(tmp_path, monkeypatch):
    src, root = tmp_path / "src", tmp_path / "root"
    for i in range(10):
        make_image(src / f"{i:02d}.png", (10, 10))
    monkeypatch.setattr(kaggle_sets, "AIRBAG_SAMPLE", 3)
    out = ingest(src, "kaggle_airbag", "someone/airbag-cad", root, "CC-BY-4.0")
    assert len(out) == 3 == len(image_files(root, "kaggle_airbag"))
    assert read_meta(root, "kaggle_airbag") == {"slug": "someone/airbag-cad", "license": "CC-BY-4.0", "files": 3}


def test_ingest_skips_undecodable_image(tmp_path, caplog):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "good.png")
    (src / "bad.png").write_bytes(b"not an image")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        out = ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert [p.name for p in out] == ["good.png"]
    assert any("bad.png" in r.getMessage() for r in caplog.records)
    assert list((root / "images" / "kaggle_2d").glob("*.tmp")) == []
    assert read_meta(root, "kaggle_2d")["files"] == 1


def test_ingest_second_call_rewrites_nothing(tmp_path):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "a.png")
    make_image(src / "b.png", (3000, 100))
    first = ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    watched = first + [root / "meta" / "kaggle_2d.json"]
    mtimes = {p: p.stat().st_mtime_ns for p in watched}
    assert ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0") == first
    assert {p: p.stat().st_mtime_ns for p in watched} == mtimes


def test_ingest_refuses_different_slug(tmp_path):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "a.png")
    ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    make_image(src / "b.png")
    with pytest.raises(ValueError, match=r"other/set.*someone/two|someone/two.*other/set"):
        ingest(src, "kaggle_2d", "other/set", root, "CC0-1.0")
    assert image_files(root, "kaggle_2d") == ["a.png"]
    assert read_meta(root, "kaggle_2d")["slug"] == SLUG


@pytest.mark.parametrize("bad", ["", "noslash", "a/b/c", "../x/y", "a/..", "a/b c", "a/b\n", "-a/b", "/a/b"])
def test_ingest_rejects_bad_slug(tmp_path, bad):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "a.png")
    with pytest.raises(ValueError, match="slug"):
        ingest(src, "kaggle_2d", bad, root, "CC0-1.0")
    assert not root.exists()


def test_ingest_rejects_unknown_source(tmp_path):
    with pytest.raises(ValueError, match="kaggle_other"):
        ingest(tmp_path, "kaggle_other", SLUG, tmp_path / "root", "CC0-1.0")


@pytest.mark.parametrize("name,fmt", [("fake.png", "GIF"), ("fake.jpg", "PPM")])
def test_ingest_skips_disallowed_format_whatever_the_suffix(tmp_path, caplog, name, fmt):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / name, fmt=fmt)
    make_image(src / "real.png")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        out = ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert [p.name for p in out] == ["real.png"]
    assert any(name in r.getMessage() for r in caplog.records)


def test_ingest_accepts_bmp_and_misnamed_allowed_format(tmp_path):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "a.bmp", fmt="BMP")
    make_image(src / "jpeg_named.png", fmt="JPEG")
    ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert image_files(root, "kaggle_2d") == ["a.bmp", "jpeg_named.png"]


def test_ingest_records_given_license_name(tmp_path):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "a.png")
    ingest(src, "kaggle_2d", SLUG, root, "verified-name")
    assert read_meta(root, "kaggle_2d")["license"] == "verified-name"


@pytest.mark.parametrize("mode", ["1", "P"])
def test_ingest_downsizing_keeps_thin_lines_in_bilevel_and_palette(tmp_path, mode):
    src, root = tmp_path / "src", tmp_path / "root"
    src.mkdir()
    big = Image.new("L", (6000, 300), 255)
    xs = [37 * k + 5 for k in range(160)]
    for x in xs:
        big.paste(0, (x, 0, x + 1, 300))
    big.convert(mode, dither=Image.Dither.NONE).save(src / "a.png", format="PNG")
    (out,) = ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    with Image.open(out) as im:
        assert im.size == (2000, 100)
        gray = im.convert("L")
    lost = [x for x in xs if min(gray.getpixel((c, 50)) for c in range(max(0, x // 3 - 1), min(2000, x // 3 + 2))) > 220]
    assert lost == []


def test_ingest_skips_image_that_cannot_be_reencoded(tmp_path, monkeypatch, caplog):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "big.png", (3000, 100))
    make_image(src / "small.png")

    def broken_save(self, *a, **k):
        raise ValueError("encoder broke")

    monkeypatch.setattr(Image.Image, "save", broken_save)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        out = ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert [p.name for p in out] == ["small.png"]
    assert any("big.png" in r.getMessage() and "ValueError" in r.getMessage() for r in caplog.records)
    assert read_meta(root, "kaggle_2d")["files"] == 1


def test_ingest_disk_write_error_stops_the_run(tmp_path, monkeypatch):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "a.png")

    def full(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(kaggle_sets.shutil, "copyfile", full)
    with pytest.raises(OSError, match="No space"):
        ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")


def test_ingest_writes_slug_marker_before_copying(tmp_path, monkeypatch):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "a.png")
    make_image(src / "b.png")
    seen = []

    def crash(src_file, dest):
        seen.append(read_meta(root, "kaggle_2d"))
        raise KeyboardInterrupt

    monkeypatch.setattr(kaggle_sets, "_store_image", crash)
    with pytest.raises(KeyboardInterrupt):
        ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert seen == [{"slug": SLUG, "license": "CC0-1.0", "files": 0}]
    assert read_meta(root, "kaggle_2d")["slug"] == SLUG


def test_ingest_refuses_unreadable_meta(tmp_path):
    src, root = tmp_path / "src", tmp_path / "root"
    make_image(src / "a.png")
    (root / "meta").mkdir(parents=True)
    (root / "meta" / "kaggle_2d.json").write_text("{torn", encoding="utf-8")
    with pytest.raises(ValueError, match="kaggle_2d.json"):
        ingest(src, "kaggle_2d", SLUG, root, "CC0-1.0")
    assert not (root / "images").exists()


# ---- main ----

def patch_kaggle(monkeypatch, licenses, calls):
    def fetch(slug):
        calls.append(("fetch", slug))
        return {"licenses": licenses}

    def download(slug, dest):
        calls.append(("download", slug, dest))
        make_image(dest / "sub" / "a.png", (30, 30))
        (dest / "readme.txt").write_text("x")

    monkeypatch.setattr(kaggle_sets, "_fetch_metadata", fetch)
    monkeypatch.setattr(kaggle_sets, "_download", download)


def test_main_license_mismatch_downloads_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path / "root"))
    calls: list = []
    patch_kaggle(monkeypatch, [{"name": "CC-BY-NC-SA-4.0"}], calls)
    assert main(["--source", "kaggle_2d", "--slug", SLUG]) == 1
    captured = capsys.readouterr()
    assert SLUG in captured.out + captured.err and "CC-BY-NC-SA-4.0" in captured.out + captured.err
    assert [c[0] for c in calls] == ["fetch"]
    assert not (tmp_path / "root").exists()


def test_main_success_downloads_then_ingests(tmp_path, monkeypatch, capsys):
    root = tmp_path / "root"
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    calls: list = []
    patch_kaggle(monkeypatch, [{"name": "CC0-1.0"}], calls)
    assert main(["--source", "kaggle_2d", "--slug", SLUG]) == 0
    raw = root / "raw" / "kaggle" / "kaggle_2d" / SLUG.replace("/", "__")
    assert calls == [("fetch", SLUG), ("download", SLUG, raw)]
    assert image_files(root, "kaggle_2d") == ["sub/a.png"]
    assert read_meta(root, "kaggle_2d") == {"slug": SLUG, "license": "CC0-1.0", "files": 1}
    assert "1" in capsys.readouterr().out


def test_main_auth_failure_returns_2_with_message(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path / "root"))
    called: list = []

    def fetch(slug):
        raise SystemExit(1)  # what kaggle's authenticate() does when no credentials are configured

    monkeypatch.setattr(kaggle_sets, "_fetch_metadata", fetch)
    monkeypatch.setattr(kaggle_sets, "_download", lambda *a: called.append(a))
    assert main(["--source", "kaggle_2d", "--slug", SLUG]) == 2
    err = capsys.readouterr().err
    assert "Kaggle" in err and "인증" in err and "Traceback" not in err
    assert called == [] and not (tmp_path / "root").exists()


def test_main_rejects_bad_slug_and_source_before_any_call(tmp_path, monkeypatch):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path / "root"))
    calls: list = []
    patch_kaggle(monkeypatch, [{"name": "CC0-1.0"}], calls)
    for argv in (["--source", "kaggle_2d", "--slug", "../x/y"], ["--source", "other", "--slug", SLUG],
                 ["--source", "kaggle_2d"], ["--slug", SLUG]):
        with pytest.raises(SystemExit) as e:
            main(argv)
        assert e.value.code == 2
    assert calls == []


def patch_per_slug(monkeypatch, calls, fail_download=None):
    """Each slug unpacks its own file, named after the dataset, so a mix-up is visible."""
    monkeypatch.setattr(kaggle_sets, "_fetch_metadata", lambda slug: calls.append(("fetch", slug)) or {"licenses": [{"name": "CC0-1.0"}]})

    def download(slug, dest):
        calls.append(("download", slug))
        make_image(dest / f"{slug.split('/')[1]}_1.png", (30, 30))
        if slug == fail_download:
            raise KeyboardInterrupt  # the run dies after the archive was unpacked, before ingest

    monkeypatch.setattr(kaggle_sets, "_download", download)


def test_main_refuses_other_slug_before_download_and_keeps_attribution(tmp_path, monkeypatch, capsys):
    root = tmp_path / "root"
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    calls: list = []
    patch_per_slug(monkeypatch, calls)
    assert main(["--source", "kaggle_2d", "--slug", "owner/first"]) == 0
    calls.clear()
    assert main(["--source", "kaggle_2d", "--slug", "other/second"]) == 1
    err = capsys.readouterr().err
    assert "owner/first" in err and "other/second" in err and "Traceback" not in err
    assert calls == []
    assert main(["--source", "kaggle_2d", "--slug", "owner/first"]) == 0
    assert image_files(root, "kaggle_2d") == ["first_1.png"]
    assert read_meta(root, "kaggle_2d") == {"slug": "owner/first", "license": "CC0-1.0", "files": 1}


def test_main_run_that_died_before_meta_does_not_leak_into_other_slug(tmp_path, monkeypatch):
    root = tmp_path / "root"
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    calls: list = []
    patch_per_slug(monkeypatch, calls, fail_download="owner/first")
    with pytest.raises(KeyboardInterrupt):
        main(["--source", "kaggle_2d", "--slug", "owner/first"])
    assert not (root / "meta" / "kaggle_2d.json").exists()
    assert main(["--source", "kaggle_2d", "--slug", "other/second"]) == 0
    assert image_files(root, "kaggle_2d") == ["second_1.png"]
    assert read_meta(root, "kaggle_2d")["slug"] == "other/second"


def test_main_run_that_died_while_copying_refuses_other_slug_and_resumes(tmp_path, monkeypatch):
    root = tmp_path / "root"
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    calls: list = []
    patch_per_slug(monkeypatch, calls)
    real_store = kaggle_sets._store_image

    def crash(*a):
        raise KeyboardInterrupt

    monkeypatch.setattr(kaggle_sets, "_store_image", crash)
    with pytest.raises(KeyboardInterrupt):
        main(["--source", "kaggle_2d", "--slug", "owner/first"])
    monkeypatch.setattr(kaggle_sets, "_store_image", real_store)
    calls.clear()
    assert main(["--source", "kaggle_2d", "--slug", "other/second"]) == 1
    assert calls == []
    assert main(["--source", "kaggle_2d", "--slug", "owner/first"]) == 0
    assert image_files(root, "kaggle_2d") == ["first_1.png"]
    assert read_meta(root, "kaggle_2d") == {"slug": "owner/first", "license": "CC0-1.0", "files": 1}


def test_main_refuses_unreadable_meta_before_any_call(tmp_path, monkeypatch, capsys):
    root = tmp_path / "root"
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    (root / "meta").mkdir(parents=True)
    (root / "meta" / "kaggle_2d.json").write_text("{torn", encoding="utf-8")
    calls: list = []
    patch_per_slug(monkeypatch, calls)
    assert main(["--source", "kaggle_2d", "--slug", SLUG]) == 1
    err = capsys.readouterr().err
    assert "kaggle_2d.json" in err and "Traceback" not in err and len(err.strip().splitlines()) == 1
    assert calls == []


@pytest.mark.parametrize("failing", ["_fetch_metadata", "_download"])
def test_main_api_error_is_one_line_and_returns_1(tmp_path, monkeypatch, capsys, failing):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path / "root"))
    calls: list = []
    patch_per_slug(monkeypatch, calls)

    class ApiException(Exception):
        pass

    def boom(*a):
        raise ApiException("(403) Forbidden")

    monkeypatch.setattr(kaggle_sets, failing, boom)
    assert main(["--source", "kaggle_2d", "--slug", SLUG]) == 1
    err = capsys.readouterr().err
    assert len(err.strip().splitlines()) == 1
    assert "ApiException" in err and "403" in err and "Traceback" not in err
