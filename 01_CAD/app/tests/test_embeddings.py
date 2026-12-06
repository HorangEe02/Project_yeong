"""
임베딩 모듈 유닛 테스트

E5 prefix 로직, 디바이스 선택 등 순수 함수 테스트 + mock 기반 통합 테스트
"""

import sys
import types

import pytest
import numpy as np
from unittest.mock import MagicMock, patch

import core.embeddings
from core.embeddings import TEXT_MODELS, TextEmbedder, ImageEmbedder


class TestE5Prefix:
    """E5 모델 prefix 로직 테스트"""

    def test_query_prefix_e5(self):
        """E5 모델에서 query prefix 추가"""
        embedder = TextEmbedder(model_name="intfloat/multilingual-e5-small")
        result = embedder._add_prefix("기어 부품", "query")
        assert result == "query: 기어 부품"

    def test_passage_prefix_e5(self):
        """E5 모델에서 passage prefix 추가"""
        embedder = TextEmbedder(model_name="intfloat/multilingual-e5-small")
        result = embedder._add_prefix("기어 부품 OCR 텍스트", "passage")
        assert result == "passage: 기어 부품 OCR 텍스트"

    def test_skip_existing_query_prefix(self):
        """이미 query prefix가 있으면 스킵"""
        embedder = TextEmbedder(model_name="intfloat/multilingual-e5-small")
        result = embedder._add_prefix("query: 기어 부품", "query")
        assert result == "query: 기어 부품"

    def test_skip_existing_passage_prefix(self):
        """이미 passage prefix가 있으면 스킵"""
        embedder = TextEmbedder(model_name="intfloat/multilingual-e5-small")
        result = embedder._add_prefix("passage: 기어 부품", "passage")
        assert result == "passage: 기어 부품"

    def test_empty_text_with_prefix(self):
        """빈 텍스트에 prefix 추가"""
        embedder = TextEmbedder(model_name="intfloat/multilingual-e5-small")
        result = embedder._add_prefix("", "query")
        assert result == "query: "


class TestSelectDevice:
    """디바이스 선택 테스트"""

    @patch("torch.cuda.is_available", return_value=True)
    def test_cuda_available(self, mock_cuda):
        """CUDA 사용 가능"""
        assert ImageEmbedder._select_device() == "cuda"

    @patch("torch.cuda.is_available", return_value=False)
    @patch("torch.backends.mps.is_available", return_value=True)
    def test_mps_available(self, mock_mps, mock_cuda):
        """MPS (Apple Silicon) 사용 가능"""
        assert ImageEmbedder._select_device() == "mps"

    @patch("torch.cuda.is_available", return_value=False)
    @patch("torch.backends.mps.is_available", return_value=False)
    def test_cpu_fallback(self, mock_mps, mock_cuda):
        """CPU 폴백"""
        assert ImageEmbedder._select_device() == "cpu"


class TestTextEmbedderMock:
    """TextEmbedder mock 기반 테스트"""

    def test_embed_calls_encode(self):
        """embed()가 model.encode()를 호출하는지 검증"""
        mock_model = MagicMock()
        mock_model.encode.return_value = np.random.randn(384).astype(np.float32)
        mock_model.get_sentence_embedding_dimension.return_value = 384

        embedder = TextEmbedder(model_name="intfloat/multilingual-e5-small")
        embedder._model = mock_model  # 직접 주입

        result = embedder.embed("기어 부품")
        assert result.shape == (384,)
        mock_model.encode.assert_called_once()

    def test_embed_passage_uses_passage_prefix(self):
        """embed_passage()가 passage prefix를 사용하는지 검증"""
        embedder = TextEmbedder(model_name="intfloat/multilingual-e5-small")
        mock_model = MagicMock()
        mock_model.encode.return_value = np.random.randn(384).astype(np.float32)
        embedder._model = mock_model

        embedder.embed_passage("기어 부품 텍스트")
        call_args = mock_model.encode.call_args
        assert call_args[0][0].startswith("passage: ")

    def test_embed_query_uses_query_prefix(self):
        """embed()가 query prefix를 사용하는지 검증"""
        embedder = TextEmbedder(model_name="intfloat/multilingual-e5-small")
        mock_model = MagicMock()
        mock_model.encode.return_value = np.random.randn(384).astype(np.float32)
        embedder._model = mock_model

        embedder.embed("기어 검색")
        call_args = mock_model.encode.call_args
        assert call_args[0][0].startswith("query: ")


ARCTIC = "Snowflake/snowflake-arctic-embed-l-v2.0"
ARCTIC_REV = "ac6544c8a46e00af67e330e85a9028c66b8cfd9a"


def _fake_st(monkeypatch, dim=1024):
    """sentence_transformers 모듈을 가짜로 바꾸고, 생성 인자를 담는 dict를 돌려준다."""
    calls: dict = {}

    class FakeST:
        def __init__(self, name, **kwargs):
            calls["name"] = name
            calls["kwargs"] = kwargs
            calls["model"] = self
            self.max_seq_length = 8192
            self.encoded: list = []

        def get_sentence_embedding_dimension(self):
            return dim

        def encode(self, text, **kwargs):
            self.encoded.append(text)
            return np.zeros(dim, dtype=np.float32)

    monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=FakeST))
    return calls


class TestTextModelRegistry:
    """등록부(TEXT_MODELS)로 접두어·차원·개정을 정한다"""

    def test_arctic_query_gets_prefix_passage_does_not(self, monkeypatch):
        calls = _fake_st(monkeypatch)
        embedder = TextEmbedder()
        embedder.embed("플랜지")
        embedder.embed_passage("flange")
        assert calls["model"].encoded == ["query: 플랜지", "flange"]

    def test_e5_small_prefixes_both(self):
        spec = TEXT_MODELS["intfloat/multilingual-e5-small"]
        assert (spec.query_prefix, spec.passage_prefix, spec.dim) == ("query: ", "passage: ", 384)
        embedder = TextEmbedder(model_name="intfloat/multilingual-e5-small")
        assert embedder._add_prefix("a", "query") == "query: a"
        assert embedder._add_prefix("a", "passage") == "passage: a"

    def test_unknown_model_is_error(self):
        with pytest.raises(ValueError) as e:
            TextEmbedder(model_name="sentence-transformers/all-MiniLM-L6-v2")
        for name in TEXT_MODELS:
            assert name in str(e.value)

    def test_revision_and_max_seq_length(self, monkeypatch):
        calls = _fake_st(monkeypatch)
        embedder = TextEmbedder()
        embedder.embed("x")
        assert calls["name"] == ARCTIC
        assert calls["kwargs"]["revision"] == ARCTIC_REV
        assert embedder._model.max_seq_length == 512

    def test_settings_revision_overrides_registry(self, monkeypatch):
        calls = _fake_st(monkeypatch)
        TextEmbedder(revision="abc").embed("x")
        assert calls["kwargs"]["revision"] == "abc"

    def test_dimension_mismatch_is_error(self, monkeypatch):
        _fake_st(monkeypatch, dim=384)
        with pytest.raises(ValueError):
            TextEmbedder().embed("x")

    def test_dimension_known_without_loading(self, monkeypatch):
        calls = _fake_st(monkeypatch)
        embedder = TextEmbedder()
        assert embedder.dimension == 1024
        assert embedder.spec is TEXT_MODELS[ARCTIC]
        assert calls == {}
        assert embedder._model is None


def test_image_embedder_finetuned_load_is_weights_only(tmp_path, monkeypatch):
    ckpt = tmp_path / "ft.pt"
    ckpt.write_bytes(b"")
    fake_open_clip = types.SimpleNamespace(
        create_model_and_transforms=lambda *a, **k: (MagicMock(), None, MagicMock()),
        get_tokenizer=lambda name: MagicMock(),
    )
    monkeypatch.setitem(sys.modules, "open_clip", fake_open_clip)
    seen: dict = {}

    def fake_load(path, **kwargs):
        seen.update(kwargs)
        return {}

    monkeypatch.setattr(core.embeddings.torch, "load", fake_load)
    ImageEmbedder(device="cpu", finetuned_path=str(ckpt))._init_model()
    assert seen.get("weights_only") is True
