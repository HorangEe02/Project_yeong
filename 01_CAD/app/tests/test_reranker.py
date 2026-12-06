"""Reranker (Cross-Encoder) 테스트"""

import sys
import types

import numpy as np
import pytest
import torch
from unittest.mock import MagicMock

from core.reranker import CrossEncoderReranker, RerankerLoadError
from core.vector_store import SearchResult


# ── Fixtures ──

def _make_result(drawing_id: str, score: float, category: str = "Shafts",
                 ocr_text: str = "S45C shaft") -> SearchResult:
    return SearchResult(
        drawing_id=drawing_id,
        file_path=f"/data/{drawing_id}.png",
        distance=1.0 - score,
        score=score,
        metadata={
            "file_name": f"{drawing_id}.png",
            "category": category,
            "ocr_text": ocr_text,
            "part_numbers": "[]",
        },
    )


@pytest.fixture
def mock_results() -> list[SearchResult]:
    return [
        _make_result("a", 0.9, "Shafts", "S45C shaft 10mm"),
        _make_result("b", 0.8, "Bearings", "SUJ2 bearing"),
        _make_result("c", 0.7, "Shafts", "SUS304 shaft 20mm"),
        _make_result("d", 0.6, "Rollers", "roller conveyor"),
        _make_result("e", 0.5, "Shafts", "S45C rotary shaft"),
    ]


@pytest.fixture
def mock_ce_scores():
    """Cross-encoder가 c(shaft 20mm)를 1위로 올리는 점수"""
    return np.array([0.3, 0.1, 0.9, 0.05, 0.8])  # c가 0.9로 최고


# ── Tests ──


class TestCrossEncoderReranker:
    """Reranker 기본 동작"""

    def test_empty_results(self):
        reranker = CrossEncoderReranker()
        assert reranker.rerank("query", [], top_k=5) == []

    def test_rerank_changes_order(self, mock_results, mock_ce_scores):
        reranker = CrossEncoderReranker(reranker_weight=0.7)
        mock_model = MagicMock()
        mock_model.predict.return_value = mock_ce_scores
        reranker._model = mock_model

        result = reranker.rerank("20mm shaft", mock_results, top_k=5)

        # c (ce=0.9)가 a (ce=0.3)보다 위로 올라와야 함
        ids = [r.drawing_id for r in result]
        assert ids.index("c") < ids.index("b")
        assert ids.index("c") < ids.index("d")

    def test_rerank_top_k(self, mock_results, mock_ce_scores):
        reranker = CrossEncoderReranker(reranker_weight=0.7)
        mock_model = MagicMock()
        mock_model.predict.return_value = mock_ce_scores
        reranker._model = mock_model

        result = reranker.rerank("shaft", mock_results, top_k=2)
        assert len(result) == 2

    def test_score_blending(self, mock_results):
        """blended = 0.7 × reranker + 0.3 × hybrid"""
        reranker = CrossEncoderReranker(reranker_weight=0.7)
        mock_model = MagicMock()
        # 모두 동일한 ce score → hybrid 순서 유지
        mock_model.predict.return_value = np.array([0.5, 0.5, 0.5, 0.5, 0.5])
        reranker._model = mock_model

        result = reranker.rerank("query", mock_results, top_k=5)

        # ce_scores 동일 → hybrid score 높은 순 유지
        assert result[0].drawing_id == "a"
        assert result[1].drawing_id == "b"


class TestDocumentTextBuild:
    """_build_document_text 로직"""

    def test_all_fields(self):
        reranker = CrossEncoderReranker()
        r = _make_result("x", 0.8, "Shafts", "S45C shaft 10mm")
        text = reranker._build_document_text(r)
        assert "S45C" in text
        assert "x.png" in text

    def test_reranker_document_text_has_no_category(self):
        reranker = CrossEncoderReranker()
        r = _make_result("x", 0.8, "Shafts", "S45C shaft 10mm")
        text = reranker._build_document_text(r)
        assert "Shafts" not in text
        assert text == "S45C shaft 10mm x.png"

    def test_empty_metadata(self):
        reranker = CrossEncoderReranker()
        r = SearchResult(
            drawing_id="empty",
            file_path="/data/empty.png",
            distance=0.5,
            score=0.5,
            metadata={},
        )
        text = reranker._build_document_text(r)
        assert text == "unknown drawing"

    def test_long_ocr_truncated(self):
        reranker = CrossEncoderReranker()
        r = _make_result("x", 0.8, ocr_text="A" * 500)
        text = reranker._build_document_text(r)
        # OCR 300자로 잘림
        assert len([c for c in text if c == "A"]) == 300


class TestRerankerIntegration:
    """파이프라인 통합 관련"""

    def test_predict_called_with_pairs(self, mock_results):
        reranker = CrossEncoderReranker()
        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([0.5] * len(mock_results))
        reranker._model = mock_model

        reranker.rerank("shaft query", mock_results, top_k=5)

        # predict가 [query, doc] 쌍 리스트로 호출됨
        call_args = mock_model.predict.call_args[0][0]
        assert len(call_args) == 5
        assert call_args[0][0] == "shaft query"

    def test_reranker_predict_failure_keeps_order(self, mock_results):
        reranker = CrossEncoderReranker()
        mock_model = MagicMock()
        mock_model.predict.side_effect = RuntimeError("model error")
        reranker._model = mock_model

        result = reranker.rerank("query", mock_results, top_k=3)
        assert [r.drawing_id for r in result] == ["a", "b", "c"]  # 원본 순서


def _fake_cross_encoder(monkeypatch, init_error: Exception | None = None):
    """sentence_transformers.CrossEncoder를 가짜로 바꾸고, 생성 인자를 담는 dict를 돌려준다."""
    calls: dict = {}

    class FakeCE:
        def __init__(self, name, **kwargs):
            if init_error is not None:
                raise init_error
            calls["name"] = name
            calls["kwargs"] = kwargs

    monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(CrossEncoder=FakeCE))
    return calls


class TestBgeReranker:
    """bge-reranker-v2-m3: 원점수에 시그모이드 한 번, 512 토큰, 고정 개정, 읽기 실패는 오류"""

    def test_predict_gets_identity_activation_and_one_sigmoid(self):
        reranker = CrossEncoderReranker(reranker_weight=0.7)
        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([0.0, 2.0])
        reranker._model = mock_model
        results = [_make_result("a", 0.9), _make_result("b", 0.2)]

        out = reranker.rerank("q", results, top_k=2)

        assert isinstance(mock_model.predict.call_args.kwargs["activation_fct"], torch.nn.Identity)
        expected = {"a": 0.7 * 0.5 + 0.3 * 0.9, "b": 0.7 * 0.8808 + 0.3 * 0.2}
        assert {r.drawing_id: r.score for r in out} == pytest.approx(expected, abs=1e-4)

    def test_cross_encoder_gets_max_length_and_revision(self, monkeypatch):
        calls = _fake_cross_encoder(monkeypatch)
        reranker = CrossEncoderReranker()
        assert reranker.is_available is True
        assert calls["name"] == "BAAI/bge-reranker-v2-m3"
        assert calls["kwargs"]["max_length"] == 512
        assert calls["kwargs"]["revision"] == "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"

    def test_reranker_load_failure_raises(self, monkeypatch, mock_results):
        original = OSError("no such revision")
        _fake_cross_encoder(monkeypatch, init_error=original)
        reranker = CrossEncoderReranker()
        with pytest.raises(RerankerLoadError) as e:
            reranker.rerank("query", mock_results, top_k=3)
        assert e.value.__cause__ is original
        assert reranker.is_available is False
