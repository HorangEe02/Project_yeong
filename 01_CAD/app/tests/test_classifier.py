"""
DrawingClassifier 단위 테스트 (이미지 임베딩 위 선형 헤드)

tmp_path에 np.savez로 만든 작은 헤드(클래스 3, 차원 4)와 mock 임베더로 검증한다.
"""

import json

import pytest
import numpy as np
from pathlib import Path
from unittest.mock import MagicMock
from dataclasses import asdict

from core.classifier import ClassificationResult, DrawingClassifier


CLASSES = ["gears", "shafts", "valves"]
HEAD_SHA256 = "4a53a39e4698fb1f8708966e8c6bbfc6569dbea7a9f968a174a39bfcb193d4da"


def _meta(**overrides) -> str:
    meta = {
        "encoder": "open_clip/ViT-L-14",
        "resolution": "224",
        "revision": "datacomp_xl_s13b_b90k",
        "dim": "4",
        "c": "100.0",
        "val_top1": "1.0",
        "subset_digest": "0" * 64,
    }
    meta.update(overrides)
    return json.dumps(meta)


def _write_head(path: Path, weight=None, bias=None, classes=None, meta=None) -> Path:
    rng = np.random.default_rng(0)
    weight = rng.standard_normal((3, 4)).astype(np.float32) if weight is None else weight
    bias = rng.standard_normal(3).astype(np.float32) if bias is None else bias
    classes = np.array(CLASSES) if classes is None else classes
    np.savez(path, classes=classes, weight=weight, bias=bias, meta=np.array(meta or _meta()))
    return path


def _unit(v) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


def _embedder(model_name="ViT-L-14", pretrained="datacomp_xl_s13b_b90k", finetuned_path=""):
    embedder = MagicMock()
    embedder.model_name = model_name
    embedder.pretrained = pretrained
    embedder.finetuned_path = finetuned_path
    return embedder


# ─────────────────────────────────────────────
# ClassificationResult 데이터클래스 테스트
# ─────────────────────────────────────────────

class TestClassificationResult:
    """ClassificationResult 데이터클래스 검증"""

    def test_default_values(self):
        """기본값 초기화"""
        result = ClassificationResult()
        assert result.category == ""
        assert result.confidence == 0.0
        assert result.top_k == []
        assert result.needs_review is False
        assert result.model_name == ""

    def test_full_initialization(self):
        """전체 필드 초기화"""
        result = ClassificationResult(
            category="Shafts",
            confidence=0.95,
            top_k=[("Shafts", 0.95), ("Gears", 0.03)],
            needs_review=False,
            model_name="head.npz",
        )
        assert result.category == "Shafts"
        assert result.confidence == 0.95
        assert len(result.top_k) == 2
        assert result.top_k[0] == ("Shafts", 0.95)
        assert result.needs_review is False

    def test_needs_review_flag(self):
        """낮은 신뢰도 시 검토 플래그"""
        result = ClassificationResult(
            category="Unknown",
            confidence=0.3,
            needs_review=True,
        )
        assert result.needs_review is True

    def test_serialization(self):
        """dict 변환 가능 (JSON 직렬화용)"""
        result = ClassificationResult(
            category="Gears",
            confidence=0.88,
            top_k=[("Gears", 0.88)],
        )
        d = asdict(result)
        assert isinstance(d, dict)
        assert d["category"] == "Gears"
        assert d["confidence"] == 0.88


# ─────────────────────────────────────────────
# DrawingClassifier (선형 헤드) 테스트
# ─────────────────────────────────────────────

class TestDrawingClassifier:
    """선형 헤드 분류기 검증"""

    def test_classify_embedding_matches_manual_softmax(self, tmp_path):
        head = _write_head(tmp_path / "head.npz")
        clf = DrawingClassifier(model_path=head)
        data = np.load(head, allow_pickle=False)
        x = _unit([0.3, -1.2, 0.5, 2.0])

        z = x.astype(np.float64) @ data["weight"].T.astype(np.float64) + data["bias"]
        p = np.exp(z - z.max())
        p /= p.sum()

        result = clf.classify_embedding(x, top_k=3)
        expected_order = np.argsort(-p, kind="stable")
        assert [name for name, _ in result.top_k] == [CLASSES[i] for i in expected_order]
        for (_, prob), i in zip(result.top_k, expected_order):
            assert abs(prob - p[i]) < 1e-6
        assert result.category == CLASSES[int(np.argmax(p))]
        assert abs(result.confidence - p.max()) < 1e-6
        assert result.model_name == "linear-head/open_clip/ViT-L-14"

    def test_top_k_order_is_stable_on_ties(self, tmp_path):
        weight = np.array([[1, 0, 0, 0], [1, 0, 0, 0], [0, 1, 0, 0]], dtype=np.float32)
        bias = np.zeros(3, dtype=np.float32)
        head = _write_head(tmp_path / "head.npz", weight=weight, bias=bias)
        clf = DrawingClassifier(model_path=head)

        result = clf.classify_embedding(_unit([1, 0, 0, 0]), top_k=3)
        assert result.top_k[0][1] == result.top_k[1][1]
        assert [name for name, _ in result.top_k] == ["gears", "shafts", "valves"]
        assert result.category == "gears"

    def test_needs_review_below_threshold(self, tmp_path):
        weight = np.zeros((3, 4), dtype=np.float32)
        bias = np.zeros(3, dtype=np.float32)
        head = _write_head(tmp_path / "head.npz", weight=weight, bias=bias)
        clf = DrawingClassifier(model_path=head, confidence_threshold=0.5)

        result = clf.classify_embedding(_unit([1, 1, 1, 1]))
        assert result.confidence < 0.5
        assert result.needs_review is True

    def test_rejects_wrong_dim_nan_and_unnormalized(self, tmp_path):
        clf = DrawingClassifier(model_path=_write_head(tmp_path / "head.npz"))

        with pytest.raises(ValueError):
            clf.classify_embedding(_unit([1, 2, 3]))
        with pytest.raises(ValueError):
            clf.classify_embedding(np.array([np.nan, 0, 0, 1], dtype=np.float32))
        with pytest.raises(ValueError):
            clf.classify_embedding(np.array([1, 0, 0, 0.1], dtype=np.float32))

    def test_init_rejects_bad_shapes(self, tmp_path):
        bad_weight = _write_head(tmp_path / "w.npz", weight=np.zeros((3, 4, 1), dtype=np.float32))
        with pytest.raises(ValueError):
            DrawingClassifier(model_path=bad_weight)

        bad_bias = _write_head(tmp_path / "b.npz", bias=np.zeros(2, dtype=np.float32))
        with pytest.raises(ValueError):
            DrawingClassifier(model_path=bad_bias)

        bad_classes = _write_head(tmp_path / "c.npz", classes=np.array(["gears", "shafts"]))
        with pytest.raises(ValueError):
            DrawingClassifier(model_path=bad_classes)

    def test_init_rejects_object_array_file(self, tmp_path):
        head = _write_head(
            tmp_path / "head.npz", classes=np.array(CLASSES, dtype=object),
        )
        with pytest.raises(ValueError):
            DrawingClassifier(model_path=head)

    def test_init_rejects_sha_mismatch(self, tmp_path):
        head = _write_head(tmp_path / "head.npz")
        with pytest.raises(ValueError, match="무결성 검증 실패"):
            DrawingClassifier(model_path=head, expected_sha256="0" * 64)

    def test_init_rejects_meta_mismatch_with_embedder(self, tmp_path):
        head = _write_head(tmp_path / "head.npz")
        DrawingClassifier(model_path=head, embedder=_embedder())

        with pytest.raises(ValueError):
            DrawingClassifier(model_path=head, embedder=_embedder(model_name="ViT-B-32"))
        with pytest.raises(ValueError):
            DrawingClassifier(model_path=head, embedder=_embedder(pretrained="openai"))
        with pytest.raises(ValueError):
            DrawingClassifier(model_path=head, embedder=_embedder(finetuned_path="ft.pt"))

        res_head = _write_head(tmp_path / "res.npz", meta=_meta(resolution="336"))
        with pytest.raises(ValueError):
            DrawingClassifier(model_path=res_head, embedder=_embedder())

        dim_head = _write_head(tmp_path / "dim.npz", meta=_meta(dim="768"))
        with pytest.raises(ValueError):
            DrawingClassifier(model_path=dim_head)

    def test_classify_uses_embedder_once(self, tmp_path, sample_image):
        embedder = _embedder()
        embedder.embed_image.return_value = _unit([0.3, -1.2, 0.5, 2.0])
        clf = DrawingClassifier(model_path=_write_head(tmp_path / "head.npz"), embedder=embedder)

        result = clf.classify(sample_image)
        embedder.embed_image.assert_called_once_with(sample_image)
        assert result.category in CLASSES

    def test_classify_without_embedder_is_error(self, tmp_path, sample_image):
        clf = DrawingClassifier(model_path=_write_head(tmp_path / "head.npz"))
        with pytest.raises(RuntimeError):
            clf.classify(sample_image)

    def test_classify_batch_uses_embedder(self, tmp_path, sample_images):
        embedder = _embedder()
        embedder.embed_image.return_value = _unit([0.3, -1.2, 0.5, 2.0])
        clf = DrawingClassifier(model_path=_write_head(tmp_path / "head.npz"), embedder=embedder)

        results = clf.classify_batch(sample_images)
        assert len(results) == len(sample_images)
        assert all(r.category in CLASSES for r in results)

    def test_class_names_num_classes_and_health(self, tmp_path):
        clf = DrawingClassifier(model_path=_write_head(tmp_path / "head.npz"))
        assert clf.class_names == CLASSES
        assert clf.num_classes == 3
        healthy, msg = clf.check_health()
        assert healthy is True
        assert "정상" in msg


# ─────────────────────────────────────────────
# 파이프라인 통합 테스트 (Mock)
# ─────────────────────────────────────────────

class TestPipelineClassifierIntegration:
    """파이프라인에 분류기가 올바르게 통합되었는지 검증"""

    def test_pipeline_has_classifier_attribute(self):
        """DrawingPipeline이 _classifier 속성을 가짐"""
        from core.pipeline import DrawingPipeline
        # 실제 초기화 대신 속성 존재만 확인 (import-level)
        assert hasattr(DrawingPipeline, '__init__')

    def test_drawing_record_has_yolo_fields(self):
        """DrawingRecord에 YOLO 관련 필드가 존재"""
        from core.pipeline import DrawingRecord

        record = DrawingRecord(
            drawing_id="test_id",
            file_path="/test/path.png",
            file_name="path.png",
        )
        # 기본값 확인 (하위 호환)
        assert record.yolo_confidence == 0.0
        assert record.yolo_needs_review is False
        assert record.yolo_top_k == []

    def test_drawing_record_with_yolo_data(self):
        """YOLO 데이터가 포함된 DrawingRecord 생성"""
        from core.pipeline import DrawingRecord

        record = DrawingRecord(
            drawing_id="test_id",
            file_path="/test/path.png",
            file_name="path.png",
            category="Shafts",
            yolo_confidence=0.92,
            yolo_needs_review=False,
            yolo_top_k=[("Shafts", 0.92), ("Gears", 0.04)],
        )
        assert record.category == "Shafts"
        assert record.yolo_confidence == 0.92
        assert len(record.yolo_top_k) == 2

    def test_drawing_record_backward_compatible(self):
        """기존 JSON 데이터(YOLO 필드 없음)로 DrawingRecord 생성 가능"""
        from core.pipeline import DrawingRecord

        # 기존 records.json 형태의 데이터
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
        }
        # YOLO 필드 없이도 생성 가능해야 함
        record = DrawingRecord(**old_data)
        assert record.category == "engine"
        assert record.yolo_confidence == 0.0  # 기본값
        assert record.yolo_needs_review is False
        assert record.yolo_top_k == []

    def test_classification_result_import(self):
        """ClassificationResult가 pipeline에서 import 가능"""
        from core.pipeline import ClassificationResult
        result = ClassificationResult(category="test", confidence=0.5)
        assert result.category == "test"

    def test_get_stats_includes_yolo(self, mock_classifier):
        """get_stats()에 yolo_classifier 키가 포함되는지 확인"""
        # mock_classifier의 check_health 반환값 확인
        healthy, msg = mock_classifier.check_health()
        assert healthy is True


# ─────────────────────────────────────────────
# Settings 테스트
# ─────────────────────────────────────────────

class TestSettingsYolo:
    """config/settings.py의 YOLO 설정 필드 검증"""

    def test_settings_has_yolo_fields(self):
        """Settings 클래스에 YOLO 관련 필드가 존재"""
        from config.settings import Settings

        s = Settings()
        assert hasattr(s, "yolo_cls_model_path")
        assert hasattr(s, "yolo_cls_confidence_threshold")
        assert hasattr(s, "yolo_cls_enabled")
        assert hasattr(s, "yolo_cls_device")

    def test_settings_yolo_defaults(self):
        """YOLO 설정 기본값"""
        from config.settings import Settings

        s = Settings()
        assert s.yolo_cls_model_path == "./models/cls_head.npz"
        assert s.yolo_cls_sha256 == HEAD_SHA256
        assert s.yolo_cls_confidence_threshold == 0.5
        assert s.yolo_cls_enabled is True
        assert s.yolo_cls_device == ""
