import dataclasses
import json

import pytest

from cadset.manifest import ManifestRow
from evalkit.runs import (
    RUNS_DIR,
    RunRecord,
    compare_runs,
    load_run,
    main,
    results_table,
    save_run,
    subset_digest,
)


def _row(path: str, split: str = "test", category: str = "bolt") -> ManifestRow:
    return ManifestRow(
        path=path, source="uspto", source_id=path, source_url="", license="PD",
        raw_label="", category=category, split=split, group=path, dxf_path="",
    )


def _run(**kw) -> RunRecord:
    base = dict(
        name="r1", task="retrieval", source="uspto", model="m", config={"k": 5},
        subset_digest="a" * 64, ids=["q1", "q2", "q3"],
        per_item={"P@5": [0.2, 0.4, 0.6]}, summary={"P@5": [0.4, 0.2, 0.6]},
        notes="비고", date="2026-12-04",
    )
    base.update(kw)
    return RunRecord(**base)


def test_digest_ignores_row_order_and_changes_with_split():
    rows = [_row("a.png"), _row("b.png"), _row("c.png", split="val")]
    d = subset_digest(rows)
    assert subset_digest(list(reversed(rows))) == d
    assert subset_digest([rows[0], rows[1], _row("c.png", split="test")]) != d
    assert subset_digest([rows[0], rows[1], _row("c.png", split="val", category="nut")]) != d


def test_save_load_roundtrip(tmp_path):
    r = _run()
    p = save_run(r, tmp_path)
    assert p == tmp_path / "r1.json"
    assert load_run(p) == r
    assert json.loads(p.read_text(encoding="utf-8"))["notes"] == "비고"
    assert "비고" in p.read_text(encoding="utf-8")  # ensure_ascii=False


def test_save_refuses_overwrite(tmp_path):
    save_run(_run(), tmp_path)
    with pytest.raises(FileExistsError):
        save_run(_run(), tmp_path)
    save_run(_run(notes="x"), tmp_path, overwrite=True)
    assert load_run(tmp_path / "r1.json").notes == "x"


def test_save_creates_out_dir(tmp_path):
    p = save_run(_run(), tmp_path / "sub" / "runs")
    assert p.is_file()


@pytest.mark.parametrize("name", ["a b", "../x", "", "A"])
def test_bad_name_is_error(name):
    with pytest.raises(ValueError):
        _run(name=name)


def test_per_item_length_must_match_ids():
    with pytest.raises(ValueError):
        _run(per_item={"P@5": [0.1, 0.2]})


def test_compare_same_subset():
    a = _run(name="a", per_item={"P@5": [0.3, 0.5, 0.7]})
    b = _run(name="b")
    mean, lo, hi = compare_runs(a, b, "P@5")
    assert (mean, lo, hi) == pytest.approx((0.1, 0.1, 0.1))


def test_compare_refuses_different_digest():
    a, b = _run(name="a", subset_digest="1" * 64), _run(name="b", subset_digest="2" * 64)
    with pytest.raises(ValueError, match="11111111.*22222222"):
        compare_runs(a, b, "P@5")


@pytest.mark.parametrize("change", [{"ids": ["q1", "q2", "q4"]}, {"task": "text"}, {"source": "synth"}])
def test_compare_refuses_different_ids_task_or_source(change):
    with pytest.raises(ValueError):
        compare_runs(_run(name="a"), _run(name="b", **change), "P@5")


def test_compare_unknown_metric():
    with pytest.raises(ValueError):
        compare_runs(_run(name="a"), _run(name="b"), "nDCG@10")
    with pytest.raises(ValueError):
        compare_runs(_run(name="a"), _run(name="b", per_item={}), "P@5")


def test_results_table_has_one_line_per_run_sorted():
    runs = [
        _run(name="z", task="text", source="a"),
        _run(name="b", date="2026-12-05"),
        _run(name="a", date="2026-12-05"),
        _run(name="c", date="2026-12-01"),
    ]
    lines = results_table(runs).splitlines()
    assert len(lines) == 2 + 4  # 머리글 + 구분선 + 기록
    assert [ln.rsplit("|", 2)[-2].strip() for ln in lines[2:]] == ["c", "a", "b", "z"]
    assert "P@5 0.400 [0.200, 0.600]" in lines[2]
    assert "| 3 |" in lines[2]


def test_main_prints_table(tmp_path, capsys):
    save_run(_run(name="a"), tmp_path)
    save_run(_run(name="b"), tmp_path)
    (tmp_path / ".gitkeep").write_text("")
    assert main(["--dir", str(tmp_path)]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 2 + 2


def test_runrecord_is_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        _run().name = "x"


@pytest.mark.parametrize("change, err", [({"config": {"x": object()}}, TypeError),
                                         ({"summary": {"P@5": [float("nan"), 0.0, 1.0]}}, ValueError)])
def test_failed_save_writes_nothing(tmp_path, change, err):
    with pytest.raises(err):
        save_run(_run(**change), tmp_path)
    assert list(tmp_path.iterdir()) == []
    save_run(_run(), tmp_path)
    before = (tmp_path / "r1.json").read_bytes()
    with pytest.raises(err):
        save_run(_run(**change), tmp_path, overwrite=True)
    assert (tmp_path / "r1.json").read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["r1.json"]


def test_committed_records_resave_byte_identical(tmp_path):
    paths = sorted(RUNS_DIR.glob("*.json"))
    assert paths
    for p in paths:
        # 작업 사본은 git 설정에 따라 CRLF일 수 있다. 저장소에는 LF로 들어 있다
        assert save_run(load_run(p), tmp_path).read_bytes() == p.read_bytes().replace(b"\r\n", b"\n")


def test_compare_refuses_detection():
    a, b = _run(name="a", task="detection", per_item={}), _run(name="b", task="detection", per_item={})
    with pytest.raises(ValueError, match="detection has no paired comparison"):
        compare_runs(a, b, "map50")
