import json

import pytest
from PIL import Image

from evalkit.det_prior import main, prior_predictions
from evalkit.detection import evaluate_detection, load_det_predictions
from evalkit.regions import RegionIndex
from tests.eval_fixtures import make_index, make_synth_index, write_region_file

_A = (10.0, 20.0, 40.0, 30.0)  # 100x100 이미지 기준


def _hand(tmp_path, specs, sizes, boxes):
    """specs: (split) 목록. 이미지마다 크기와 상자를 직접 정한다. 반환: (색인, 영역 색인, 경로 목록)."""
    index = make_index(tmp_path, [("synth", "shaft", s) for s in specs])
    paths = [r.path for r in index.rows]
    write_region_file(index.root, "synth", dict(zip(paths, sizes)), dict(zip(paths, boxes)))
    return index, RegionIndex.load(index.root), paths


def _norm(p, regions):
    w, h = regions.size(p.file_name)
    return tuple(round(v, 9) for v in (p.bbox[0] / w, p.bbox[1] / h, p.bbox[2] / w, p.bbox[3] / h))


def test_prior_same_boxes_for_every_image(tmp_path):
    index, regions, paths = _hand(tmp_path, ["train", "test", "test"], [(100, 100)] * 3,
                                  [[("title_block", _A), ("parts_table", (0, 0, 10, 10))], [], []])
    preds = prior_predictions(index, regions, "synth", "synth")
    by_file = {f: [(p.category, p.bbox, p.score) for p in preds if p.file_name == f] for f in paths[1:]}
    assert by_file[paths[1]] == by_file[paths[2]] and len(by_file[paths[1]]) == 2


def test_prior_scales_to_each_image(tmp_path):
    index, regions, paths = _hand(tmp_path, ["train", "test", "test"], [(100, 100), (200, 100), (50, 400)],
                                  [[("title_block", _A)], [], []])
    preds = prior_predictions(index, regions, "synth", "synth")
    assert {p.file_name: p.bbox for p in preds} == {paths[1]: (20.0, 20.0, 80.0, 30.0), paths[2]: (5.0, 80.0, 20.0, 120.0)}
    assert {_norm(p, regions) for p in preds} == {(0.1, 0.2, 0.4, 0.3)}


def test_prior_scores_follow_density(tmp_path):
    far = (80.0, 80.0, 10.0, 10.0)
    index, regions, _ = _hand(tmp_path, ["train", "test"], [(100, 100)] * 2, [[("title_block", _A)] * 9 + [("title_block", far)], []])
    preds = prior_predictions(index, regions, "synth", "synth")
    dense = [p.score for p in preds if p.bbox == _A]
    lone = [p.score for p in preds if p.bbox == far]
    assert len(dense) == 1 and len(lone) == 1  # 같은 자리 9개는 한 상자로 합쳐진다
    assert dense[0] > lone[0]
    assert all(0.0 <= p.score <= 1.0 for p in preds)


def test_prior_uses_only_train_split(tmp_path):
    other = (60.0, 60.0, 20.0, 20.0)
    index, regions, _ = _hand(tmp_path, ["train", "val", "test"], [(100, 100)] * 3,
                              [[("title_block", _A)], [("title_block", other)], [("title_block", (70, 5, 25, 25))]])
    assert {p.bbox for p in prior_predictions(index, regions, "synth", "synth")} == {_A}


def test_prior_is_perfect_on_fixed_layout(tmp_path):
    index = make_synth_index(tmp_path, [("shaft", "train")] * 3 + [("shaft", "test")] * 3, px_long_side=300)
    regions = RegionIndex.load(index.root)
    preds = prior_predictions(index, regions, "synth", "synth")
    run = evaluate_detection(index, "synth", regions, preds, name="p", model="m", config={}, notes="",
                             date="2026-12-05", n_boot=20)
    assert run.summary["ap50_title_block"][0] == 1.0


def test_prior_does_not_open_images(tmp_path, monkeypatch):
    index, regions, _ = _hand(tmp_path, ["train", "test"], [(100, 100)] * 2, [[("title_block", _A)], []])

    def boom(*a, **k):
        raise AssertionError("이미지를 열면 안 됨")

    monkeypatch.setattr(Image, "open", boom)
    assert len(prior_predictions(index, regions, "synth", "synth")) == 1


def test_prior_caps_per_class_deterministically(tmp_path):
    boxes = [("title_block", (i * 30.0, 0.0, 10.0, 10.0)) for i in range(30)]
    index, regions, _ = _hand(tmp_path, ["train", "test"], [(1000, 100)] * 2, [boxes, []])
    a = prior_predictions(index, regions, "synth", "synth", per_class=5)
    assert len(a) == 5 and a == prior_predictions(index, regions, "synth", "synth", per_class=5)
    assert a != prior_predictions(index, regions, "synth", "synth", per_class=5, seed=1)


def test_prior_merges_overlapping_boxes(tmp_path):
    b1, b2, b3, far = (0.0, 0.0, 10.0, 10.0), (1.0, 0.0, 10.0, 10.0), (2.0, 0.0, 10.0, 10.0), (50.0, 50.0, 10.0, 10.0)
    index, regions, _ = _hand(tmp_path, ["train", "test"], [(100, 100)] * 2,
                              [[("title_block", b) for b in (b1, b2, b3, far)], []])
    preds = prior_predictions(index, regions, "synth", "synth")
    assert sorted(p.bbox for p in preds) == sorted([b2, far])  # b2의 평균 IoU가 가장 높다


def test_prior_rejects_empty_inputs(tmp_path):
    index, regions, _ = _hand(tmp_path, ["train", "val"], [(100, 100)] * 2, [[("title_block", _A)], []])
    with pytest.raises(ValueError, match="test images"):
        prior_predictions(index, regions, "synth", "synth")
    index, regions, _ = _hand(tmp_path / "b", ["val", "test"], [(100, 100)] * 2, [[], [("title_block", _A)]])
    with pytest.raises(ValueError, match="train"):
        prior_predictions(index, regions, "synth", "synth")


def test_main_writes_loadable_file(tmp_path, monkeypatch, capsys):
    root = tmp_path / "data"
    index = make_synth_index(root, [("shaft", "train")] * 2 + [("shaft", "test")] * 2, px_long_side=300)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    out = tmp_path / "prior" / "p.json"
    args = ["--train-source", "synth", "--test-source", "synth", "--out", str(out)]
    assert main(args) == 0
    preds = load_det_predictions(out)
    assert {p.file_name for p in preds} == {r.path for r in index.select(source="synth", split="test")}
    before = out.read_bytes()
    assert main(args) == 1 and out.read_bytes() == before
    assert main(args + ["--overwrite"]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))[0].keys() == {"file_name", "category", "bbox", "score"}


def test_main_reports_empty_split(tmp_path, monkeypatch, capsys):
    root = tmp_path / "data"
    make_synth_index(root, [("shaft", "train")] * 2, px_long_side=300)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    out = tmp_path / "p.json"
    assert main(["--train-source", "synth", "--test-source", "synth", "--out", str(out)]) == 1
    assert "test images" in capsys.readouterr().err and not out.exists()
