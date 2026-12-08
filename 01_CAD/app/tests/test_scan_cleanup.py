"""사진 도면 정리 모듈 테스트: 종이 찾기, 펴기, 조명 고르기, 대비 늘리기"""

from __future__ import annotations

import cv2
import numpy as np
import pytest
from PIL import Image

from core import scan_cleanup
from core.scan_cleanup import (
    clean_photo,
    find_paper,
    load_photo,
    model_input,
    pad_box,
    save_original,
)

QUAD = [[420, 380], [2580, 300], [2650, 1900], [350, 1850]]


def sheet(w=2000, h=1414):
    """흰 종이에 검은 테두리(두께 3)와 가운데 가로선 하나."""
    img = np.full((h, w, 3), 255, np.uint8)
    cv2.rectangle(img, (40, 40), (w - 41, h - 41), (0, 0, 0), 3)
    cv2.line(img, (w // 10, h // 2), (w * 9 // 10, h // 2), (0, 0, 0), 3)
    return img


def on_desk(img, quad, size=(3000, 2250)):
    """그림을 quad로 원근 변환해 책상색 위에 놓은 사진."""
    h, w = img.shape[:2]
    m = cv2.getPerspectiveTransform(
        np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(quad)
    )
    desk = np.full((size[1], size[0], 3), (58, 74, 92), np.uint8)
    return cv2.warpPerspective(img, m, size, dst=desk, borderMode=cv2.BORDER_TRANSPARENT)


def faded(img, contrast):
    """잉크를 255 * (1 - contrast)까지 옅게 한다."""
    return (255 - (255 - img.astype(np.float32)) * contrast).astype(np.uint8)


def test_find_paper_recovers_corners():
    corners, found = find_paper(on_desk(sheet(), QUAD))
    assert found and np.abs(np.array(corners) - np.array(QUAD)).max() <= 30


def test_no_paper_uses_whole_image():
    corners, found = find_paper(sheet(1600, 1200))
    assert found is False and corners == [[0, 0], [1600, 0], [1600, 1200], [0, 1200]]


def test_small_bright_patch_is_not_paper():  # 넓이가 화면의 5%쯤인 흰 사각형
    photo = on_desk(sheet(), [[1200, 900], [1900, 900], [1900, 1380], [1200, 1380]])
    assert find_paper(photo)[1] is False


def test_clean_flattens_light_and_keeps_ink():
    photo = on_desk(faded(sheet(), 0.35), QUAD)
    ramp = np.linspace(1.0, 0.6, photo.shape[1])[None, :, None]  # 왼쪽 1.0 → 오른쪽 0.6
    g = clean_photo((photo * ramp).astype(np.uint8)).image
    H, W = g.shape
    assert g.dtype == np.uint8 and g.ndim == 2
    assert g[H // 2 - 2 : H // 2 + 3, W // 4 : 3 * W // 4].min(axis=0).mean() < 110  # 가운데 가로선
    patch = g[H // 4 - 40 : H // 4 + 40, W // 4 : 3 * W // 4]  # 선이 없는 자리
    assert patch.mean() > 235 and patch.std() < 8


def test_binary_recipe_is_two_level():
    photo = on_desk(faded(sheet(), 0.35), QUAD)
    ramp = np.linspace(1.0, 0.6, photo.shape[1])[None, :, None]
    out = clean_photo((photo * ramp).astype(np.uint8), recipe="binary").image
    assert set(np.unique(out)) <= {0, 255}


def test_given_corners_skip_detection():
    r = clean_photo(on_desk(sheet(), QUAD), corners=QUAD)
    assert r.corners == QUAD and r.paper_found is True


def test_output_keeps_size_up_to_4096():
    assert max(clean_photo(sheet(6000, 4000)).image.shape) == 4096
    r = clean_photo(sheet(1600, 1200))
    assert max(r.image.shape) == 1600 and r.quality["low_res"] is True and r.quality["long_side"] == 1600


def test_dark_background_inverted():
    bp = 255 - sheet()
    bp[..., 0] = np.maximum(bp[..., 0], 120)  # 푸른 바탕에 흰 선
    r = clean_photo(bp)
    assert r.quality["inverted"] is True and np.median(r.image) > 200


def test_exif_orientation_applied(tmp_path):
    p = tmp_path / "rot.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # 오른쪽으로 90도
    Image.new("RGB", (400, 200), (200, 100, 50)).save(p, exif=exif)
    assert load_photo(p).shape[:2] == (400, 200)


def test_korean_path(tmp_path):
    p = tmp_path / "도면 사진.jpg"
    Image.new("RGB", (400, 200), (200, 100, 50)).save(p)
    assert load_photo(p).shape == (200, 400, 3)


def test_too_many_pixels_rejected(tmp_path, monkeypatch):
    p = tmp_path / "big.jpg"
    Image.new("RGB", (400, 200)).save(p)
    monkeypatch.setattr(scan_cleanup, "MAX_PIXELS", 1000)
    with pytest.raises(ValueError):
        load_photo(p)


@pytest.mark.parametrize("limit", [30_000, 70_000])  # 80,000화소 그림: 한도의 2배 넘음 / 1~2배 사이
def test_pillow_bomb_check_ends_as_value_error(tmp_path, monkeypatch, limit):
    p = tmp_path / "bomb.jpg"
    Image.new("RGB", (400, 200)).save(p)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", limit)  # scan_cleanup.MAX_PIXELS는 그대로
    with pytest.raises(ValueError):
        load_photo(p)


def test_not_an_image_rejected(tmp_path):
    p = tmp_path / "x.jpg"
    p.write_bytes(b"not an image")
    with pytest.raises(ValueError):
        load_photo(p)


def test_save_original_drops_metadata(tmp_path):
    p, out = tmp_path / "gps.jpg", tmp_path / "out.jpg"
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (37.0, 30.0, 0.0), 3: "E", 4: (127.0, 0.0, 0.0)}  # GPS
    Image.new("RGB", (400, 200), (200, 100, 50)).save(p, exif=exif)
    with Image.open(p) as src:
        assert len(src.getexif()) > 0  # 시험 전제: 원본에는 메타데이터가 있다
    save_original(load_photo(p), out)
    with Image.open(out) as saved:
        assert len(saved.getexif()) == 0 and saved.format == "JPEG"


def test_model_input_is_padded_square():
    assert pad_box(2000, 1414) == (0, 300, 2048, 1448)
    assert model_input(np.full((1414, 2000), 255, np.uint8)).size == (2048, 2048)
