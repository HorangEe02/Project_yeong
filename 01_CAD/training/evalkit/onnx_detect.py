"""탐지기 입력 전처리와 출력 상자 변환. 학습(torch)과 ONNX 추론이 같은 함수를 쓰도록 torch와 transformers를 import하지 않는다."""
import numpy as np
from PIL import Image

INPUT_SIZE = 640
_MODES = frozenset({"L", "LA", "RGB", "RGBA", "P", "1"})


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
