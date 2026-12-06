"""UnifiedSearchEngine: 채널 실패 처리"""

from unittest.mock import MagicMock

import pytest

from core.models import SearchChannel, SearchQuery
from core.reranker import RerankerLoadError
from core.search_engine import UnifiedSearchEngine


def test_search_raises_on_reranker_load_failure():
    pipeline = MagicMock()
    pipeline.search_by_text.side_effect = RerankerLoadError("리랭커 읽기 실패")
    engine = UnifiedSearchEngine(pipeline)
    with pytest.raises(RerankerLoadError):
        engine.search(SearchQuery(text="shaft", channels=[SearchChannel.TEXT]))


def test_search_drops_channel_on_other_failure():
    pipeline = MagicMock()
    pipeline.search_by_text.side_effect = RuntimeError("chroma down")
    engine = UnifiedSearchEngine(pipeline)
    assert engine.search(SearchQuery(text="shaft", channels=[SearchChannel.TEXT])) == []


def test_default_channel_weights_follow_r3():
    """설정과 DEFAULT_WEIGHTS가 R3의 값이고 세 채널의 합이 1.0 (training/RESULTS.md '채널 가중치 (계획 7)')"""
    from config.settings import Settings

    s = Settings()
    assert (s.image_weight, s.text_weight, s.gnn_weight) == (0.21, 0.60, 0.19)
    assert s.image_weight + s.text_weight + s.gnn_weight == pytest.approx(1.0)

    w = UnifiedSearchEngine.DEFAULT_WEIGHTS
    assert (w[SearchChannel.IMAGE], w[SearchChannel.TEXT], w[SearchChannel.GNN]) == (0.21, 0.60, 0.19)
    assert w[SearchChannel.IMAGE] + w[SearchChannel.TEXT] + w[SearchChannel.GNN] == pytest.approx(1.0)
