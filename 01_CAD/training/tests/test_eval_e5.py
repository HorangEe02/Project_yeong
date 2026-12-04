import sys
import types

import numpy as np
import pytest
import torch

from evalkit.baselines.e5_text import E5_MODEL, RERANK_MODEL, E5Embedder, MsMarcoReranker


@pytest.fixture
def fake_st(monkeypatch):
    """가짜 sentence_transformers: 모델 이름과 받은 인자를 calls에 모은다. 진짜 모델은 읽지 않는다."""
    calls: dict = {}

    class SentenceTransformer:
        def __init__(self, name):
            calls["st_name"] = name

        def encode(self, texts, **kw):
            calls.setdefault("encode", []).append((list(texts), kw))
            return np.ones((len(texts), 3), dtype=np.float64)

    class CrossEncoder:
        def __init__(self, name):
            calls["ce_name"] = name

        def predict(self, pairs, **kw):
            calls["predict"] = (list(pairs), kw)
            return np.zeros(len(pairs), dtype=np.float32)

    mod = types.ModuleType("sentence_transformers")
    mod.SentenceTransformer, mod.CrossEncoder = SentenceTransformer, CrossEncoder
    monkeypatch.setitem(sys.modules, "sentence_transformers", mod)
    return calls


def test_e5_prefixes(fake_st):
    e = E5Embedder()
    q = e.embed_queries(["축을 받치는 부품", "round rim"])
    p = e.embed_passages(["title\nabstract"])
    assert fake_st["st_name"] == E5_MODEL
    assert [t for t, _ in fake_st["encode"]] == [["query: 축을 받치는 부품", "query: round rim"],
                                                 ["passage: title\nabstract"]]
    assert q.shape == (2, 3) and q.dtype == np.float32 and p.dtype == np.float32


def test_e5_requests_normalized_embeddings(fake_st):
    E5Embedder().embed_passages(["x"])
    assert fake_st["encode"][0][1] == {"normalize_embeddings": True, "batch_size": 32}


def test_reranker_applies_sigmoid_once(fake_st):
    out = MsMarcoReranker()("q", ["d1", "d2"])
    assert fake_st["ce_name"] == RERANK_MODEL
    pairs, kw = fake_st["predict"]
    assert pairs == [("q", "d1"), ("q", "d2")]
    assert set(kw) == {"activation_fct"} and isinstance(kw["activation_fct"], torch.nn.Identity)
    assert isinstance(out, np.ndarray) and out.tolist() == [0.5, 0.5]
