"""
Cross-Encoder Reranker — 2차 정밀 정렬

1차 검색(hybrid_search, bi-encoder)의 top-k 결과를
cross-encoder로 query-document 쌍을 직접 비교하여 재정렬.

사용 모델: BAAI/bge-reranker-v2-m3 (개정 고정, 2.27 GB). 원점수에 시그모이드를 한 번 걸고 512 토큰에서 자른다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import torch

if TYPE_CHECKING:
    from core.vector_store import SearchResult

logger = logging.getLogger(__name__)


@dataclass
class RerankResult:
    """Reranker 출력"""

    drawing_id: str
    file_path: str
    score: float  # blended final score
    hybrid_score: float  # 원본 hybrid 점수
    reranker_score: float  # cross-encoder 점수
    metadata: dict


class RerankerLoadError(RuntimeError):
    """리랭커 모델 읽기 실패 (설정 오류라 숨기지 않는다, 결정 24)."""


class CrossEncoderReranker:
    """Cross-Encoder 기반 2차 정밀 정렬기.

    Lazy loading 패턴: 첫 rerank() 호출 시 모델 로딩. 읽기 실패는 설정 오류라 그대로 올린다.
    """

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        device: str = "",
        reranker_weight: float = 0.7,
        revision: str = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
        max_length: int = 512,
    ):
        self._model_name = model_name
        self._device = device
        self._reranker_weight = reranker_weight
        self._revision = revision
        self._max_length = max_length
        self._model = None

    def _init_model(self) -> None:
        """Lazy 모델 로딩. 실패하면 RerankerLoadError(원래 예외는 __cause__)를 올린다."""
        if self._model is not None:
            return

        device = self._device or None  # 빈 문자열이면 자동 선택
        try:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(
                self._model_name, device=device, max_length=self._max_length,
                revision=self._revision or None,
            )
        except Exception as e:
            raise RerankerLoadError(f"리랭커 '{self._model_name}' 읽기 실패: {e}") from e
        logger.info("Reranker 로딩 완료: %s@%s", self._model_name, self._revision)

    @property
    def is_available(self) -> bool:
        """모델 사용 가능 여부 (읽기 실패면 False)."""
        try:
            self._init_model()
        except RerankerLoadError as e:
            logger.warning("Reranker 로딩 실패: %s", e)
            return False
        return True

    def _build_document_text(self, result: SearchResult) -> str:
        """SearchResult에서 cross-encoder 입력용 문서 텍스트 생성."""
        parts: list[str] = []

        meta = result.metadata or {}

        # 카테고리
        category = meta.get("category", "")
        if category:
            parts.append(category.replace("_", " "))

        # OCR 텍스트
        ocr_text = meta.get("ocr_text", "")
        if ocr_text:
            parts.append(ocr_text[:300])

        # 부품번호
        part_numbers = meta.get("part_numbers", "")
        if part_numbers and part_numbers != "[]":
            parts.append(part_numbers)

        # 파일명
        file_name = meta.get("file_name", "")
        if file_name:
            parts.append(file_name)

        return " ".join(parts).strip() or "unknown drawing"

    def rerank(
        self,
        query: str,
        results: list[SearchResult],
        top_k: int = 10,
    ) -> list[SearchResult]:
        """검색 결과를 cross-encoder로 재정렬.

        Args:
            query: 검색 쿼리
            results: 1차 검색 결과 (hybrid_search 출력)
            top_k: 반환할 결과 수

        Returns:
            재정렬된 SearchResult 리스트 (score가 blended score로 갱신)
        """
        if not results:
            return results

        self._init_model()  # 읽기 실패는 올린다 (결정 24)

        # Cross-encoder 입력 쌍 생성
        pairs: list[list[str]] = []
        for r in results:
            doc_text = self._build_document_text(r)
            pairs.append([query, doc_text])

        try:
            # 원점수를 받아 시그모이드를 여기서 한 번만 건다 (bge-reranker의 기본 출력은 이미 시그모이드)
            ce_scores = self._model.predict(pairs, activation_fct=torch.nn.Identity())
            ce_scores_norm = 1.0 / (1.0 + np.exp(-np.asarray(ce_scores, dtype=np.float64)))

            # Blended score: α × reranker + (1-α) × hybrid
            α = self._reranker_weight
            reranked: list[tuple[float, SearchResult]] = []

            from core.vector_store import SearchResult as SR

            for i, r in enumerate(results):
                blended = α * ce_scores_norm[i] + (1 - α) * r.score
                new_r = SR(
                    drawing_id=r.drawing_id,
                    file_path=r.file_path,
                    distance=r.distance,
                    score=float(blended),
                    metadata=r.metadata,
                )
                reranked.append((float(blended), new_r))

            # 점수 내림차순 정렬
            reranked.sort(key=lambda x: x[0], reverse=True)

            return [r for _, r in reranked[:top_k]]

        except Exception as e:
            logger.warning("Reranker 실행 실패: %s — 원본 순서 유지", e)
            return results[:top_k]
