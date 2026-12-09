"""빛바랜 사진 도면 측정 세트: 합성 도면(DXF)에서 사진을 흉내 내고, DXF에서 정답(숫자 토큰, 선 그림)을 낸다.

세트 값과 M3 정의는 계획의 "세트"·"조건과 지표" 표 그대로다. 앱 모듈은 01_CAD/app을 sys.path에 넣어 읽는다.
"""
import io
import random
import sys
from collections import Counter
from pathlib import Path

import cv2
import ezdxf
import numpy as np
from PIL import Image, ImageDraw

from cadset.manifest import ManifestRow
from cadset.synth.generate import _render
from cadset.synth.sheet import Sheet

_APP = str(Path(__file__).resolve().parents[2] / "app")
if _APP not in sys.path:
    sys.path.insert(0, _APP)

from core.scan_cleanup import pad_box  # noqa: E402
from core.scan_verify import line_tol, number_tokens  # noqa: E402

LEVELS: dict[str, dict] = {
    "none": dict(ink_contrast=1.0, paper_rgb=(255, 255, 255), stains=0, light_min=1.0, shadow=1.0,
                 blur_sigma=0.0, noise_sigma=0, jpeg_quality=95, corner_jitter=0.02),
    "mild": dict(ink_contrast=0.60, paper_rgb=(246, 242, 230), stains=300, light_min=0.90, shadow=1.00,
                 blur_sigma=0.5, noise_sigma=2, jpeg_quality=85, corner_jitter=0.02),
    "medium": dict(ink_contrast=0.35, paper_rgb=(236, 226, 200), stains=1000, light_min=0.75, shadow=0.85,
                   blur_sigma=1.0, noise_sigma=5, jpeg_quality=70, corner_jitter=0.05),
    "strong": dict(ink_contrast=0.20, paper_rgb=(224, 208, 170), stains=2000, light_min=0.60, shadow=0.70,
                   blur_sigma=1.5, noise_sigma=8, jpeg_quality=55, corner_jitter=0.08),
}
CANVAS = (3000, 2250)
DESK_RGB = (92, 74, 58)
PAPER_LONG = 2400


def select_sheets(rows: list[ManifestRow], per_family: int = 3) -> list[ManifestRow]:
    """synth·test 행에서 유형(raw_label)마다 source_id가 작은 순으로 per_family장. 유형·source_id 순으로 돌려준다."""
    pool = sorted((r for r in rows if r.source == "synth" and r.split == "test"), key=lambda r: (r.raw_label, r.source_id))
    seen: Counter[str] = Counter()
    picked = []
    for r in pool:
        if seen[r.raw_label] < per_family:
            seen[r.raw_label] += 1
            picked.append(r)
    return picked


def _gradient(shape: tuple[int, int], angle: float) -> np.ndarray:
    """angle 방향으로 0에서 1까지 늘어나는 H×W 직선 기울기."""
    h, w = shape
    yy, xx = np.mgrid[:h, :w].astype(np.float32)
    t = (xx - w / 2) * np.cos(angle) + (yy - h / 2) * np.sin(angle)
    half = (w * abs(np.cos(angle)) + h * abs(np.sin(angle))) / 2
    return t / (2 * half) + 0.5


def make_photo(sheet: Image.Image, level: str, key: str, seed: int = 0) -> tuple[Image.Image, list[list[float]]]:
    """RGB 사진과 사진 안 종이의 진짜 모서리(왼쪽 위부터 시계 방향). 같은 인자면 같은 결과."""
    p = LEVELS[level]
    rnd = random.Random(f"{seed}|{key}|{level}")
    rng = np.random.default_rng(rnd.getrandbits(32))

    # 잉크 흐리기, 바탕색
    gray = np.asarray(sheet.convert("L"), np.float32)
    faded = 255 - (255 - gray) * p["ink_contrast"]
    paper = Image.fromarray(np.round(faded[..., None] / 255 * np.array(p["paper_rgb"], np.float32)).astype(np.uint8))
    w, h = paper.size

    # 얼룩
    draw = ImageDraw.Draw(paper)
    for _ in range(p["stains"]):
        x, y, r = rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(0.5, 2.0)
        v = rnd.randint(150, 220)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(v, v, v))

    # 책상 위에 비스듬히 놓기: 긴 변 PAPER_LONG으로 가운데에 두고 모서리마다 흔든다
    cw, ch = CANVAS
    s = PAPER_LONG / max(w, h)
    pw, ph = w * s, h * s
    x0, y0 = (cw - pw) / 2, (ch - ph) / 2
    jit = p["corner_jitter"] * PAPER_LONG
    corners = [[x0 + dx * pw + rnd.uniform(-jit, jit), y0 + dy * ph + rnd.uniform(-jit, jit)]
               for dx, dy in ((0, 0), (1, 0), (1, 1), (0, 1))]
    m = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(corners))
    img = cv2.warpPerspective(np.asarray(paper), m, CANVAS, flags=cv2.INTER_CUBIC,
                              borderMode=cv2.BORDER_CONSTANT, borderValue=DESK_RGB).astype(np.float32)

    # 조명: 1.0에서 light_min까지 직선 기울기. 그림자: 무작위 위치·기울기의 부드러운 띠 하나
    light = 1 - (1 - p["light_min"]) * _gradient((ch, cw), rnd.uniform(0, 2 * np.pi))
    band = _gradient((ch, cw), rnd.uniform(0, np.pi))
    band = np.exp(-(((band - rnd.uniform(0.2, 0.8)) / 0.08) ** 2) / 2)
    img *= (light * (1 - (1 - p["shadow"]) * band))[..., None]

    # 흐림, 잡음, JPEG
    if p["blur_sigma"] > 0:
        img = cv2.GaussianBlur(img, (0, 0), p["blur_sigma"])
    if p["noise_sigma"] > 0:
        img += rng.normal(0, p["noise_sigma"], img.shape).astype(np.float32)
    buf = io.BytesIO()
    Image.fromarray(np.clip(np.round(img), 0, 255).astype(np.uint8)).save(buf, "JPEG", quality=p["jpeg_quality"])
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB"), corners


def gt_tokens(dxf_path: Path) -> Counter[str]:
    """DXF에 든 글(모델 공간의 TEXT·MTEXT와 치수가 그리는 글)의 숫자 토큰. explode()는 글자를 두 번 세므로 쓰지 않는다."""
    msp = ezdxf.readfile(dxf_path).modelspace()
    texts = []
    for e in msp:
        if e.dxftype() in ("TEXT", "MTEXT"):
            texts.append(e.plain_text())
        elif e.dxftype() == "DIMENSION":
            texts += [v.plain_text() for v in e.virtual_entities() if v.dxftype() in ("TEXT", "MTEXT")]
    return number_tokens(" ".join(texts))


def gt_line_render(dxf_path: Path, png_path: Path, px_long_side: int = 2000) -> None:
    """글자를 뺀 렌더: 치수를 모두 풀어 선만 남기고 TEXT·MTEXT를 지운 뒤 그린다."""
    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()
    for d in [e for e in msp if e.dxftype() == "DIMENSION"]:
        d.explode()
    for t in [e for e in msp if e.dxftype() in ("TEXT", "MTEXT")]:
        msp.delete_entity(t)
    _render(doc, Sheet(), png_path, px_long_side)


def to_gt_frame(img: np.ndarray, auto_corners, true_corners, gt_size: tuple[int, int],
                pad_from: tuple[int, int] | None = None) -> np.ndarray:
    """정리본 틀의 회색 그림을 정답 틀(gt_size = (w, h))로 옮긴다. 테두리는 흰색.

    정리본 틀 → 사진(찾은 모서리), 사진 → 정답 틀(진짜 모서리) 두 원근 변환을 곱한다.
    pad_from=(정리본 w, h)를 주면 img는 그 정리본을 model_input으로 2048에 채운 틀이라 앞에 pad_box의 역변환을 곱한다.
    """
    gw, gh = gt_size
    ch, cw = (pad_from[1], pad_from[0]) if pad_from else img.shape[:2]
    clean_to_photo = np.linalg.inv(
        cv2.getPerspectiveTransform(np.float32(auto_corners), np.float32([[0, 0], [cw, 0], [cw, ch], [0, ch]]))
    )
    photo_to_gt = cv2.getPerspectiveTransform(np.float32(true_corners), np.float32([[0, 0], [gw, 0], [gw, gh], [0, gh]]))
    m = photo_to_gt @ clean_to_photo
    if pad_from:
        x0, y0, w2, h2 = pad_box(cw, ch, img.shape[0])
        m = m @ np.array([[cw / w2, 0, -x0 * cw / w2], [0, ch / h2, -y0 * ch / h2], [0, 0, 1]])
    return cv2.warpPerspective(img, m, (gw, gh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=255)


def _widen(ink: np.ndarray, r: int) -> np.ndarray:
    return cv2.dilate(ink.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0


def line_scores(gt_full_ink: np.ndarray, gt_lines_ink: np.ndarray, test_ink: np.ndarray) -> tuple[float, float]:
    """M3 (재현율, 정밀도). 분모가 0이면 0.

    재현율: 글자를 뺀 정답 잉크 가운데 견줄 잉크가 허용 거리 안에서 덮은 비율.
    정밀도: 견줄 잉크에서 정답 글자 둘레(글자 잉크를 4·tol 넓힌 자리)를 뺀 것 가운데 정답 잉크가 덮은 비율.
    """
    tol = line_tol(*gt_full_ink.shape)
    n_lines = int(gt_lines_ink.sum())
    recall = (gt_lines_ink & _widen(test_ink, tol)).sum() / n_lines if n_lines else 0.0
    text_zone = _widen(gt_full_ink & ~_widen(gt_lines_ink, tol), 4 * tol)
    kept = test_ink & ~text_zone
    n_kept = int(kept.sum())
    precision = (kept & _widen(gt_full_ink, tol)).sum() / n_kept if n_kept else 0.0
    return float(recall), float(precision)
