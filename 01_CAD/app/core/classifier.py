"""
이미지 임베딩 위 선형 헤드 기반 도면 자동분류 모듈

ImageEmbedder(OpenCLIP ViT-L/14)가 만든 L2 정규화 임베딩에 선형 헤드
(softmax(x @ W.T + b))를 씌워 카테고리를 예측한다. 헤드는 .npz 한 파일
(classes, weight, bias, meta)이며 생성자에서 sha256 대조·읽기·모양·meta 확인을 마친다.

주요 클래스:
  - ClassificationResult: 분류 결과 데이터
  - DrawingClassifier: 선형 헤드 추론 래퍼
"""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from loguru import logger


@dataclass
class ClassificationResult:
    """분류 결과"""

    category: str = ""                              # 최상위 예측 카테고리
    confidence: float = 0.0                         # 최상위 예측 신뢰도 (0.0~1.0)
    top_k: list[tuple[str, float]] = field(         # Top-K 후보 [(카테고리, 신뢰도), ...]
        default_factory=list,
    )
    needs_review: bool = False                      # 신뢰도 < threshold → 수동 검토 권장
    model_name: str = ""                            # 사용된 모델 이름


class DrawingClassifier:
    """이미지 임베딩 위 선형 헤드 분류기

    사용법:
        classifier = DrawingClassifier("models/cls_head.npz", embedder=image_embedder)
        result = classifier.classify_embedding(image_embedding)
        print(result.category, result.confidence)
    """

    _META_KEYS = ("encoder", "resolution", "revision", "dim")

    def __init__(
        self,
        model_path: str | Path = "./models/cls_head.npz",
        confidence_threshold: float = 0.5,
        device: str = "",
        expected_sha256: str = "",
        embedder=None,
    ):
        """
        Args:
            model_path: 선형 헤드 파일 (.npz) 경로
            confidence_threshold: 이 값 미만이면 needs_review=True
            device: 쓰지 않음 (설정 호환용)
            expected_sha256: 헤드 파일의 기대 SHA256 해시 (빈 문자열이면 검증 스킵)
            embedder: classify()/classify_batch()에 쓰는 ImageEmbedder

        Raises:
            ValueError: sha256·모양·meta가 계약과 다를 때
        """
        self.model_path = Path(model_path)
        self.confidence_threshold = confidence_threshold
        self._device = device
        self._expected_sha256 = expected_sha256
        self._embedder = embedder

        self._verify_model_checksum()
        with np.load(self.model_path, allow_pickle=False) as data:
            missing = {"classes", "weight", "bias", "meta"} - set(data.files)
            if missing:
                raise ValueError(f"분류 헤드에 키 없음: {sorted(missing)} ({self.model_path})")
            classes = data["classes"]
            weight = data["weight"]
            bias = data["bias"]
            meta_raw = str(data["meta"])

        if weight.ndim != 2:
            raise ValueError(f"분류 헤드 weight는 (C, D)여야 함: {weight.shape}")
        n_classes, dim = weight.shape
        if bias.shape != (n_classes,) or classes.shape != (n_classes,):
            raise ValueError(
                f"분류 헤드 모양 불일치: weight {weight.shape}, "
                f"bias {bias.shape}, classes {classes.shape}"
            )

        try:
            meta = json.loads(meta_raw)
            encoder, resolution, revision, meta_dim = (meta[k] for k in self._META_KEYS)
            meta_dim = int(meta_dim)
        except (ValueError, KeyError, TypeError) as e:
            raise ValueError(f"분류 헤드 meta 읽기 실패: {e}") from e
        if meta_dim != dim:
            raise ValueError(f"분류 헤드 meta dim({meta_dim}) != weight 열 수({dim})")
        if embedder is not None:
            self._verify_embedder(embedder, encoder, resolution, revision)

        self._classes = [str(c) for c in classes]
        self._weight = weight.astype(np.float64)
        self._bias = bias.astype(np.float64)
        self._dim = dim
        self.model_name = f"linear-head/{encoder}"
        logger.info(f"분류 헤드 로딩 완료: {self.model_path.name} ({n_classes}클래스, {dim}차원)")

    # ─────────────────────────────────────────────
    # 무결성 / 계약 확인
    # ─────────────────────────────────────────────

    @staticmethod
    def compute_file_sha256(file_path: Path) -> str:
        """파일의 SHA256 해시를 계산한다."""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(8192):
                sha256.update(chunk)
        return sha256.hexdigest()

    def _verify_model_checksum(self):
        """모델 파일의 SHA256 체크섬을 검증한다.

        Raises:
            ValueError: 체크섬 불일치 시
        """
        if not self._expected_sha256:
            logger.debug("모델 SHA256 체크섬 미설정 → 검증 스킵")
            return

        actual = self.compute_file_sha256(self.model_path)
        if actual != self._expected_sha256.lower():
            raise ValueError(
                f"모델 파일 무결성 검증 실패!\n"
                f"  경로: {self.model_path}\n"
                f"  기대 SHA256: {self._expected_sha256}\n"
                f"  실제 SHA256: {actual}\n"
                f"  → 모델 파일이 변조되었을 수 있습니다. 원본 파일로 교체하세요."
            )
        logger.info(f"모델 SHA256 체크섬 검증 통과: {actual[:16]}...")

    @staticmethod
    def _verify_embedder(embedder, encoder: str, resolution, revision: str):
        """헤드 meta가 임베더(모델 이름·pretrained 태그·입력 해상도)와 맞는지 확인한다."""
        import open_clip

        if getattr(embedder, "finetuned_path", ""):
            raise ValueError(
                f"분류 헤드는 pre-trained 임베더용인데 finetuned 경로가 있음: {embedder.finetuned_path}"
            )
        if encoder != f"open_clip/{embedder.model_name}":
            raise ValueError(f"분류 헤드 encoder({encoder}) != 임베더({embedder.model_name})")
        if revision != embedder.pretrained:
            raise ValueError(f"분류 헤드 revision({revision}) != 임베더 pretrained({embedder.pretrained})")
        config = open_clip.get_model_config(embedder.model_name)
        image_size = config["vision_cfg"]["image_size"] if config else None
        if str(image_size) != str(resolution):
            raise ValueError(f"분류 헤드 resolution({resolution}) != 임베더 입력 해상도({image_size})")

    # ─────────────────────────────────────────────
    # 분류 추론
    # ─────────────────────────────────────────────

    def classify_embedding(self, embedding: np.ndarray, top_k: int = 5) -> ClassificationResult:
        """L2 정규화된 이미지 임베딩 하나를 분류한다.

        Raises:
            ValueError: 차원이 다르거나 NaN/Inf가 있거나 노름이 1에서 1e-3 넘게 벗어날 때
        """
        x = np.asarray(embedding, dtype=np.float64)
        if x.shape != (self._dim,):
            raise ValueError(f"임베딩 차원 불일치: {x.shape} != ({self._dim},)")
        if not np.all(np.isfinite(x)):
            raise ValueError("임베딩에 NaN/Inf가 있음")
        norm = float(np.linalg.norm(x))
        if abs(norm - 1.0) > 1e-3:
            raise ValueError(f"임베딩이 L2 정규화되지 않음 (norm={norm:.6f})")

        z = x @ self._weight.T + self._bias
        p = np.exp(z - z.max())
        p /= p.sum()
        order = np.argsort(-p, kind="stable")[:top_k]

        top1 = float(p[order[0]])
        return ClassificationResult(
            category=self._classes[order[0]],
            confidence=top1,
            top_k=[(self._classes[i], float(p[i])) for i in order],
            needs_review=top1 < self.confidence_threshold,
            model_name=self.model_name,
        )

    def classify(self, image_path: str | Path, top_k: int = 5) -> ClassificationResult:
        """도면 이미지 하나를 임베딩한 뒤 분류한다.

        Raises:
            RuntimeError: embedder 없이 생성되었을 때
        """
        if self._embedder is None:
            raise RuntimeError("DrawingClassifier에 embedder가 없어 이미지를 분류할 수 없음")
        return self.classify_embedding(self._embedder.embed_image(image_path), top_k=top_k)

    def classify_batch(
        self,
        image_paths: list[str | Path],
        top_k: int = 5,
        batch_size: int = 32,
    ) -> list[ClassificationResult]:
        """여러 도면 이미지를 임베딩한 뒤 분류한다 (입력 순서 유지, batch_size는 호환용)."""
        return [self.classify(path, top_k=top_k) for path in image_paths]

    # ─────────────────────────────────────────────
    # 속성 / 유틸리티
    # ─────────────────────────────────────────────

    @property
    def class_names(self) -> list[str]:
        """헤드의 클래스명 목록"""
        return list(self._classes)

    @property
    def num_classes(self) -> int:
        """헤드 클래스 수"""
        return len(self._classes)

    def check_health(self) -> tuple[bool, str]:
        """모델 상태 확인

        Returns:
            (healthy, message): 모델 사용 가능 여부와 상세 메시지
        """
        if not self.model_path.exists():
            return False, f"모델 파일 없음: {self.model_path}"
        return True, f"선형 헤드 정상 ({self.num_classes}클래스, {self.model_path.name})"
