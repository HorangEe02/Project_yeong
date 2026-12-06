"""
D-FINE S(ONNX Runtime, CPU) 기반 도면 영역 탐지 모듈

도면 이미지에서 표제란(title_block), 치수 영역(dimension_area), 부품표(parts_table)를
자동 탐지하여 영역별 OCR 파이프라인의 기반을 제공한다.
모델 계약은 모델 옆 곁 파일(detector.json)이 적고, 생성자에서 sha256·곁 파일을 대조해
세션까지 만든다(지연 로딩 없음). 계약이 맞지 않으면 ValueError다.

주요 클래스:
  - DetectedRegion: 단일 탐지 영역 데이터
  - DetectionResult: 전체 탐지 결과
  - DrawingDetector: ONNX 탐지기 추론 래퍼
"""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import onnxruntime
from loguru import logger
from PIL import Image

INPUT_SIZE = 640
_MODES = frozenset({"L", "LA", "RGB", "RGBA", "P", "1"})
_OUTPUTS = ("labels", "boxes", "scores")


# 아래 세 함수는 training/evalkit/onnx_detect.py에서 그대로 옮겨 적었다 (앱은 training을 import하지 않는다).
def to_rgb(img: Image.Image) -> Image.Image:
    """투명도가 있으면 흰 바탕에 합성해 RGB로 바꾼다. 지원하지 않는 모드는 ValueError."""
    if img.mode not in _MODES:
        raise ValueError(f"지원하지 않는 이미지 모드: {img.mode}")
    if img.mode in ("LA", "RGBA", "P"):  # P는 투명색을 가질 수 있다
        rgba = img.convert("RGBA")
        img = Image.alpha_composite(Image.new("RGBA", rgba.size, (255, 255, 255, 255)), rgba)
    return img.convert("RGB")


def preprocess_image(img: Image.Image, size: int = INPUT_SIZE) -> np.ndarray:
    """(3, size, size) float32, RGB, 0~1. 비율을 지키지 않고 늘려 맞춘다. 평균·표준편차 정규화는 없다."""
    rgb = to_rgb(img).resize((size, size), Image.BILINEAR)
    return np.ascontiguousarray((np.asarray(rgb, dtype=np.float32) / 255.0).transpose(2, 0, 1))


def to_detections(labels: np.ndarray, boxes_xyxy: np.ndarray, scores: np.ndarray, size: tuple[int, int],
                  classes: tuple[str, ...], *, min_score: float = 0.001, max_det: int = 100) -> list[dict]:
    """한 이미지분. 상자는 이미지 안으로 자르고, 빈 상자와 min_score 미만은 버리고, 점수 내림차순으로 max_det개."""
    w, h = size
    b = np.asarray(boxes_xyxy, dtype=np.float64).reshape(-1, 4)
    x1, x2 = np.clip(b[:, 0], 0, w), np.clip(b[:, 2], 0, w)
    y1, y2 = np.clip(b[:, 1], 0, h), np.clip(b[:, 3], 0, h)
    s = np.clip(np.asarray(scores, dtype=np.float64).reshape(-1), 0.0, 1.0)
    keep = np.flatnonzero((x2 - x1 > 0) & (y2 - y1 > 0) & (s >= min_score))  # NaN은 비교가 거짓이라 빠진다
    keep = keep[np.argsort(-s[keep], kind="stable")][:max_det]
    return [{"category": classes[int(labels[i])], "bbox": [float(x1[i]), float(y1[i]), float(x2[i] - x1[i]), float(y2[i] - y1[i])],
             "score": float(s[i])} for i in keep]


@dataclass
class DetectedRegion:
    """단일 탐지 영역"""

    class_name: str = ""            # "title_block" | "dimension_area" | "parts_table"
    confidence: float = 0.0         # 탐지 신뢰도 (0.0~1.0)
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)  # (x1, y1, x2, y2) 픽셀 좌표
    bbox_normalized: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # 0~1 정규화


@dataclass
class DetectionResult:
    """전체 탐지 결과"""

    regions: list[DetectedRegion] = field(default_factory=list)
    image_size: tuple[int, int] = (0, 0)  # (width, height)
    model_name: str = ""

    def get_regions_by_class(self, class_name: str) -> list[DetectedRegion]:
        """특정 클래스의 영역만 필터링"""
        return [r for r in self.regions if r.class_name == class_name]

    @property
    def title_blocks(self) -> list[DetectedRegion]:
        """표제란 영역 목록"""
        return self.get_regions_by_class("title_block")

    @property
    def dimension_areas(self) -> list[DetectedRegion]:
        """치수 영역 목록"""
        return self.get_regions_by_class("dimension_area")

    @property
    def parts_tables(self) -> list[DetectedRegion]:
        """부품표 영역 목록"""
        return self.get_regions_by_class("parts_table")


class DrawingDetector:
    """D-FINE S ONNX 도면 영역 탐지기 (CPUExecutionProvider)

    사용법:
        detector = DrawingDetector("models/detector.onnx")
        result = detector.detect("path/to/drawing.png")
        for region in result.title_blocks:
            print(region.class_name, region.confidence, region.bbox)
    """

    def __init__(
        self,
        model_path: str | Path = "./models/detector.onnx",
        confidence_threshold: float = 0.889,
        iou_threshold: float = 0.5,
        device: str = "",
        expected_sha256: str = "",
    ):
        """
        Args:
            model_path: ONNX 모델 경로. 같은 이름의 .json 곁 파일이 옆에 있어야 한다
            confidence_threshold: 이 값 미만의 탐지 결과는 제외
            iou_threshold: 쓰지 않음 (D-FINE은 NMS가 없다, 설정 호환용)
            device: 쓰지 않음 (CPU 실행기만 쓴다, 설정 호환용)
            expected_sha256: 모델 파일의 기대 SHA256 해시 (빈 문자열이면 곁 파일 대조만 한다)

        Raises:
            FileNotFoundError: 모델 파일이 없을 때
            ValueError: sha256·곁 파일·세션 출력이 계약과 다를 때
        """
        self.model_path = Path(model_path)
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self._device = device
        self._expected_sha256 = expected_sha256

        if not self.model_path.exists():
            raise FileNotFoundError(f"탐지 모델 파일 없음: {self.model_path}")

        sidecar = self.model_path.with_suffix(".json")
        try:
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise ValueError(f"탐지 모델 곁 파일 읽기 실패: {sidecar} ({e})") from e
        if not isinstance(meta, dict):
            raise ValueError(f"탐지 모델 곁 파일이 객체가 아님: {sidecar}")

        actual = self._verify_model_checksum()
        if str(meta.get("onnx_sha256", "")).lower() != actual:
            raise ValueError(
                f"모델 파일 무결성 검증 실패!\n"
                f"  경로: {self.model_path}\n"
                f"  곁 파일 SHA256: {meta.get('onnx_sha256')}\n"
                f"  실제 SHA256: {actual}"
            )

        if meta.get("resize") != "stretch":
            raise ValueError(f"곁 파일의 resize가 stretch가 아님: {meta.get('resize')!r}")
        if meta.get("mean") is not None or meta.get("std") is not None:
            raise ValueError("곁 파일에 mean/std가 있음: 이 전처리는 정규화를 하지 않는다")
        size = meta.get("input_size")
        if not (isinstance(size, list) and len(size) == 2 and size[0] == size[1]
                and isinstance(size[0], int) and size[0] > 0):
            raise ValueError(f"곁 파일의 input_size가 정사각 양의 정수가 아님: {size!r}")
        classes = meta.get("classes")
        if not (isinstance(classes, list) and classes and all(isinstance(c, str) for c in classes)):
            raise ValueError(f"곁 파일의 classes가 비었거나 문자열 목록이 아님: {classes!r}")

        self._input_size = size[0]
        self._classes = tuple(classes)
        self._session = onnxruntime.InferenceSession(str(self.model_path), providers=["CPUExecutionProvider"])
        self._output_names = [o.name for o in self._session.get_outputs()]
        missing = set(_OUTPUTS) - set(self._output_names)
        if missing:
            raise ValueError(f"탐지 모델 출력에 {sorted(missing)} 없음: {self._output_names}")
        logger.info(f"탐지 모델 로딩 완료: {self.model_path.name} ({len(self._classes)}클래스, CPU)")

    # ─────────────────────────────────────────────
    # 무결성 확인
    # ─────────────────────────────────────────────

    @staticmethod
    def compute_file_sha256(file_path: Path) -> str:
        """파일의 SHA256 해시를 계산한다."""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(8192):
                sha256.update(chunk)
        return sha256.hexdigest()

    def _verify_model_checksum(self) -> str:
        """모델 파일의 SHA256을 계산해 expected_sha256(있으면)과 대조하고 실제 값을 돌려준다.

        Raises:
            ValueError: 체크섬 불일치 시
        """
        actual = self.compute_file_sha256(self.model_path)
        if not self._expected_sha256:
            logger.debug("모델 SHA256 체크섬 미설정 → 곁 파일 대조만 한다")
            return actual

        if actual != self._expected_sha256.lower():
            raise ValueError(
                f"모델 파일 무결성 검증 실패!\n"
                f"  경로: {self.model_path}\n"
                f"  기대 SHA256: {self._expected_sha256}\n"
                f"  실제 SHA256: {actual}\n"
                f"  → 모델 파일이 변조되었을 수 있습니다. 원본 파일로 교체하세요."
            )
        logger.info(f"모델 SHA256 체크섬 검증 통과: {actual[:16]}...")
        return actual

    # ─────────────────────────────────────────────
    # 탐지 추론
    # ─────────────────────────────────────────────

    def detect(self, image_path: str | Path, *, raise_errors: bool = False) -> DetectionResult:
        """
        단일 도면 이미지에서 영역을 탐지한다.

        Args:
            image_path: 도면 이미지 파일 경로
            raise_errors: True면 추론 예외를 삼키지 않고 올린다(색인 구축의 strict 등록용)

        Returns:
            DetectionResult: 탐지된 영역 목록 (추론 실패 시 빈 결과)

        Raises:
            FileNotFoundError: 이미지 파일이 없을 때
        """
        image_path = Path(image_path)
        if not image_path.exists():
            raise FileNotFoundError(f"이미지 파일 없음: {image_path}")

        try:
            with Image.open(image_path) as im:
                img = to_rgb(im)
            w, h = img.size
            feed = {
                "images": preprocess_image(img, self._input_size)[None],
                "orig_target_sizes": np.array([[w, h]], dtype=np.int64),
            }
            out = dict(zip(self._output_names, self._session.run(None, feed)))
            dets = to_detections(
                out["labels"][0], out["boxes"][0], out["scores"][0], (w, h), self._classes,
                min_score=self.confidence_threshold, max_det=100,
            )

            regions = []
            for d in dets:
                x, y, bw, bh = d["bbox"]
                x1, y1, x2, y2 = int(x), int(y), int(x + bw), int(y + bh)
                regions.append(DetectedRegion(
                    class_name=d["category"],
                    confidence=round(d["score"], 4),
                    bbox=(x1, y1, x2, y2),
                    bbox_normalized=(round(x1 / w, 4), round(y1 / h, 4), round(x2 / w, 4), round(y2 / h, 4)),
                ))

            logger.info(f"영역 탐지 완료: {image_path.name} ({len(regions)}개 영역)")
            return DetectionResult(regions=regions, image_size=(w, h), model_name=self.model_path.name)

        except Exception as e:
            if raise_errors:
                raise
            logger.error(f"영역 탐지 추론 실패 ({image_path.name}): {e}")
            return DetectionResult(model_name=self.model_path.name)

    def detect_batch(
        self,
        image_paths: list[str | Path],
        batch_size: int = 16,
    ) -> list[DetectionResult]:
        """
        여러 도면 이미지를 탐지한다 (입력 순서 유지).

        Args:
            image_paths: 이미지 파일 경로 리스트
            batch_size: 쓰지 않음 (호환용, 이미지마다 detect를 부른다)

        Returns:
            list[DetectionResult]: 입력 순서에 대응하는 탐지 결과 리스트
        """
        results = []
        for path in image_paths:
            try:
                results.append(self.detect(path))
            except FileNotFoundError as e:
                logger.error(f"개별 탐지 실패 ({path}): {e}")
                results.append(DetectionResult(model_name=self.model_path.name))
        return results

    # ─────────────────────────────────────────────
    # 영역 크롭
    # ─────────────────────────────────────────────

    def crop_region(
        self,
        image_path: str | Path,
        region: DetectedRegion,
        padding: int = 10,
    ) -> Image.Image:
        """
        탐지된 영역을 이미지에서 크롭한다.

        OCR 정확도를 위해 영역 외곽에 padding을 추가한다.

        Args:
            image_path: 원본 이미지 경로
            region: 탐지된 영역 정보
            padding: 크롭 외곽 여백 (픽셀)

        Returns:
            PIL.Image: 크롭된 영역 이미지
        """
        img = Image.open(image_path)
        w, h = img.size

        x1, y1, x2, y2 = region.bbox

        # 경계 클램핑 + 패딩
        crop_x1 = max(0, x1 - padding)
        crop_y1 = max(0, y1 - padding)
        crop_x2 = min(w, x2 + padding)
        crop_y2 = min(h, y2 + padding)

        cropped = img.crop((crop_x1, crop_y1, crop_x2, crop_y2))
        return cropped

    # ─────────────────────────────────────────────
    # 속성 / 유틸리티
    # ─────────────────────────────────────────────

    @property
    def class_names(self) -> list[str]:
        """곁 파일의 클래스명 목록 (모델 출력 라벨 순서)"""
        return list(self._classes)

    @property
    def num_classes(self) -> int:
        """모델 클래스 수"""
        return len(self._classes)

    def check_health(self) -> tuple[bool, str]:
        """모델 상태 확인

        Returns:
            (healthy, message): 모델 사용 가능 여부와 상세 메시지
        """
        if not self.model_path.exists():
            return False, f"모델 파일 없음: {self.model_path}"
        return True, f"D-FINE S 탐지기 정상 ({self.num_classes}클래스, {self.model_path.name})"
