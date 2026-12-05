import hashlib
import json

import pytest

from cadset.taxonomy import SYNTH_FAMILIES
from evalkit.detection import (IOU_THRESHOLDS, Box, average_precision, average_precision_50, compare_detections,
                               detection_map, evaluate_detection, iou_xywh, load_det_predictions, main,
                               operating_point)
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


def _setup_many(tmp_path, n=8, split="test"):
    index = make_synth_index(tmp_path, [(SYNTH_FAMILIES[i % len(SYNTH_FAMILIES)], split) for i in range(n)])
    return index, RegionIndex.load(index.root)


def _write_preds(path, boxes):
    path.write_text(json.dumps([{"file_name": b.file_name, "category": b.category, "bbox": list(b.bbox),
                                 "score": b.score} for b in boxes]), encoding="utf-8")


def test_iou_thresholds_are_coco():
    assert IOU_THRESHOLDS == (0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95)


def test_average_precision_at_stricter_iou():
    gt, preds = [_gt("a")], [_pr("a", 0.9, bbox=(0, 0, 7.8, 10))]  # IoU 0.78
    assert average_precision(gt, preds, "title_block", iou=0.75) == 1.0
    assert average_precision(gt, preds, "title_block", iou=0.85) == 0.0


def test_average_precision_50_unchanged():
    gt = [_gt("a", bbox=(0, 0, 10, 10)), _gt("a", bbox=(100, 0, 10, 10))]
    preds = [_pr("a", 0.9, bbox=(0, 0, 10, 10)), _pr("a", 0.8, bbox=(300, 0, 10, 10)), _pr("a", 0.7, bbox=(100, 0, 6, 10))]
    assert average_precision_50(gt, preds, "title_block") == average_precision(gt, preds, "title_block", iou=0.5)
    assert average_precision(gt, preds, "title_block") == average_precision_50(gt, preds, "title_block")


def _shifted_preds(index, regions):
    # 경로 오름차순 첫 두 이미지는 정답 그대로, 셋째는 폭의 40%만큼 오른쪽으로 민 상자, 넷째는 없음
    paths = sorted(r.path for r in index.select(source="synth", split="test"))
    return ([Box(p, n, b, 0.9) for p in paths[:2] for n, b in regions.boxes(p)]
            + [Box(paths[2], n, (b[0] + 0.4 * b[2], b[1], b[2], b[3]), 0.8) for n, b in regions.boxes(paths[2])])


def test_map50_interval_is_pinned(tmp_path):
    # 값은 mAP50-95를 더하기 전의 코드로 뽑았다. 재추출 난수 소비 순서가 바뀌면 구간이 달라진다.
    index = make_synth_index(tmp_path / "a", [(f, "test") for f in SYNTH_FAMILIES[:4]])
    regions = RegionIndex.load(index.root)
    summary = _run(index, regions, _shifted_preds(index, regions), n_boot=200).summary
    assert summary["map50"] == pytest.approx([0.6666666666666666, 0.0, 1.0], abs=1e-9)
    assert summary["ap50_title_block"] == pytest.approx([0.5, 0.0, 1.0], abs=1e-9)
    # 구간이 양 끝에 붙지 않는 입력
    index, regions = _setup_many(tmp_path / "b")
    boxes = [Box(r.path, n, b, 0.9 - 0.01 * i) for i, r in enumerate(index.select(source="synth", split="test"))
             for n, b in regions.boxes(r.path)]
    summary = _run(index, regions, boxes[::2], n_boot=200).summary
    assert summary["map50"] == pytest.approx([0.4583333333333333, 0.3333333333333333, 0.5833333333333334], abs=1e-9)
    assert summary["ap50_title_block"] == pytest.approx([0.625, 0.25, 0.8781250000000007], abs=1e-9)
    assert summary["ap50_parts_table"] == pytest.approx([0.25, 0.0, 0.7624999999999957], abs=1e-9)


def test_summary_has_map_and_per_class(tmp_path):
    index, regions = _setup(tmp_path)
    summary = _run(index, regions, _perfect(index, regions)).summary
    assert list(summary)[:2] == ["map", "map50"]
    for c in regions.class_names():
        assert f"ap_{c}" in summary and f"ap50_{c}" in summary
    assert list(summary) == (["map", "map50"] + [f"ap_{c}" for c in regions.class_names()]
                             + [f"ap50_{c}" for c in regions.class_names()])


def test_map_is_mean_over_thresholds(tmp_path):
    index, regions = _setup(tmp_path)
    loose = [Box(r.path, n, (b[0], b[1], b[2] * 0.82, b[3]), 1.0)
             for r in index.select(source="synth", split="test") for n, b in regions.boxes(r.path)]
    summary = _run(index, regions, loose).summary
    assert summary["map50"] == [1.0, 1.0, 1.0]
    assert summary["map"][0] == pytest.approx(0.7)


def test_detection_map_matches_summary_points(tmp_path):
    index, regions = _setup(tmp_path)
    preds = _perfect(index, regions)[::2]
    got = detection_map(index, "synth", regions, preds, split="test")
    summary = _run(index, regions, preds).summary
    assert list(got) == list(summary)
    assert got == {k: v[0] for k, v in summary.items()}


def test_detection_map_val_split(tmp_path):
    index, regions = _setup(tmp_path, [("shaft", "test"), ("shaft", "val"), ("shaft", "val")])
    preds = _perfect(index, regions, split="val")
    assert detection_map(index, "synth", regions, preds, split="val")["map"] == 1.0
    with pytest.raises(ValueError, match="invalid predictions"):
        detection_map(index, "synth", regions, preds, split="test")


def test_by_label_in_config(tmp_path):
    index, regions = _setup(tmp_path, [(SYNTH_FAMILIES[0], "test"), (SYNTH_FAMILIES[1], "test"), (SYNTH_FAMILIES[1], "test")])
    by_label = _run(index, regions, _perfect(index, regions)).config["by_label"]
    assert set(by_label) == {SYNTH_FAMILIES[0], SYNTH_FAMILIES[1]}
    assert by_label[SYNTH_FAMILIES[0]] == {"n": 1, "map": 1.0, "map50": 1.0}
    assert by_label[SYNTH_FAMILIES[1]]["n"] == 2


def test_by_label_absent_for_single_label(tmp_path):
    index, regions = _setup(tmp_path)
    assert "by_label" not in _run(index, regions, _perfect(index, regions)).config


def test_compare_identical_is_zero(tmp_path):
    index, regions = _setup_many(tmp_path)
    preds = _perfect(index, regions)[::2]
    diff = compare_detections(index, "synth", regions, preds, preds, n_boot=20)
    assert diff and all(v == [0.0, 0.0, 0.0] for v in diff.values())
    assert list(diff)[:2] == ["map", "map50"] and "ap_title_block" in diff


def test_compare_sign_and_pairing(tmp_path):
    index, regions = _setup_many(tmp_path)
    a = _perfect(index, regions)
    paths = sorted({b.file_name for b in a})
    b = [x for x in a if x.file_name in paths[:4]]
    d, lo, hi = compare_detections(index, "synth", regions, a, b, n_boot=200)["map"]
    assert d > 0 and lo > 0 and lo <= d <= hi
    assert compare_detections(index, "synth", regions, b, a, n_boot=200)["map"] == pytest.approx([-d, -hi, -lo])


def test_compare_against_empty_equals_own_interval(tmp_path):
    index, regions = _setup_many(tmp_path)
    a = _perfect(index, regions)[::2]
    got = compare_detections(index, "synth", regions, a, [], n_boot=50)["map"]
    assert got == pytest.approx(_run(index, regions, a, n_boot=50).summary["map"])


def test_compare_both_zero_passes_margin(tmp_path):
    index, regions = _setup(tmp_path)
    d, lo, hi = compare_detections(index, "synth", regions, [], [], n_boot=20)["map"]
    assert [d, lo, hi] == [0.0, 0.0, 0.0] and lo > -0.02


def test_compare_rejects_bad_predictions(tmp_path):
    index, regions = _setup(tmp_path)
    good = _perfect(index, regions)
    bad = good + [Box(good[0].file_name, "nonsense", _UNIT, 0.5)]
    with pytest.raises(ValueError, match="invalid predictions"):
        compare_detections(index, "synth", regions, good, bad, n_boot=5)
    with pytest.raises(ValueError, match="invalid predictions"):
        compare_detections(index, "synth", regions, bad, good, n_boot=5)


def _two_gt(tmp_path):
    index, real = _setup(tmp_path, [("shaft", "test")])
    p = index.select(source="synth", split="test")[0].path
    regions = RegionIndex({p: real.size(p)}, {p: [("title_block", _UNIT), ("title_block", (100.0, 0.0, 10.0, 10.0))]},
                          real.class_names())
    return index, regions, p


def _op(tmp_path, scored, **kw):
    index, regions, p = _two_gt(tmp_path)
    boxes = {"hit1": _UNIT, "hit2": (100.0, 0.0, 10.0, 10.0), "miss": (300.0, 0.0, 10.0, 10.0)}
    preds = [Box(p, "title_block", boxes[k], s) for k, s in scored]
    return operating_point(index, "synth", regions, preds, split="test", **kw)


def test_operating_point_best_threshold(tmp_path):
    got = _op(tmp_path, [("hit1", 0.9), ("miss", 0.6), ("hit2", 0.4)])
    assert got == pytest.approx({"threshold": 0.4, "f1": 0.8, "precision": 2 / 3, "recall": 1.0, "n_images": 1})


def test_operating_point_tie_prefers_higher_threshold(tmp_path):
    # 0.9에서 F1 2/3(TP 1, 예측 1), 0.6에서도 2/3(TP 2, 예측 4)
    got = _op(tmp_path, [("hit1", 0.9), ("miss", 0.8), ("miss", 0.7), ("hit2", 0.6)])
    assert got["threshold"] == 0.9 and got["f1"] == pytest.approx(2 / 3)


def test_operating_point_at_given_threshold(tmp_path):
    got = _op(tmp_path, [("hit1", 0.9), ("miss", 0.6), ("hit2", 0.4)], threshold=0.9)
    assert got["threshold"] == 0.9 and got["precision"] == 1.0 and got["recall"] == 0.5


def test_operating_point_counts_predictions_of_classes_without_gt(tmp_path):
    index, regions, p = _two_gt(tmp_path)  # 정답은 title_block 2개뿐
    preds = [Box(p, "title_block", _UNIT, 0.9), Box(p, "title_block", (100.0, 0.0, 10.0, 10.0), 0.8),
             Box(p, "parts_table", _UNIT, 0.95)]
    got = operating_point(index, "synth", regions, preds, split="test")
    assert got["threshold"] == 0.8 and got["precision"] == pytest.approx(2 / 3) and got["f1"] == pytest.approx(0.8)


def test_operating_point_no_predictions(tmp_path):
    assert _op(tmp_path, []) == {"threshold": 1.0, "f1": 0.0, "precision": 0.0, "recall": 0.0, "n_images": 1}


def _cli(tmp_path, monkeypatch, n=3):
    root = tmp_path / "data"
    index, regions = _setup(root, [("shaft", "test")] * n + [("shaft", "val")])
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))

    def no_record(*a, **k):
        raise AssertionError("기록을 남기면 안 된다")

    monkeypatch.setattr("evalkit.detection.save_run", no_record)
    pred = tmp_path / "pred.json"
    _write_preds(pred, _perfect(index, regions))
    return index, regions, pred


def test_main_records_predictions_sha256(tmp_path, monkeypatch, capsys):
    root = tmp_path / "data"
    index, regions = _setup(root)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    pred = tmp_path / "pred.json"
    _write_preds(pred, _perfect(index, regions))
    runs = tmp_path / "runs"
    assert main(["--pred", str(pred), "--source", "synth", "--name", "d1", "--model", "m", "--runs-dir", str(runs)]) == 0
    assert "d1: synth mAP 1.000 mAP50 1.000 (n=3)" in capsys.readouterr().out
    assert load_run(runs / "d1.json").config["predictions_sha256"] == hashlib.sha256(pred.read_bytes()).hexdigest()


def test_main_compare_prints_margin_verdict(tmp_path, monkeypatch, capsys):
    _, _, pred = _cli(tmp_path, monkeypatch)
    assert main(["--compare", str(pred), str(pred), "--source", "synth"]) == 0
    out = capsys.readouterr().out
    assert "map: +0.0000 [+0.0000, +0.0000]" in out
    assert out.splitlines()[-1] == "비열등성(map, 여유 0.0200): 하한 +0.0000 > -0.0200 → 통과"


def test_main_compare_reports_failure_and_bad_predictions(tmp_path, monkeypatch, capsys):
    _, _, pred = _cli(tmp_path, monkeypatch)
    empty = tmp_path / "empty.json"
    empty.write_text("[]", encoding="utf-8")
    assert main(["--compare", str(pred), str(empty), "--source", "synth", "--margin", "0.05"]) == 0
    assert capsys.readouterr().out.splitlines()[-1].startswith("비열등성(map, 여유 0.0500): 하한 +1.0000 > -0.0500 → 통과")
    assert main(["--compare", str(empty), str(pred), "--source", "synth"]) == 0
    assert capsys.readouterr().out.splitlines()[-1].endswith("→ 통과 못 함")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{"file_name": "nope.png", "category": "title_block", "bbox": [0, 0, 1, 1], "score": 0.5}]),
                   encoding="utf-8")
    assert main(["--compare", str(pred), str(bad), "--source", "synth"]) == 1
    assert "invalid predictions" in capsys.readouterr().err


def test_main_point_prints_map_and_threshold(tmp_path, monkeypatch, capsys):
    _, _, pred = _cli(tmp_path, monkeypatch)
    assert main(["--pred", str(pred), "--source", "synth", "--point"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "map 1.0000" and lines[1] == "map50 1.0000"
    assert lines[-1] == "best_threshold 1.0 f1 1.0000 precision 1.0000 recall 1.0000 n_images 3"
    assert main(["--pred", str(pred), "--source", "synth", "--point", "--at-threshold", "0.5"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "threshold 0.5 f1 1.0000 precision 1.0000 recall 1.0000 n_images 3"


@pytest.mark.parametrize("argv", [
    ["--pred", "p.json", "--source", "synth"],
    ["--pred", "p.json", "--source", "synth", "--name", "n"],
    ["--compare", "a.json", "b.json", "--source", "synth", "--name", "n"],
    ["--compare", "a.json", "b.json", "--source", "synth", "--point"],
    ["--compare", "a.json", "b.json", "--source", "synth", "--pred", "p.json"],
    ["--pred", "p.json", "--source", "synth", "--name", "n", "--model", "m", "--point"],
    ["--pred", "p.json", "--source", "synth", "--name", "n", "--model", "m", "--margin", "0.1"],
    ["--pred", "p.json", "--source", "synth", "--at-threshold", "0.5"],
])
def test_main_rejects_mixed_or_incomplete_modes(argv):
    with pytest.raises(SystemExit) as e:
        main(argv)
    assert e.value.code == 2


def test_main_without_compare_requires_name_and_model():
    with pytest.raises(SystemExit) as e:
        main(["--pred", "p.json", "--source", "synth"])
    assert e.value.code == 2


def test_main_compare_with_name_is_usage_error():
    with pytest.raises(SystemExit) as e:
        main(["--compare", "a.json", "b.json", "--source", "synth", "--name", "n"])
    assert e.value.code == 2
