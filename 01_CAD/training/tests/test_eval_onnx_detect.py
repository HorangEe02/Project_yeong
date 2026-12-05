import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from cadset.synth.generate import REGION_CLASSES
from evalkit.onnx_detect import preprocess_image, to_detections

ROOT = Path(__file__).resolve().parents[1]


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
