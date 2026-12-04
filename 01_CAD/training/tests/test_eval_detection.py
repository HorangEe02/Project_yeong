import json

import pytest

from evalkit.detection import Box, average_precision_50, evaluate_detection, iou_xywh, load_det_predictions, main
from evalkit.regions import RegionIndex
from evalkit.runs import load_run
from tests.eval_fixtures import make_synth_index

_UNIT = (0.0, 0.0, 10.0, 10.0)


def _gt(file, cat="title_block", bbox=_UNIT):
    return Box(file, cat, bbox)


def _pr(file, score, cat="title_block", bbox=_UNIT):
    return Box(file, cat, bbox, score)


def _setup(tmp_path, specs=(("shaft", "test"), ("shaft", "test"), ("shaft", "test"), ("shaft", "train"))):
    index = make_synth_index(tmp_path, list(specs), px_long_side=300)
    regions = RegionIndex.load(index.root)
    return index, regions


def _perfect(index, regions, split="test"):
    return [Box(r.path, n, b, 1.0) for r in index.select(source="synth", split=split) for n, b in regions.boxes(r.path)]


def _run(index, regions, preds, **kw):
    return evaluate_detection(index, "synth", regions, preds, name="d", model="m", config={}, notes="",
                              date="2026-12-04", **{"n_boot": 20, **kw})


def test_iou():
    assert iou_xywh(_UNIT, _UNIT) == 1.0
    assert iou_xywh(_UNIT, (20, 20, 5, 5)) == 0.0
    assert iou_xywh(_UNIT, (5, 0, 10, 10)) == pytest.approx(1 / 3)


def test_exact_match():
    assert average_precision_50([_gt("a")], [_pr("a", 0.9)], "title_block") == 1.0


def test_iou_threshold_is_inclusive():
    # (0,0,10,10)와 (0,0,5,10): 교집합 50, 합집합 100 -> 정확히 0.5
    assert average_precision_50([_gt("a")], [_pr("a", 0.9, bbox=(0, 0, 5, 10))], "title_block") == 1.0
    # (0,0,4.9,10): 49/100 = 0.49
    assert average_precision_50([_gt("a")], [_pr("a", 0.9, bbox=(0, 0, 4.9, 10))], "title_block") == 0.0


def test_precision_envelope():
    gt = [_gt("a", bbox=(0, 0, 10, 10)), _gt("a", bbox=(100, 0, 10, 10))]
    preds = [_pr("a", 0.9, bbox=(0, 0, 10, 10)), _pr("a", 0.8, bbox=(300, 0, 10, 10)), _pr("a", 0.7, bbox=(100, 0, 10, 10))]
    assert average_precision_50(gt, preds, "title_block") == pytest.approx(0.5 + 0.5 * 2 / 3)


def test_duplicate_detection_is_fp():
    assert average_precision_50([_gt("a")], [_pr("a", 0.9), _pr("a", 0.8)], "title_block") == 1.0
    # 중복이 앞서면 둘째가 TP가 되지 않는다: 점수가 높은 쪽이 먼저 짝지어진다
    assert average_precision_50([_gt("a")], [_pr("a", 0.8, bbox=(30, 0, 10, 10)), _pr("a", 0.9)], "title_block") == 1.0


def test_matching_is_per_image_and_class():
    assert average_precision_50([_gt("a")], [_pr("b", 0.9)], "title_block") == 0.0
    assert average_precision_50([_gt("a")], [_pr("a", 0.9, cat="parts_table")], "title_block") == 0.0
    assert average_precision_50([_gt("a"), _gt("b", "parts_table")], [_pr("a", 0.9)], "title_block") == 1.0


def test_missing_predictions_lower_recall():
    gt = [_gt("a"), _gt("b")]
    assert average_precision_50(gt, [_pr("a", 0.9)], "title_block") == 0.5


def test_class_without_gt_is_none_and_excluded(tmp_path):
    assert average_precision_50([_gt("a")], [_pr("a", 0.9, cat="parts_table")], "parts_table") is None
    index, real = _setup(tmp_path)
    regions = RegionIndex({r.path: real.size(r.path) for r in index.select(source="synth")},
                          {r.path: real.boxes(r.path) for r in index.select(source="synth")},
                          real.class_names() + ("ghost",))
    run = _run(index, regions, _perfect(index, regions))
    assert run.config["classes_without_gt"] == ["ghost"]
    assert "ap50_ghost" not in run.summary
    assert run.summary["map50"] == [1.0, 1.0, 1.0]


def test_score_ties_are_deterministic():
    gt = [_gt("a")]
    for preds in ([_pr("b", 0.5), _pr("a", 0.5)], [_pr("a", 0.5), _pr("b", 0.5)]):
        assert average_precision_50(gt, preds, "title_block") == 1.0


def test_prediction_for_non_test_image_is_error(tmp_path):
    index, regions = _setup(tmp_path)
    train = index.select(source="synth", split="train")[0].path
    with pytest.raises(ValueError, match=r"unexpected 1 .*" + train.replace("\\", "/").split("/")[-1]):
        _run(index, regions, _perfect(index, regions) + [Box(train, "title_block", _UNIT, 0.5)])


def test_unknown_class_and_bad_box_are_error(tmp_path):
    index, regions = _setup(tmp_path)
    p = index.select(source="synth", split="test")[0].path
    bad = [Box(p, "nonsense", _UNIT, 0.5), Box(p, "title_block", (0, 0, 0, 5), 0.5), Box(p, "title_block", _UNIT, 1.5)]
    with pytest.raises(ValueError) as e:
        _run(index, regions, bad)
    msg = str(e.value)
    assert "unknown class 1" in msg and "bad box 1" in msg and "bad score 1" in msg


def test_interval_brackets_point_estimate(tmp_path):
    index, regions = _setup(tmp_path)
    perfect = _perfect(index, regions)
    assert _run(index, regions, perfect).summary["map50"] == [1.0, 1.0, 1.0]
    mixed = perfect[::2]
    a = _run(index, regions, mixed, n_boot=200)
    value, lo, hi = a.summary["map50"]
    assert 0.0 < value < 1.0 and lo <= value <= hi
    assert _run(index, regions, mixed, n_boot=200).summary == a.summary
    assert hi > lo


def test_ground_truth_comes_from_region_file(tmp_path):
    index, regions = _setup(tmp_path)
    run = _run(index, regions, _perfect(index, regions))
    assert run.task == "detection" and run.summary["map50"] == [1.0, 1.0, 1.0]
    assert run.summary["ap50_title_block"][0] == 1.0
    assert run.ids == sorted(r.path for r in index.select(source="synth", split="test"))
    assert run.config["n_images"] == 3 and run.config["n_boot"] == 20 and run.per_item == {}


def test_load_det_predictions_names_file_and_entry(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps([{"file_name": "a", "category": "c", "bbox": [0, 0, 1, 1], "score": 0.5},
                             {"file_name": "a", "category": "c", "bbox": [0, 0, 1]}]), encoding="utf-8")
    with pytest.raises(ValueError, match=r"p\.json.*entry 1"):
        load_det_predictions(f)


def test_main_writes_run(tmp_path, monkeypatch, capsys):
    root = tmp_path / "data"
    index, regions = _setup(root)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    pred = tmp_path / "pred.json"
    pred.write_text(json.dumps([{"file_name": b.file_name, "category": b.category, "bbox": list(b.bbox), "score": b.score}
                                for b in _perfect(index, regions)]), encoding="utf-8")
    runs = tmp_path / "runs"
    assert main(["--pred", str(pred), "--source", "synth", "--name", "d1", "--model", "m", "--runs-dir", str(runs)]) == 0
    assert "mAP50 1.000" in capsys.readouterr().out
    rec = load_run(runs / "d1.json")
    assert rec.task == "detection" and rec.config["predictions"] == "pred.json" and rec.config["n_images"] == 3


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_non_finite_box_or_score_is_error(tmp_path, bad):
    index, regions = _setup(tmp_path)
    p = index.select(source="synth", split="test")[0].path
    preds = _perfect(index, regions) + [Box(p, "title_block", (0, 0, bad, 5), 0.5),
                                        Box(p, "title_block", (bad, 0, 5, 5), 0.5),
                                        Box(p, "title_block", _UNIT, bad)]
    with pytest.raises(ValueError) as e:
        _run(index, regions, preds)
    msg = str(e.value)
    assert "bad box 2" in msg and "bad score 1" in msg


def test_no_ground_truth_is_error(tmp_path):
    index, real = _setup(tmp_path)
    paths = [r.path for r in index.select(source="synth")]
    regions = RegionIndex({p: real.size(p) for p in paths}, {p: [] for p in paths}, real.class_names())
    with pytest.raises(ValueError, match="no ground-truth boxes"):
        _run(index, regions, [])
