"""
DrawingDetector(D-FINE S, ONNX Runtime) 단위 테스트

실제 모델 대신 tmp_path에 아무 바이트 파일과 곁 파일(detector.json)을 쓰고
onnxruntime.InferenceSession을 가짜 세션으로 바꿔 검증한다.
"""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import onnxruntime
import pytest
from PIL import Image

from core.detector import DetectedRegion, DetectionResult, DrawingDetector

CLASSES = ["title_block", "dimension_area", "parts_table"]


class FakeSession:
    """run(None, feed)가 출력 이름 순서대로 배열을 돌려주고 받은 feed를 남긴다."""

    def __init__(self, outputs=None, order=("labels", "boxes", "scores"), error=None):
        self.outputs = outputs if outputs is not None else _outputs([], [], [])
        self.order = order
        self.error = error
        self.feeds = []

    def get_outputs(self):
        return [SimpleNamespace(name=n) for n in self.order]

    def run(self, output_names, feed):
        self.feeds.append(feed)
        if self.error is not None:
            raise self.error
        return [self.outputs[n] for n in self.order]


def _outputs(labels, boxes, scores):
    """배치 1개분의 모델 출력 (labels int64 (1,N), boxes float32 (1,N,4) xyxy, scores float32 (1,N))"""
    return {
        "labels": np.asarray([labels], dtype=np.int64).reshape(1, -1),
        "boxes": np.asarray([boxes], dtype=np.float32).reshape(1, -1, 4),
        "scores": np.asarray([scores], dtype=np.float32).reshape(1, -1),
    }


def write_model(directory: Path, **overrides) -> Path:
    """아무 바이트 모델 파일과 그 sha256을 적은 곁 파일을 쓴다."""
    model = directory / "detector.onnx"
    model.write_bytes(b"fake onnx bytes")
    meta = {
        "format": 1, "classes": CLASSES, "input_size": [640, 640], "resize": "stretch",
        "mean": None, "std": None, "inputs": ["images", "orig_target_sizes"],
        "outputs": ["labels", "boxes", "scores"], "num_queries": 300, "opset": 17,
        "onnx_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
    }
    meta.update(overrides)
    model.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
    return model


@pytest.fixture
def fake_ort(monkeypatch):
    """onnxruntime.InferenceSession을 가짜로 바꾼다. state.session을 바꿔 출력을 정한다."""
    state = SimpleNamespace(session=FakeSession(), calls=[])

    def factory(path, *args, **kwargs):
        state.calls.append((path, args, kwargs))
        return state.session

    monkeypatch.setattr(onnxruntime, "InferenceSession", factory)
    return state


@pytest.fixture
def make_detector(tmp_path, fake_ort):
    """make_detector(outputs=..., order=..., **생성자 인자) → (탐지기, 가짜 세션)"""
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    model = write_model(model_dir)

    def make(outputs=None, order=("labels", "boxes", "scores"), error=None, **kwargs):
        fake_ort.session = FakeSession(outputs, order, error)
        return DrawingDetector(model_path=model, **kwargs), fake_ort.session

    return make


def _image(tmp_path, size, mode="RGB", color=(128, 128, 128), name="drawing.png"):
    path = tmp_path / name
    Image.new(mode, size, color).save(path)
    return path


# ─────────────────────────────────────────────
# DetectedRegion 데이터클래스 테스트
# ─────────────────────────────────────────────

class TestDetectedRegion:
    """DetectedRegion 데이터클래스 검증"""

    def test_default_values(self):
        """기본값 초기화"""
        region = DetectedRegion()
        assert region.class_name == ""
        assert region.confidence == 0.0
        assert region.bbox == (0, 0, 0, 0)
        assert region.bbox_normalized == (0.0, 0.0, 0.0, 0.0)

    def test_full_initialization(self):
        """전체 필드 초기화"""
        region = DetectedRegion(
            class_name="title_block",
            confidence=0.92,
            bbox=(100, 200, 500, 400),
            bbox_normalized=(0.1, 0.2, 0.5, 0.4),
        )
        assert region.class_name == "title_block"
        assert region.confidence == 0.92
        assert region.bbox == (100, 200, 500, 400)
        assert region.bbox_normalized == (0.1, 0.2, 0.5, 0.4)

    def test_serialization(self):
        """dict 변환 가능 (JSON 직렬화용)"""
        region = DetectedRegion(
            class_name="parts_table",
            confidence=0.85,
            bbox=(50, 50, 300, 200),
        )
        d = asdict(region)
        assert isinstance(d, dict)
        assert d["class_name"] == "parts_table"
        assert d["confidence"] == 0.85


# ─────────────────────────────────────────────
# DetectionResult 데이터클래스 테스트
# ─────────────────────────────────────────────

class TestDetectionResult:
    """DetectionResult 데이터클래스 검증"""

    def test_default_values(self):
        """기본값 초기화"""
        result = DetectionResult()
        assert result.regions == []
        assert result.image_size == (0, 0)
        assert result.model_name == ""

    def test_get_regions_by_class(self):
        """클래스별 영역 필터링"""
        regions = [
            DetectedRegion(class_name="title_block", confidence=0.9, bbox=(0, 0, 100, 100)),
            DetectedRegion(class_name="dimension_area", confidence=0.8, bbox=(100, 100, 200, 200)),
            DetectedRegion(class_name="title_block", confidence=0.7, bbox=(200, 200, 300, 300)),
        ]
        result = DetectionResult(regions=regions)

        tb = result.get_regions_by_class("title_block")
        assert len(tb) == 2

        da = result.get_regions_by_class("dimension_area")
        assert len(da) == 1

        pt = result.get_regions_by_class("parts_table")
        assert len(pt) == 0

    def test_title_blocks_property(self):
        """title_blocks property"""
        regions = [
            DetectedRegion(class_name="title_block", confidence=0.9),
            DetectedRegion(class_name="dimension_area", confidence=0.8),
        ]
        result = DetectionResult(regions=regions)
        assert len(result.title_blocks) == 1
        assert result.title_blocks[0].class_name == "title_block"

    def test_dimension_areas_property(self):
        """dimension_areas property"""
        regions = [
            DetectedRegion(class_name="dimension_area", confidence=0.8),
            DetectedRegion(class_name="dimension_area", confidence=0.7),
        ]
        result = DetectionResult(regions=regions)
        assert len(result.dimension_areas) == 2

    def test_parts_tables_property(self):
        """parts_tables property"""
        regions = [
            DetectedRegion(class_name="parts_table", confidence=0.85),
        ]
        result = DetectionResult(regions=regions)
        assert len(result.parts_tables) == 1

    def test_empty_result_properties(self):
        """빈 결과의 property 접근"""
        result = DetectionResult()
        assert result.title_blocks == []
        assert result.dimension_areas == []
        assert result.parts_tables == []


# ─────────────────────────────────────────────
# DrawingDetector 테스트 (가짜 세션)
# ─────────────────────────────────────────────

class TestDrawingDetector:
    """DrawingDetector 생성자 계약과 추론 변환 검증"""

    def test_init_stores_config(self, make_detector):
        """초기화 시 설정값 저장, 세션은 생성자에서 만든다"""
        det, session = make_detector(confidence_threshold=0.4, iou_threshold=0.6, device="cpu")
        assert det.model_path.name == "detector.onnx"
        assert det.confidence_threshold == 0.4
        assert det.iou_threshold == 0.6
        assert det._device == "cpu"
        assert det._session is session

    def test_init_model_file_not_found(self, fake_ort):
        """모델 파일이 없을 때 FileNotFoundError 발생"""
        with pytest.raises(FileNotFoundError, match="모델 파일 없음"):
            DrawingDetector(model_path="/nonexistent/detector.onnx")
        assert fake_ort.calls == []

    def test_init_rejects_missing_sidecar(self, tmp_path, fake_ort):
        """곁 파일 detector.json이 없으면 ValueError"""
        model = write_model(tmp_path)
        model.with_suffix(".json").unlink()
        with pytest.raises(ValueError):
            DrawingDetector(model_path=model)
        assert fake_ort.calls == []

    def test_init_rejects_sidecar_sha_mismatch(self, tmp_path, fake_ort):
        """곁 파일의 onnx_sha256이 파일과 다르면 ValueError"""
        model = write_model(tmp_path, onnx_sha256="0" * 64)
        with pytest.raises(ValueError, match="무결성 검증 실패"):
            DrawingDetector(model_path=model)
        assert fake_ort.calls == []

    def test_init_rejects_expected_sha_mismatch(self, tmp_path, fake_ort):
        """expected_sha256이 파일과 다르면 ValueError"""
        model = write_model(tmp_path)
        with pytest.raises(ValueError, match="무결성 검증 실패"):
            DrawingDetector(model_path=model, expected_sha256="a" * 64)
        assert fake_ort.calls == []

    def test_init_rejects_non_stretch_resize(self, tmp_path, fake_ort):
        """곁 파일의 resize가 stretch가 아니면 ValueError"""
        model = write_model(tmp_path, resize="letterbox")
        with pytest.raises(ValueError, match="resize"):
            DrawingDetector(model_path=model)
        assert fake_ort.calls == []

    def test_init_uses_cpu_provider(self, tmp_path, fake_ort):
        """InferenceSession이 CPUExecutionProvider로 불린다"""
        model = write_model(tmp_path)
        DrawingDetector(model_path=model, device="cuda")
        assert len(fake_ort.calls) == 1
        path, args, kwargs = fake_ort.calls[0]
        assert path == str(model)
        assert kwargs["providers"] == ["CPUExecutionProvider"]

    def test_init_rejects_missing_output_names(self, make_detector):
        """세션 출력 이름에 labels·boxes·scores가 없으면 ValueError"""
        with pytest.raises(ValueError, match="출력"):
            make_detector(order=("labels", "boxes", "logits"))

    def test_detect_maps_outputs_to_regions(self, make_detector, tmp_path):
        """임계값 0.889를 넘는 상자만 영역으로 옮긴다"""
        det, _ = make_detector(
            outputs=_outputs([0, 2, 1], [[10, 20, 110, 70], [5, 100, 250, 190], [0, 0, 50, 50]], [0.95, 0.90, 0.50]),
            confidence_threshold=0.889,
        )
        result = det.detect(_image(tmp_path, (300, 200)))

        assert isinstance(result, DetectionResult)
        assert [r.class_name for r in result.regions] == ["title_block", "parts_table"]
        for r in result.regions:
            assert len(r.bbox) == 4
            assert all(type(v) is int for v in r.bbox)
        assert result.regions[0].confidence == 0.95
        assert result.image_size == (300, 200)
        assert result.model_name == "detector.onnx"

    def test_detect_feeds_width_height_order(self, make_detector, tmp_path):
        """orig_target_sizes는 (너비, 높이) int64, images는 (1,3,640,640) float32 0~1"""
        det, session = make_detector()
        det.detect(_image(tmp_path, (300, 200)))

        feed = session.feeds[0]
        assert feed["orig_target_sizes"].tolist() == [[300, 200]]
        assert feed["orig_target_sizes"].dtype == np.int64
        assert feed["images"].shape == (1, 3, 640, 640)
        assert feed["images"].dtype == np.float32
        assert feed["images"].min() >= 0.0
        assert feed["images"].max() <= 1.0

    def test_detect_reads_outputs_by_name(self, make_detector, tmp_path):
        """세션 출력 순서가 scores, labels, boxes로 바뀌어도 결과가 같다"""
        outputs = _outputs([0, 2], [[10, 20, 110, 70], [5, 100, 250, 190]], [0.95, 0.90])
        image = _image(tmp_path, (300, 200))
        det_a, _ = make_detector(outputs=outputs)
        det_b, _ = make_detector(outputs=outputs, order=("scores", "labels", "boxes"))
        assert det_a.detect(image) == det_b.detect(image)
        assert len(det_b.detect(image).regions) == 2

    def test_detect_bbox_is_xyxy(self, make_detector, tmp_path):
        """모델의 xyxy 상자가 bbox (x1, y1, x2, y2)로 들어가고 crop_region이 그 크기로 자른다"""
        det, _ = make_detector(outputs=_outputs([0], [[10, 20, 110, 70]], [0.95]))
        image = _image(tmp_path, (300, 200))
        region = det.detect(image).regions[0]

        assert region.bbox == (10, 20, 110, 70)
        assert det.crop_region(image, region, padding=0).size == (100, 50)

    def test_detect_clips_boxes_to_image(self, make_detector, tmp_path):
        """이미지 밖으로 나간 상자는 [0, 너비] × [0, 높이]로 잘린다"""
        det, _ = make_detector(outputs=_outputs([0], [[-10, -5, 350, 260]], [0.95]))
        region = det.detect(_image(tmp_path, (300, 200))).regions[0]
        assert region.bbox == (0, 0, 300, 200)
        assert region.bbox_normalized == (0.0, 0.0, 1.0, 1.0)

    def test_detect_rgba_and_grayscale_inputs(self, make_detector, tmp_path):
        """투명 배경 RGBA는 흰 바탕으로 합성되고, L 모드도 오류 없이 돈다"""
        det, session = make_detector()
        rgba = _image(tmp_path, (64, 48), mode="RGBA", color=(0, 0, 0, 0), name="rgba.png")
        det.detect(rgba)
        assert np.all(session.feeds[0]["images"][0, :, 320, 320] == 1.0)

        gray = _image(tmp_path, (64, 48), mode="L", color=30, name="gray.png")
        result = det.detect(gray)
        assert result.image_size == (64, 48)
        assert session.feeds[1]["images"].shape == (1, 3, 640, 640)

    def test_no_region_above_threshold_returns_empty(self, make_detector, tmp_path):
        """임계값을 넘는 상자가 없으면 빈 영역"""
        det, _ = make_detector(outputs=_outputs([0, 1], [[10, 20, 110, 70], [0, 0, 50, 50]], [0.5, 0.2]))
        result = det.detect(_image(tmp_path, (300, 200)))
        assert result.regions == []
        assert result.title_blocks == []

    def test_detect_image_not_found(self, make_detector):
        """존재하지 않는 이미지 시 FileNotFoundError"""
        det, _ = make_detector()
        with pytest.raises(FileNotFoundError, match="이미지 파일 없음"):
            det.detect("/nonexistent/image.png")

    def test_detect_exception_returns_empty_result(self, make_detector, sample_image):
        """추론 예외 시 빈 결과 반환"""
        det, _ = make_detector(error=RuntimeError("session error"))
        result = det.detect(sample_image)
        assert isinstance(result, DetectionResult)
        assert len(result.regions) == 0

    def test_detect_raise_errors_propagates_inference_exception(self, make_detector, sample_image):
        """raise_errors=True면 추론 예외를 삼키지 않는다"""
        det, _ = make_detector(error=RuntimeError("session error"))
        with pytest.raises(RuntimeError, match="session error"):
            det.detect(sample_image, raise_errors=True)

    def test_crop_region(self, make_detector, sample_image):
        """crop_region이 PIL Image를 반환"""
        det, _ = make_detector()
        region = DetectedRegion(class_name="title_block", confidence=0.9, bbox=(10, 10, 200, 200))

        cropped = det.crop_region(sample_image, region, padding=5)
        assert isinstance(cropped, Image.Image)
        assert cropped.size[0] > 0
        assert cropped.size[1] > 0

    def test_crop_region_with_padding(self, make_detector, sample_image):
        """crop_region 패딩 적용 검증"""
        det, _ = make_detector()
        region = DetectedRegion(class_name="title_block", bbox=(50, 50, 150, 150))

        cropped_no_pad = det.crop_region(sample_image, region, padding=0)
        cropped_with_pad = det.crop_region(sample_image, region, padding=20)

        # 패딩이 있는 경우가 더 크거나 같아야 함
        assert cropped_with_pad.size[0] >= cropped_no_pad.size[0]
        assert cropped_with_pad.size[1] >= cropped_no_pad.size[1]

    def test_crop_region_boundary_clamping(self, make_detector, sample_image):
        """crop_region 경계 클램핑 — bbox가 이미지 밖으로 나가도 에러 없음"""
        det, _ = make_detector()
        region = DetectedRegion(class_name="title_block", bbox=(0, 0, 300, 300))  # 224x224 이미지인데 300x300

        cropped = det.crop_region(sample_image, region, padding=10)
        assert isinstance(cropped, Image.Image)

    def test_class_names(self, make_detector):
        """class_names는 곁 파일의 classes 순서"""
        det, _ = make_detector()
        assert det.class_names == CLASSES

    def test_num_classes(self, make_detector):
        """num_classes 속성 테스트"""
        det, _ = make_detector()
        assert det.num_classes == 3

    def test_check_health_model_missing(self, make_detector):
        """생성 뒤 모델 파일이 사라지면 unhealthy"""
        det, _ = make_detector()
        det.model_path.unlink()
        healthy, msg = det.check_health()
        assert healthy is False
        assert "파일 없음" in msg

    def test_check_health_success(self, make_detector):
        """모델 정상 로드 시 healthy"""
        det, _ = make_detector()
        healthy, msg = det.check_health()
        assert healthy is True
        assert "정상" in msg


# ─────────────────────────────────────────────
# 배치 탐지 테스트
# ─────────────────────────────────────────────

class TestDetectBatch:
    """detect_batch 테스트"""

    def test_batch_returns_list(self, make_detector, sample_images):
        """배치 탐지 결과가 입력 순서대로 리스트로 반환"""
        det, session = make_detector(outputs=_outputs([0], [[10, 20, 110, 70]], [0.95]))

        results = det.detect_batch(sample_images, batch_size=2)
        assert len(results) == 3
        for r in results:
            assert isinstance(r, DetectionResult)
            assert [x.class_name for x in r.regions] == ["title_block"]
        assert len(session.feeds) == 3

    def test_batch_failure_gives_empty_results(self, make_detector, sample_images):
        """추론이 실패해도 이미지마다 빈 결과를 돌려준다"""
        det, _ = make_detector(error=RuntimeError("Batch failed"))

        results = det.detect_batch(sample_images, batch_size=16)
        assert len(results) == 3
        assert all(r.regions == [] for r in results)


# ─────────────────────────────────────────────
# 파이프라인 통합 테스트
# ─────────────────────────────────────────────

class TestPipelineDetectorIntegration:
    """파이프라인에 탐지기가 올바르게 통합되었는지 검증"""

    def test_drawing_record_has_detection_fields(self):
        """DrawingRecord에 탐지 관련 필드가 존재"""
        from core.pipeline import DrawingRecord

        record = DrawingRecord(
            drawing_id="test_id",
            file_path="/test/path.png",
            file_name="path.png",
        )
        # 기본값 확인 (하위 호환)
        assert record.detected_regions == []
        assert record.title_block_data == {}
        assert record.parts_table_data == {}
        assert record.detection_enhanced is False

    def test_drawing_record_with_detection_data(self):
        """탐지 데이터가 포함된 DrawingRecord 생성"""
        from core.pipeline import DrawingRecord

        record = DrawingRecord(
            drawing_id="test_id",
            file_path="/test/path.png",
            file_name="path.png",
            detected_regions=[
                {"class": "title_block", "bbox": [10, 20, 200, 180], "confidence": 0.92},
            ],
            title_block_data={"drawing_number": "A-1234", "material": "SUS304"},
            parts_table_data={"rows": []},
            detection_enhanced=True,
        )
        assert len(record.detected_regions) == 1
        assert record.title_block_data["drawing_number"] == "A-1234"
        assert record.detection_enhanced is True

    def test_drawing_record_backward_compatible(self):
        """기존 JSON 데이터(탐지 필드 없음)로 DrawingRecord 생성 가능"""
        from core.pipeline import DrawingRecord

        old_data = {
            "drawing_id": "abc123",
            "file_path": "/data/drawings/test.png",
            "file_name": "test.png",
            "ocr_text": "some text",
            "part_numbers": ["P001"],
            "dimensions": ["10mm"],
            "materials": ["SUS304"],
            "category": "engine",
            "description": "A gear drawing.",
            # YOLO-cls 필드 포함, 탐지 필드 없음
            "yolo_confidence": 0.9,
            "yolo_needs_review": False,
            "yolo_top_k": [["Shafts", 0.9]],
        }

        # 탐지 필드에 setdefault 적용 시뮬레이션
        old_data.setdefault("detected_regions", [])
        old_data.setdefault("title_block_data", {})
        old_data.setdefault("parts_table_data", {})
        old_data.setdefault("detection_enhanced", False)

        record = DrawingRecord(**old_data)
        assert record.category == "engine"
        assert record.detected_regions == []
        assert record.detection_enhanced is False

    def test_detection_result_import(self):
        """DetectionResult가 pipeline에서 import 가능"""
        from core.pipeline import DetectionResult
        result = DetectionResult()
        assert result.regions == []


# ─────────────────────────────────────────────
# Settings 테스트
# ─────────────────────────────────────────────

class TestSettingsDetector:
    """config/settings.py의 탐지기(yolo_det_*) 설정 필드 검증"""

    def test_settings_has_det_fields(self):
        """Settings 클래스에 det 관련 필드가 존재"""
        from config.settings import Settings

        s = Settings()
        assert hasattr(s, "yolo_det_model_path")
        assert hasattr(s, "yolo_det_confidence_threshold")
        assert hasattr(s, "yolo_det_enabled")
        assert hasattr(s, "yolo_det_device")
        assert hasattr(s, "yolo_det_iou_threshold")

    def test_settings_det_defaults(self):
        """det 설정 기본값"""
        from config.settings import Settings

        s = Settings()
        assert s.yolo_det_model_path == "./models/detector.onnx"
        assert s.yolo_det_confidence_threshold == 0.889
        assert s.yolo_det_sha256 == "240a53e7971ad55769f899a9e90bb236220393563abc82a6130db92e77395e9d"
        assert s.yolo_det_enabled is True
        assert s.yolo_det_device == ""
        assert s.yolo_det_iou_threshold == 0.5
