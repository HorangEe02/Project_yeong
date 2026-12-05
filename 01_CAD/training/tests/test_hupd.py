import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest

from cadset.sources import hupd
from cadset.sources.hupd import BASE_FILES, EXTRA_FILE, REVISION, extract, fetch, main, read_tar
from cadset.taxonomy import IPC_SUBCLASSES

ABSTRACT = "a" * 50


def make_tar(path: Path, members: list[tuple[str, bytes]]) -> Path:
    """이름이 '/'로 끝나는 멤버는 디렉터리로 넣는다."""
    with tarfile.open(path, "w:gz") as tf:
        for name, data in members:
            info = tarfile.TarInfo(name)
            if name.endswith("/"):
                info.type = tarfile.DIRTYPE
                tf.addfile(info)
            else:
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
    return path


def doc(app="1", ipc="F16K3102", title="Valve", abstract=ABSTRACT, **extra) -> bytes:
    d = {"application_number": app, "main_ipcr_label": ipc, "title": title, "abstract": abstract,
         "filing_date": "20180101"}
    d.update(extra)
    return json.dumps(d).encode()


def lines(root: Path) -> list[dict]:
    text = (root / hupd.META_REL).read_text(encoding="utf-8")
    return [json.loads(ln) for ln in text.splitlines()]


def source(root: Path) -> dict:
    return json.loads((root / hupd.SOURCE_REL).read_text(encoding="utf-8"))


def one_tar(tmp_path: Path, members, name="2018.tar.gz") -> Path:
    return make_tar(tmp_path / name, members)


def test_read_tar_yields_json_members_only(tmp_path, monkeypatch):
    monkeypatch.setattr(hupd, "MAX_MEMBER_BYTES", 10)
    tar = one_tar(tmp_path, [("d/", b""), ("a.txt", b"x"), ("big.json", b"x" * 11), ("x/1.json", b"{}")])
    assert list(read_tar(tar)) == [("x/1.json", b"{}")]


def test_extract_keeps_only_listed_subclasses(tmp_path):
    tar = one_tar(tmp_path, [("1.json", doc("1")), ("2.json", doc("2", ipc="G06F1730")), ("3.json", doc("3", ipc=""))])
    stats = extract(tmp_path, [tar])
    assert [r["doc_id"] for r in lines(tmp_path)] == ["hupd:1"]
    assert stats["skipped"]["other_ipc"] == 2


def test_extract_skips_empty_title_or_short_abstract(tmp_path):
    tar = one_tar(tmp_path, [
        ("1.json", doc("1", title="  ")),
        ("2.json", doc("2", abstract="a" * 49)),
        ("3.json", doc("3", abstract="a" * 50)),
    ])
    stats = extract(tmp_path, [tar])
    assert [r["doc_id"] for r in lines(tmp_path)] == ["hupd:3"]
    assert stats["skipped"]["no_text"] == 2


def test_extract_normalizes_whitespace(tmp_path):
    tar = one_tar(tmp_path, [("1.json", doc("1", title="A \n  B", abstract="x\n\n  y " + "z" * 50))])
    extract(tmp_path, [tar])
    rec = lines(tmp_path)[0]
    assert rec["title"] == "A B"
    assert rec["abstract"] == "x y " + "z" * 50


def test_extract_dedupes_first_wins(tmp_path):
    t1 = one_tar(tmp_path, [("1.json", doc("1", title="first"))], "a.tar.gz")
    t2 = one_tar(tmp_path, [("1.json", doc("1", title="second"))], "b.tar.gz")
    stats = extract(tmp_path, [t1, t2])
    recs = lines(tmp_path)
    assert [(r["title"], r["file"]) for r in recs] == [("first", "a.tar.gz")]
    assert stats["skipped"]["duplicate"] == 1


def test_extract_duplicate_after_rejected_first(tmp_path):
    t1 = one_tar(tmp_path, [("1.json", doc("1", abstract="a" * 49))], "a.tar.gz")
    t2 = one_tar(tmp_path, [("1.json", doc("1", title="second"))], "b.tar.gz")
    stats = extract(tmp_path, [t1, t2])
    assert [(r["title"], r["file"]) for r in lines(tmp_path)] == [("second", "b.tar.gz")]
    assert stats["skipped"]["duplicate"] == 0
    assert stats["skipped"]["no_text"] == 1


def test_extract_accepts_integer_application_number(tmp_path):
    tar = one_tar(tmp_path, [("1.json", doc(15000001))])
    extract(tmp_path, [tar])
    assert lines(tmp_path)[0]["doc_id"] == "hupd:15000001"


def test_extract_non_string_fields(tmp_path):
    tar = one_tar(tmp_path, [("1.json", doc("1", title=None)), ("2.json", doc("2", ipc=None))])
    stats = extract(tmp_path, [tar])
    assert stats["skipped"]["no_text"] == 1
    assert stats["skipped"]["other_ipc"] == 1


def test_extract_counts_members_read_tar_drops(tmp_path, monkeypatch):
    monkeypatch.setattr(hupd, "MAX_MEMBER_BYTES", 10)
    tar = one_tar(tmp_path, [("d/", b""), ("a.txt", b"x"), ("big.json", b"x" * 11)])
    stats = extract(tmp_path, [tar])
    assert stats["skipped"]["not_json_file"] == 1
    assert stats["skipped"]["oversize"] == 1


def test_extract_cap_is_hash_ordered(tmp_path):
    apps = [str(n) for n in range(5)]
    tar = one_tar(tmp_path, [(f"{a}.json", doc(a)) for a in apps])
    stats = extract(tmp_path, [tar], max_per_subclass=2)
    want = sorted(apps, key=lambda a: hashlib.sha256(a.encode()).hexdigest())[:2]
    assert [r["doc_id"] for r in lines(tmp_path)] == sorted(f"hupd:{a}" for a in want)
    assert stats["seen"]["F16K"] == 5
    assert stats["kept"]["F16K"] == 2


def test_extract_is_independent_of_member_order(tmp_path):
    members = [(f"{n}.json", doc(str(n))) for n in range(8)]
    r1, r2 = tmp_path / "r1", tmp_path / "r2"
    extract(r1, [one_tar(tmp_path, members, "x.tar.gz")], max_per_subclass=3)
    extract(r2, [one_tar(tmp_path, members[::-1], "x.tar.gz")], max_per_subclass=3)
    assert (r1 / hupd.META_REL).read_bytes() == (r2 / hupd.META_REL).read_bytes()


def test_extract_output_sorted_and_schema(tmp_path):
    tar = one_tar(tmp_path, [("1.json", doc("30")), ("2.json", doc("4")), ("3.json", doc("200"))])
    extract(tmp_path, [tar])
    recs = lines(tmp_path)
    ids = [r["doc_id"] for r in recs]
    assert ids == sorted(ids)
    for r in recs:
        assert set(r) == {"doc_id", "title", "abstract", "ipc", "filing_date", "file"}
        assert r["doc_id"].startswith("hupd:")


def test_source_json_counts_and_sha256(tmp_path):
    tar = one_tar(tmp_path, [("1.json", doc("1"))])
    stats = extract(tmp_path, [tar])
    src = source(tmp_path)
    assert src == stats
    raw = tar.read_bytes()
    assert src["files"]["2018.tar.gz"] == {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    assert set(src["seen"]) == set(IPC_SUBCLASSES) == set(src["kept"])
    assert src["license"] == "CC-BY-SA-4.0"
    assert src["revision"] == REVISION
    assert set(src["skipped"]) == {"bad_json", "oversize", "not_json_file", "other_ipc", "no_text", "duplicate"}


def test_bad_members_are_counted_not_fatal(tmp_path):
    tar = one_tar(tmp_path, [
        ("1.json", b"{not json"),
        ("2.json", b"[1, 2]"),
        ("3.json", json.dumps({"title": "x"}).encode()),
    ])
    stats = extract(tmp_path, [tar])
    assert stats["skipped"]["bad_json"] == 3


def test_extract_writes_nothing_outside_meta(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    tar = one_tar(tmp_path, [("../evil.json", doc("1")), ("/abs.json", doc("2"))])
    extract(root, [tar])
    assert not (tmp_path / "evil.json").exists()
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()) == [
        "meta/hupd.jsonl", "meta/hupd.source.json"]


def test_extract_replaces_atomically(tmp_path):
    meta = tmp_path / hupd.META_REL
    meta.parent.mkdir(parents=True)
    meta.write_text("old\n", encoding="utf-8")
    extract(tmp_path, [one_tar(tmp_path, [("1.json", doc("1"))])])
    assert lines(tmp_path)[0]["doc_id"] == "hupd:1"
    assert not list(meta.parent.glob("*.tmp"))


def fake_download(calls):
    def fake(**kwargs):
        calls.append(kwargs)
        return str(kwargs["local_dir"] / kwargs["filename"])
    return fake


def test_fetch_uses_pinned_revision_and_no_token(tmp_path, monkeypatch):
    import huggingface_hub
    calls: list[dict] = []
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", fake_download(calls))
    paths = fetch(tmp_path, ("data/2018.tar.gz",))
    assert len(calls) == 1
    kw = calls[0]
    assert kw["repo_id"] == "HUPD/hupd" and kw["repo_type"] == "dataset"
    assert kw["revision"] == REVISION and kw["filename"] == "data/2018.tar.gz"
    assert kw["local_dir"] == tmp_path / "raw" / "hupd"
    assert "token" not in kw
    assert paths == [tmp_path / "raw" / "hupd" / "data" / "2018.tar.gz"]


def test_main_extract_without_tar_returns_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path))
    assert main(["--extract"]) == 2
    assert "no tar under raw/hupd/data (run --fetch first)" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [[], ["--with-2017"]])
def test_main_without_flags_is_usage_error(argv, tmp_path, monkeypatch):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path))
    with pytest.raises(SystemExit) as e:
        main(argv)
    assert e.value.code == 2


def test_main_fetch_with_2017_adds_extra_file(tmp_path, monkeypatch):
    import huggingface_hub
    calls: list[dict] = []
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", fake_download(calls))
    assert main(["--fetch", "--with-2017"]) == 0
    assert [c["filename"] for c in calls] == [*BASE_FILES, EXTRA_FILE]


def test_main_extract_prints_under_minimum(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path))
    data = tmp_path / "raw" / "hupd" / "data"
    data.mkdir(parents=True)
    make_tar(data / "2018.tar.gz", [("1.json", doc("1", ipc="B60D1")), ("2.json", doc("2", ipc="B60D2"))])
    assert main(["--extract"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert "B60D vehicle_coupling 본 2 남김 2" in out
    assert out[-1].startswith("합계 2건, 30건 미만:")
    assert "B60D(2)" in out[-1]
