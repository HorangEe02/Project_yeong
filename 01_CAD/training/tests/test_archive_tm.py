import io
import json
import logging
from pathlib import Path

import httpx
import pytest
from PIL import Image

from cadset.sources import archive_tm
from cadset.sources.archive_tm import (
    MAX_ITEMS,
    MAX_PAGES_PER_ITEM,
    extract_pages,
    fetch_item,
    is_us_gov_item,
    main,
    pick_pdf,
    read_items,
)

LOGGER = "cadset.sources.archive_tm"


def make_pdf(pages: int, size=(60, 80)) -> bytes:
    """Pillow가 쓰는 PDF: 페이지 크기는 이미지 픽셀 수(pt)와 같다."""
    ims = [Image.new("L", size, 255) for _ in range(pages)]
    buf = io.BytesIO()
    ims[0].save(buf, format="PDF", save_all=True, append_images=ims[1:])
    return buf.getvalue()


def png_names(root: Path, identifier: str) -> list[str]:
    return sorted(p.name for p in (root / "images" / "archive_tm" / identifier).glob("*.png"))


def metadata_json(creator="United States. War Department", files=None) -> dict:
    files = files if files is not None else [{"name": "tm.pdf", "format": "Text PDF"}]
    return {"metadata": {"identifier": "tm9-1", "creator": creator}, "files": files}


def mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


# ---- is_us_gov_item ----

def test_is_us_gov_item_accepts_war_department():
    assert is_us_gov_item({"creator": "United States. War Department"}) is True


def test_is_us_gov_item_accepts_list_valued_creator():
    assert is_us_gov_item({"creator": ["John Smith", "U.S. Government Printing Office"]}) is True


def test_is_us_gov_item_rejects_private_uploader():
    assert is_us_gov_item({"creator": "John Smith"}) is False


@pytest.mark.parametrize("value", ["British Army", "Salvation Army", "Various Army Surplus Co.", "army"])
def test_is_us_gov_item_rejects_bare_army(value):
    assert is_us_gov_item({"creator": value}) is False


@pytest.mark.parametrize("value", [
    "United States. War Department", "United States. Department of the Army", "Dept. of Defense",
    "UNITED STATES ARMY", "U.S. Army Ordnance", "US Army",
])
def test_is_us_gov_item_accepts_listed_phrases(value):
    assert is_us_gov_item({"publisher": value}) is True


def test_is_us_gov_item_ignores_contributor_and_other_fields():
    # contributor names the scanning or donating library, not the author
    assert is_us_gov_item({"contributor": ["x", "Department of Defense"]}) is False
    assert is_us_gov_item({"creator": "John", "title": "War Department manual"}) is False
    assert is_us_gov_item({}) is False


# ---- pick_pdf ----

def test_pick_pdf_prefers_pdf_formats():
    files = [{"name": "a.txt", "format": "Text"}, {"name": "b.pdf", "format": "Image Container PDF"},
             {"name": "c.pdf", "format": "Text PDF"}]
    assert pick_pdf(files) == "b.pdf"


def test_pick_pdf_returns_none_without_pdf():
    assert pick_pdf([{"name": "a.txt", "format": "Text"}, {"name": "b.jpg"}]) is None


# ---- read_items ----

def test_read_items_ignores_comments_and_caps(tmp_path):
    p = tmp_path / "items.txt"
    p.write_text("# header\n\ntm9-1 # TM 9-1 | creator: War Department\n  tm9-2  \n", encoding="utf-8")
    assert read_items(p) == ["tm9-1", "tm9-2"]
    p.write_text("\n".join(f"tm{i}" for i in range(MAX_ITEMS + 1)), encoding="utf-8")
    with pytest.raises(ValueError, match=str(MAX_ITEMS)):
        read_items(p)
    p.write_text("\n".join(f"tm{i}" for i in range(MAX_ITEMS)), encoding="utf-8")
    assert len(read_items(p)) == MAX_ITEMS


def test_read_items_rejects_duplicates_and_bad_identifiers(tmp_path):
    p = tmp_path / "items.txt"
    p.write_text("tm9-1\ntm9-2 # x\ntm9-1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="tm9-1"):
        read_items(p)
    for bad in ("../evil", "a/b", "-x", ".hidden", "a b c", "id#x"):
        p.write_text(bad + "\n", encoding="utf-8")
        with pytest.raises(ValueError, match="identifier"):
            read_items(p)


# ---- fetch_item ----

def pdf_handler(requests, meta=None, pdf=b"%PDF-fake", status=200):
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.startswith("/metadata/"):
            return httpx.Response(200, json=meta if meta is not None else metadata_json())
        return httpx.Response(status, content=pdf)
    return handler


def test_fetch_downloads_via_part_file(tmp_path):
    requests: list[httpx.Request] = []
    meta = metadata_json(files=[{"name": "TM 9-1 (a).pdf", "format": "Text PDF"}])
    with mock_client(pdf_handler(requests, meta)) as c:
        out = fetch_item("tm9-1", tmp_path, c)
    assert out == tmp_path / "raw" / "archive_tm" / "tm9-1.pdf"
    assert out.read_bytes() == b"%PDF-fake"
    assert list(out.parent.glob("*.part")) == []
    assert [str(r.url) for r in requests] == ["https://archive.org/metadata/tm9-1",
                                              "https://archive.org/download/tm9-1/TM%209-1%20%28a%29.pdf"]


def test_fetch_refuses_non_gov_item(tmp_path):
    requests: list[httpx.Request] = []
    with mock_client(pdf_handler(requests, metadata_json(creator="John Smith"))) as c:
        assert fetch_item("tm9-1", tmp_path, c) is None
    assert [r.url.path for r in requests] == ["/metadata/tm9-1"]
    assert not (tmp_path / "raw").exists()


def test_fetch_warns_and_returns_none_without_pdf(tmp_path, caplog):
    requests: list[httpx.Request] = []
    meta = metadata_json(files=[{"name": "a.txt", "format": "Text"}])
    with caplog.at_level(logging.WARNING, logger=LOGGER), mock_client(pdf_handler(requests, meta)) as c:
        assert fetch_item("tm9-1", tmp_path, c) is None
    assert len(requests) == 1 and any("tm9-1" in r.getMessage() for r in caplog.records)


def test_fetch_skips_existing_pdf(tmp_path):
    existing = tmp_path / "raw" / "archive_tm" / "tm9-1.pdf"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"old")
    requests: list[httpx.Request] = []
    with mock_client(pdf_handler(requests)) as c:
        assert fetch_item("tm9-1", tmp_path, c) == existing
    assert requests == [] and existing.read_bytes() == b"old"


def test_fetch_cleans_part_file_on_http_error(tmp_path, caplog):
    requests: list[httpx.Request] = []
    with caplog.at_level(logging.WARNING, logger=LOGGER), mock_client(pdf_handler(requests, status=500)) as c:
        assert fetch_item("tm9-1", tmp_path, c) is None
    raw = tmp_path / "raw" / "archive_tm"
    assert not (raw / "tm9-1.pdf").exists() and list(raw.glob("*")) == []
    assert any("tm9-1" in r.getMessage() and "500" in r.getMessage() for r in caplog.records)


def test_fetch_cleans_part_file_when_body_breaks_midway(tmp_path, caplog):
    def broken_body():
        yield b"%PDF-half"
        raise httpx.ReadError("connection lost")

    def handler(request):
        if request.url.path.startswith("/metadata/"):
            return httpx.Response(200, json=metadata_json())
        return httpx.Response(200, content=broken_body())

    with caplog.at_level(logging.WARNING, logger=LOGGER), mock_client(handler) as c:
        assert fetch_item("tm9-1", tmp_path, c) is None
    assert list((tmp_path / "raw" / "archive_tm").glob("*")) == []
    assert any("tm9-1" in r.getMessage() for r in caplog.records)


def test_fetch_returns_none_on_metadata_error(tmp_path, caplog):
    def handler(request):
        raise httpx.ConnectError("no route")

    with caplog.at_level(logging.WARNING, logger=LOGGER), mock_client(handler) as c:
        assert fetch_item("tm9-1", tmp_path, c) is None
    assert any("tm9-1" in r.getMessage() for r in caplog.records)


def test_fetch_follows_redirect_on_download(tmp_path):
    seen: list[str] = []

    def handler(request):
        seen.append(str(request.url))
        if request.url.path.startswith("/metadata/"):
            return httpx.Response(200, json=metadata_json())
        if request.url.host == "archive.org":
            return httpx.Response(302, headers={"Location": "https://ia800000.us.archive.org/1/items/tm9-1/tm.pdf"})
        return httpx.Response(200, content=b"%PDF-node")

    with mock_client(handler) as c:  # this client does not follow redirects by itself
        out = fetch_item("tm9-1", tmp_path, c)
    assert out is not None and out.read_bytes() == b"%PDF-node"
    assert seen[-1].startswith("https://ia800000.us.archive.org/")


@pytest.mark.parametrize("bad", ["../evil", "a/b", "", ".x", "a b"])
def test_fetch_and_extract_reject_bad_identifier(tmp_path, bad):
    def handler(request):
        raise AssertionError("no request expected")

    with mock_client(handler) as c, pytest.raises(ValueError, match="identifier"):
        fetch_item(bad, tmp_path, c)
    with pytest.raises(ValueError, match="identifier"):
        extract_pages(tmp_path / "x.pdf", bad, tmp_path)


# ---- extract_pages ----

def test_extract_pages_caps_and_names(tmp_path):
    pdf = tmp_path / "big.pdf"
    pdf.write_bytes(make_pdf(250))
    out = extract_pages(pdf, "tm9-1", tmp_path)
    assert len(out) == MAX_PAGES_PER_ITEM == 200
    pages = [i * 250 // 200 + 1 for i in range(200)]
    assert [p.name for p in out] == [f"tm9-1_p{n:04d}.png" for n in pages]
    assert png_names(tmp_path, "tm9-1") == sorted(p.name for p in out)
    for p in (out[0], out[-1]):
        with Image.open(p) as im:
            assert im.mode == "L" and max(im.size) <= 2000


def test_extract_pages_long_side_at_most_2000(tmp_path):
    pdf = tmp_path / "wide.pdf"
    pdf.write_bytes(make_pdf(1, size=(3001, 1499)))
    (png,) = extract_pages(pdf, "tm9-1", tmp_path)
    with Image.open(png) as im:
        assert im.mode == "L" and max(im.size) <= 2000 and im.size[0] >= 1999


def test_extract_pages_skips_failing_page(tmp_path, monkeypatch, caplog):
    pdf = tmp_path / "t.pdf"
    pdf.write_bytes(make_pdf(4))
    real = archive_tm._render_page
    calls = []

    def flaky(page):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("bad page")
        return real(page)

    monkeypatch.setattr(archive_tm, "_render_page", flaky)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        out = extract_pages(pdf, "tm9-1", tmp_path)
    assert [p.name for p in out] == ["tm9-1_p0001.png", "tm9-1_p0003.png", "tm9-1_p0004.png"]
    assert not list((tmp_path / "images" / "archive_tm" / "tm9-1").glob("*.tmp"))
    assert any("tm9-1" in r.getMessage() and "2" in r.getMessage() for r in caplog.records)


def test_extract_pages_is_idempotent(tmp_path, monkeypatch):
    pdf = tmp_path / "t.pdf"
    pdf.write_bytes(make_pdf(3))
    first = extract_pages(pdf, "tm9-1", tmp_path)
    mtimes = {p: p.stat().st_mtime_ns for p in first}

    def never(page):
        raise AssertionError("must not render again")

    monkeypatch.setattr(archive_tm, "_render_page", never)
    second = extract_pages(pdf, "tm9-1", tmp_path)
    assert second == first and len(png_names(tmp_path, "tm9-1")) == 3
    assert {p: p.stat().st_mtime_ns for p in second} == mtimes


def test_extract_pages_returns_empty_for_non_pdf(tmp_path, caplog):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"this is not a pdf")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        assert extract_pages(bad, "tm9-1", tmp_path) == []
    assert any("tm9-1" in r.getMessage() for r in caplog.records)


# ---- main ----

def test_main_collects_items_and_reports(tmp_path, monkeypatch, capsys):
    """items 파일은 모듈 상수 ITEMS_PATH를 바꾸고, 네트워크는 httpx.Client를 MockTransport 클라이언트로 바꿔 막는다."""
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path / "root"))
    items = tmp_path / "items.txt"
    items.write_text("tm9-1 # good\ntm9-2 # private\n", encoding="utf-8")
    monkeypatch.setattr(archive_tm, "ITEMS_PATH", items)
    pdf = make_pdf(3)
    clients: list[httpx.Client] = []

    def handler(request):
        if request.url.path == "/metadata/tm9-1":
            return httpx.Response(200, json=metadata_json())
        if request.url.path == "/metadata/tm9-2":
            return httpx.Response(200, json=metadata_json(creator="John Smith"))
        assert request.url.path == "/download/tm9-1/tm.pdf"
        return httpx.Response(200, content=pdf)

    real_client = httpx.Client

    def fake_client(**kwargs):
        c = real_client(transport=httpx.MockTransport(handler), **kwargs)
        clients.append(c)
        return c

    monkeypatch.setattr(archive_tm.httpx, "Client", fake_client)
    assert main([]) == 1  # tm9-2 produced nothing
    lines = capsys.readouterr().out.splitlines()
    assert lines[:3] == ["tm9-1: 3", "tm9-2: 0", "합계: 3"]
    assert len(png_names(tmp_path / "root", "tm9-1")) == 3
    assert len(clients) == 1 and clients[0].headers["User-Agent"] == "cadset-collector/0.1"
    assert clients[0].follow_redirects is True
    items.write_text("tm9-1\n", encoding="utf-8")
    assert main([]) == 0


# ---- final fix wave ----

def test_fetch_refuses_body_that_is_not_a_pdf(tmp_path, caplog):
    requests: list[httpx.Request] = []
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        with mock_client(pdf_handler(requests, pdf=b"<html>rate limited</html>")) as c:
            assert fetch_item("tm9-1", tmp_path, c) is None
    folder = tmp_path / "raw" / "archive_tm"
    assert list(folder.iterdir()) == []
    assert any("tm9-1" in r.getMessage() for r in caplog.records)


def test_extract_disk_error_while_saving_stops_the_run(tmp_path, monkeypatch):
    pdf = tmp_path / "tm.pdf"
    pdf.write_bytes(make_pdf(2))

    def full(self, *a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Image.Image, "save", full)
    with pytest.raises(OSError, match="No space"):
        extract_pages(pdf, "tm9-1", tmp_path)
    assert list((tmp_path / "images" / "archive_tm" / "tm9-1").iterdir()) == []
