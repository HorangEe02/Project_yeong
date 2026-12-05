import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from cadset.synth.generate import REGION_CLASSES
from evalkit.detection import evaluate_detection, load_det_predictions
from evalkit.onnx_detect import (annotate, detect, load_detector, main, predict_source, preprocess_image,
                                 to_detections)
from evalkit.regions import RegionIndex
from tests.eval_fixtures import make_layout_index, tiny_dfine_for_export

ROOT = Path(__file__).resolve().parents[1]
SRC = "synth_layout"
SPECS = [(SRC, "br_grid", "test"), (SRC, "bl_grid", "test"), (SRC, "tr_grid", "val"), (SRC, "br_compact", "val")]


@pytest.fixture(scope="module")
def onnx_model(tmp_path_factory):
    from evalkit.candidates.detr_export import export

    root = tmp_path_factory.mktemp("onnx")
    tiny_dfine_for_export().save_pretrained(root / "best")
    export(root / "best", root / "out")
    return root / "best", root / "out" / "detector.onnx"


@pytest.fixture(scope="module")
def det(onnx_model):
    return load_detector(onnx_model[1])


@pytest.fixture(scope="module")
def layout(tmp_path_factory):
    index = make_layout_index(tmp_path_factory.mktemp("layout"), SPECS)
    return index, RegionIndex.load(index.root)


def noise_image(w, h, seed=0):
    return Image.fromarray(np.random.default_rng(seed).integers(0, 256, (h, w, 3), dtype=np.uint8), "RGB")


def assert_same_detections(got, want):
    """순위(목록 위치)에 기대지 않는다: want의 항목마다 got에 같은 클래스, 점수 차 1e-3, 상자 차 0.5px 안의 짝이 있다."""
    assert len(got) == len(want)
    for w in want:
        assert any(g["category"] == w["category"] and abs(g["score"] - w["score"]) <= 1e-3
                   and np.abs(np.subtract(g["bbox"], w["bbox"])).max() <= 0.5 for g in got), w


def test_import_does_not_load_torch():
    code = "import sys, evalkit.onnx_detect; print(sorted(m for m in ('torch', 'transformers') if m in sys.modules))"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def test_preprocess_shape_dtype_range():
    img = Image.fromarray(np.random.default_rng(0).integers(0, 256, (60, 100, 3), dtype=np.uint8), "RGB")
    x = preprocess_image(img)
    assert x.shape == (3, 640, 640) and x.dtype == np.float32
    assert x.min() >= 0 and x.max() <= 1


def test_preprocess_channel_order():
    x = preprocess_image(Image.new("RGB", (50, 30), (255, 0, 0)))
    assert np.all(x[0] == 1.0) and np.all(x[1] == 0.0) and np.all(x[2] == 0.0)


def test_preprocess_handles_gray_and_rgba():
    gray = preprocess_image(Image.new("L", (20, 10), 128))
    assert gray.shape == (3, 640, 640) and np.allclose(gray, 128 / 255)
    assert np.all(preprocess_image(Image.new("RGBA", (20, 10), (0, 0, 0, 0))) == 1.0)
    # 실제 세트는 불투명 RGBA(열화 전)와 RGB(열화 뒤)가 섞여 있다
    rgba = Image.fromarray(np.random.default_rng(1).integers(0, 256, (30, 40, 4), dtype=np.uint8), "RGBA")
    rgba.putalpha(255)
    assert np.array_equal(preprocess_image(rgba), preprocess_image(rgba.convert("RGB")))


def test_preprocess_unsupported_mode_is_error():
    with pytest.raises(ValueError, match="I;16"):
        preprocess_image(Image.new("I;16", (4, 4)))


def test_to_detections_clips_and_converts():
    d = to_detections(np.array([0]), np.array([[-10, 5, 50, 30]]), np.array([0.9]), (40, 20), REGION_CLASSES)
    assert d == [{"category": "title_block", "bbox": [0.0, 5.0, 40.0, 15.0], "score": pytest.approx(0.9)}]


def test_to_detections_drops_empty_and_low():
    boxes = np.array([[50, 0, 60, 10], [0, 0, 10, 10], [1, 1, 5, 5]])
    d = to_detections(np.array([0, 1, 2]), boxes, np.array([0.9, 0.0005, 0.5]), (40, 20), REGION_CLASSES)
    assert [x["category"] for x in d] == ["parts_table"]


def test_to_detections_max_det_and_order():
    rng = np.random.default_rng(0)
    scores = rng.uniform(0.01, 1, 150)
    d = to_detections(np.zeros(150, dtype=np.int64), np.tile([[1, 1, 5, 5]], (150, 1)), scores, (40, 20), REGION_CLASSES)
    got = [x["score"] for x in d]
    assert len(got) == 100 and got == sorted(got, reverse=True) and got[0] == pytest.approx(scores.max())


def test_to_detections_label_is_class_index():
    d = to_detections(np.array([2, 0]), np.array([[1, 1, 5, 5], [1, 1, 5, 5]]), np.array([0.9, 0.8]), (40, 20),
                      REGION_CLASSES)
    assert [x["category"] for x in d] == ["parts_table", "title_block"]


def test_load_detector_reads_sidecar(det):
    assert det.classes == REGION_CLASSES and det.input_size == 640


def test_sidecar_missing_is_error(onnx_model, tmp_path):
    shutil.copy(onnx_model[1], tmp_path / "detector.onnx")
    with pytest.raises(FileNotFoundError):
        load_detector(tmp_path / "detector.onnx")


def test_sidecar_sha_mismatch_is_error(onnx_model, tmp_path):
    shutil.copy(onnx_model[1], tmp_path / "detector.onnx")
    shutil.copy(onnx_model[1].with_name("detector.json"), tmp_path / "detector.json")
    with open(tmp_path / "detector.onnx", "ab") as f:
        f.write(b"\0")
    with pytest.raises(ValueError):
        load_detector(tmp_path / "detector.onnx")


def test_detect_boxes_are_xywh_inside_image(det):
    images = [noise_image(300, 200, 1), noise_image(120, 400, 2)]
    results = detect(det, images)
    assert len(results) == 2 and all(results)
    for img, dets in zip(images, results):
        w, h = img.size
        for d in dets:
            x, y, bw, bh = d["bbox"]
            assert 0 <= x and 0 <= y and x + bw <= w and y + bh <= h and bw > 0 and bh > 0
            assert d["category"] in REGION_CLASSES


def test_detect_matches_torch_decode(onnx_model, det):
    import torch
    from transformers import AutoModelForObjectDetection

    from evalkit.candidates.detr_finetune import decode

    model = AutoModelForObjectDetection.from_pretrained(onnx_model[0]).eval()
    img = noise_image(2000, 1414, 3)
    with torch.no_grad():
        out = model(pixel_values=torch.from_numpy(preprocess_image(img))[None])
        labels, boxes, scores = (t.numpy() for t in decode(out.logits, out.pred_boxes, torch.tensor([img.size])))
    want = to_detections(labels[0], boxes[0], scores[0], img.size, REGION_CLASSES)
    assert want
    assert_same_detections(detect(det, [img])[0], want)


def test_detect_min_score_and_max_det(det):
    images = [noise_image(300, 200, 4), noise_image(200, 300, 5)]
    assert all(d["score"] >= 0.5 for dets in detect(det, images, min_score=0.5) for d in dets)
    assert all(len(dets) <= 3 for dets in detect(det, images, max_det=3))
    assert max(len(dets) for dets in detect(det, images)) > 3


def test_mixed_image_sizes_in_one_batch(det):
    a, b = noise_image(2000, 1414, 6), noise_image(1414, 2000, 7)
    together = detect(det, [a, b])
    assert_same_detections(together[0], detect(det, [a])[0])
    assert_same_detections(together[1], detect(det, [b])[0])
    assert detect(det, []) == []


def test_predict_source_format_roundtrips(layout, det, tmp_path):
    index, _ = layout
    preds = predict_source(index, SRC, det, batch_size=1)
    assert all(list(p) == ["file_name", "category", "bbox", "score"] for p in preds)
    path = tmp_path / "preds.json"
    path.write_text(json.dumps(preds), encoding="utf-8")
    boxes = load_det_predictions(path)
    assert len(boxes) == len(preds)
    assert {b.file_name for b in boxes} == {r.path for r in index.rows if r.split == "test"}


def test_predictions_feed_evaluate_detection(layout, det, tmp_path):
    index, regions = layout
    path = tmp_path / "preds.json"
    path.write_text(json.dumps(predict_source(index, SRC, det, batch_size=3)), encoding="utf-8")
    run = evaluate_detection(index, SRC, regions, load_det_predictions(path), name="tiny", model="tiny-dfine",
                             config={}, notes="", date="2026-12-05", n_boot=10)
    assert run.task == "detection" and "map" in run.summary and run.config["n_images"] == 2


def test_predict_source_val_split(layout, det):
    index, _ = layout
    preds = predict_source(index, SRC, det, split="val")
    assert {p["file_name"] for p in preds} == {r.path for r in index.rows if r.split == "val"}


def test_annotate_draws_only_above_threshold():
    img = Image.new("RGB", (200, 100), "white")
    det = {"category": "title_block", "bbox": [10.0, 10.0, 80.0, 40.0]}
    low = annotate(img, [{**det, "score": 0.3}], 0.5)
    assert low.size == img.size and np.array_equal(np.asarray(low), np.asarray(img))
    high = annotate(img, [{**det, "score": 0.3}, {**det, "score": 0.9}], 0.5)
    assert high.size == img.size and not np.array_equal(np.asarray(high), np.asarray(img))
    assert np.all(np.asarray(img) == 255)


def test_annotate_text_grows_with_image():
    def text_pixels(size):  # 테두리 안쪽(글자만 있는 곳)에서 바뀐 픽셀 수
        img = Image.new("RGB", (size, size), "white")
        out = annotate(img, [{"category": "title_block", "bbox": [0.0, 0.0, size - 1.0, size - 1.0], "score": 0.9}], 0.5)
        return int((np.asarray(out)[10:-10, 10:-10] != 255).any(-1).sum())

    assert text_pixels(2000) > 2 * text_pixels(300) > 0


def test_main_refuses_existing_out(onnx_model, tmp_path):
    out = tmp_path / "preds.json"
    out.write_text("[]", encoding="utf-8")
    assert main(["--onnx", str(onnx_model[1]), "--source", SRC, "--out", str(out)]) == 1
    assert out.read_text(encoding="utf-8") == "[]"


def test_main_draw_writes_n_images(layout, onnx_model, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(layout[0].root))
    out = tmp_path / "draw"
    assert main(["--onnx", str(onnx_model[1]), "--source", SRC, "--draw", str(out), "--n", "2"]) == 0
    pngs = sorted(out.glob("*.png"))
    assert len(pngs) == 2 and all(Image.open(p).mode == "RGB" for p in pngs)
    assert not any(p.name.endswith(".png.png") for p in pngs)
    assert "2장" in capsys.readouterr().out
