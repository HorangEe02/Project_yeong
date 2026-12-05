import json

import pytest

from evalkit.classification import evaluate_classification, load_cls_predictions, main
from evalkit.runs import load_run, subset_digest
from tests.eval_fixtures import make_index


def _cats():
    from cadset.taxonomy import category_for
    return [category_for("uspto", x) for x in ("F16C", "F16H", "F16K")]  # 베어링, 기어, 밸브


def _setup(tmp_path, extra=()):
    specs = [("uspto", "F16C", "test"), ("uspto", "F16H", "test"), ("uspto", "F16K", "test"),
             ("uspto", "F16C", "test"), ("uspto", "F16C", "train")] + list(extra)
    return make_index(tmp_path, specs)


def _write(tmp_path, rows):
    p = tmp_path / "pred.jsonl"
    p.write_text("".join(json.dumps({"path": path, "top": top}) + "\n" for path, top in rows), encoding="utf-8")
    return p


def _tests(index, source="uspto"):
    return sorted(index.select(source=source, split="test", labeled=True), key=lambda r: r.path)


def _eval(index, p, source="uspto"):
    return evaluate_classification(index, source, load_cls_predictions(p), name="t", model="m", config={},
                                   notes="", date="2026-12-04")


def _rows(index, tops):
    return [(r.path, t) for r, t in zip(_tests(index), tops)]


def test_top1_top5(tmp_path):
    index = _setup(tmp_path)
    c, g, v = _cats()
    ts = _tests(index)
    assert [r.category for r in ts] == [c, c, g, v]  # path 오름차순
    tops = [[[c, 0.9]], [[g, 0.6], [c, 0.4]], [[g, 0.9], [c, 0.1]], [[c, 0.6], [g, 0.4]]]
    run = _eval(index, _write(tmp_path, _rows(index, tops)))
    assert run.per_item["top1"] == [1.0, 0.0, 1.0, 0.0]
    assert run.per_item["top5"] == [1.0, 1.0, 1.0, 0.0]
    assert run.summary["top1"][0] == 0.5 and run.summary["top5"][0] == 0.75
    assert run.task == "classification" and run.ids == [r.path for r in ts]


def _perfect(index):
    return _rows(index, [[[r.category, 0.9]] for r in _tests(index)])


def test_fewer_than_five_candidates(tmp_path):
    index = _setup(tmp_path)
    run = _eval(index, _write(tmp_path, _perfect(index)))
    assert run.summary["top5"][0] == 1.0 and run.config["n_test"] == 4 and run.config["n_categories"] == 3


def test_missing_and_extra_paths(tmp_path):
    index = _setup(tmp_path)
    rows = _perfect(index)[1:] + [("images/nope.png", [["bearing", 0.5]])]
    with pytest.raises(ValueError) as e:
        _eval(index, _write(tmp_path, rows))
    assert "missing 1" in str(e.value) and "unexpected 1" in str(e.value)


def test_train_row_in_predictions_is_error(tmp_path):
    index = _setup(tmp_path)
    train = index.select(source="uspto", split="train")[0]
    with pytest.raises(ValueError, match="unexpected 1"):
        _eval(index, _write(tmp_path, _perfect(index) + [(train.path, [[train.category, 0.5]])]))


def test_unknown_category_is_error(tmp_path):
    index = _setup(tmp_path)
    rows = _perfect(index)
    rows[0] = (rows[0][0], [["not_a_category", 0.9]])
    with pytest.raises(ValueError, match="unknown category 1"):
        _eval(index, _write(tmp_path, rows))


def test_duplicate_path_is_error(tmp_path):
    index = _setup(tmp_path)
    rows = _perfect(index)
    with pytest.raises(ValueError, match="duplicate 1"):
        _eval(index, _write(tmp_path, rows + [rows[0]]))


def test_unsorted_probabilities_is_error(tmp_path):
    index = _setup(tmp_path)
    rows = _perfect(index)
    rows[0] = (rows[0][0], [[rows[0][1][0][0], 0.2], [rows[0][1][0][0], 0.8]])
    with pytest.raises(ValueError, match="unsorted 1"):
        _eval(index, _write(tmp_path, rows))


def test_bad_candidate_count_is_error(tmp_path):
    index = _setup(tmp_path)
    rows = _perfect(index)
    rows[0] = (rows[0][0], [[rows[0][1][0][0], 0.9 - i * 0.1] for i in range(6)])
    with pytest.raises(ValueError, match="bad candidate count 1"):
        _eval(index, _write(tmp_path, rows))


def test_bad_line_names_line_number(tmp_path):
    p = tmp_path / "bad.jsonl"
    p.write_text('{"path": "a", "top": []}\nnot json\n', encoding="utf-8")
    with pytest.raises(ValueError, match="line 2"):
        load_cls_predictions(p)


def test_all_problems_reported_together(tmp_path):
    index = _setup(tmp_path)
    rows = _perfect(index)[1:] + [("images/nope.png", [["bearing", 0.5]])]
    rows[0] = (rows[0][0], [["not_a_category", 0.9]])
    with pytest.raises(ValueError) as e:
        _eval(index, _write(tmp_path, rows))
    msg = str(e.value)
    assert "missing 1" in msg and "unexpected 1" in msg and "unknown category 1" in msg


def test_per_source_only(tmp_path):
    index = _setup(tmp_path, extra=[("synth", "gear", "test")])
    base = _eval(index, _write(tmp_path, _perfect(index)))
    synth = _tests(index, "synth")
    mixed = _perfect(index) + [(r.path, [["bearing", 0.5]]) for r in synth]
    run = _eval(index, _write(tmp_path, mixed))
    assert run.per_item == base.per_item and run.config["n_test"] == 4 and run.ids == base.ids


def test_main_writes_run(tmp_path, monkeypatch, capsys):
    root = tmp_path / "data"
    index = _setup(root)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    pred = _write(tmp_path, _perfect(index))
    runs = tmp_path / "runs"
    assert main(["--pred", str(pred), "--source", "uspto", "--name", "c1", "--model", "m", "--runs-dir", str(runs)]) == 0
    assert "Top-1 1.000 Top-5 1.000" in capsys.readouterr().out
    rec = load_run(runs / "c1.json")
    assert rec.config["predictions"] == "pred.jsonl" and rec.config["n_test"] == 4


def _main_args(tmp_path, pred):
    return ["--pred", str(pred), "--source", "uspto", "--name", "c1", "--model", "m", "--runs-dir", str(tmp_path / "runs")]


def test_main_without_sidecar_config_has_no_predictor(tmp_path, monkeypatch):
    root = tmp_path / "data"
    index = _setup(root)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    assert main(_main_args(tmp_path, _write(tmp_path, _perfect(index)))) == 0
    assert set(load_run(tmp_path / "runs" / "c1.json").config) == {"predictions", "n_test", "n_categories"}


def test_main_puts_sidecar_in_config_predictor(tmp_path, monkeypatch):
    root = tmp_path / "data"
    index = _setup(root)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    pred = _write(tmp_path, _perfect(index))
    meta = {"embeddings": "e.npz", "method": "knn", "k": "10"}
    (tmp_path / "pred.jsonl.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    assert main(_main_args(tmp_path, pred)) == 0
    assert load_run(tmp_path / "runs" / "c1.json").config["predictor"] == meta


@pytest.mark.parametrize("bad", ['["a"]', '{"k": 10}'])
def test_main_rejects_sidecar_that_is_not_string_object(tmp_path, monkeypatch, bad):
    root = tmp_path / "data"
    index = _setup(root)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    pred = _write(tmp_path, _perfect(index))
    (tmp_path / "pred.jsonl.meta.json").write_text(bad, encoding="utf-8")
    with pytest.raises(ValueError, match="meta.json"):
        main(_main_args(tmp_path, pred))
    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 1.5, -0.1])
def test_bad_probability_is_error(tmp_path, bad):
    index = _setup(tmp_path)
    rows = _perfect(index)
    rows[0] = (rows[0][0], [[rows[0][1][0][0], bad]])
    rows[1] = (rows[1][0], [[rows[1][1][0][0], 0.9], [rows[1][1][0][0], bad]])
    with pytest.raises(ValueError, match="bad probability 2"):
        _eval(index, _write(tmp_path, rows))


def test_two_spellings_of_one_path_are_duplicate(tmp_path):
    index = _setup(tmp_path)
    rows = _perfect(index)
    with pytest.raises(ValueError, match="duplicate 1"):
        _eval(index, _write(tmp_path, rows + [(rows[0][0].replace("/", "\\"), rows[0][1])]))


def test_source_without_labeled_test_rows_is_error(tmp_path):
    index = _setup(tmp_path)
    with pytest.raises(ValueError, match="'synht'.*no labeled test rows"):
        _eval(index, _write(tmp_path, _perfect(index)), source="synht")


def test_digest_covers_all_labeled_rows_of_source(tmp_path):
    index = _setup(tmp_path, extra=[("uspto", "F16H", "val"), ("synth", "gear", "test")])
    run = _eval(index, _write(tmp_path, _perfect(index)))
    labeled = index.select(source="uspto", labeled=True)
    assert {r.split for r in labeled} == {"train", "val", "test"}
    assert run.subset_digest == subset_digest(labeled)
    assert run.subset_digest != subset_digest([r for r in labeled if r.split == "test"])
