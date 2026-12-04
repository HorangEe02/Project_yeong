"""텍스트 채널 기준선: 다국어 E5-small 임베딩과 MS MARCO 교차 인코더 재순위."""
import numpy as np

E5_MODEL = "intfloat/multilingual-e5-small"
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class E5Embedder:
    def __init__(self) -> None:
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(E5_MODEL)

    def _encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.encode(texts, normalize_embeddings=True, batch_size=32), dtype=np.float32)

    # E5는 질의와 문서에 서로 다른 머리말을 붙여 학습됐다
    def embed_queries(self, texts: list[str]) -> np.ndarray:
        return self._encode([f"query: {t}" for t in texts])

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._encode([f"passage: {t}" for t in texts])


class MsMarcoReranker:
    def __init__(self) -> None:
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(RERANK_MODEL)

    def __call__(self, query: str, docs: list[str]) -> np.ndarray:
        import torch

        # 원점수를 받아 시그모이드를 여기서 한 번만 건다. 라이브러리 기본 활성화에 기대면 판에 따라 두 번 걸린다
        raw = self.model.predict([(query, d) for d in docs], activation_fct=torch.nn.Identity())
        return 1 / (1 + np.exp(-np.asarray(raw, dtype=np.float64)))
