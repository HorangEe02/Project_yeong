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
