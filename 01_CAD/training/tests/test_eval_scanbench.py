import sys
from collections import Counter
from pathlib import Path

import cv2
import ezdxf
import numpy as np
import pytest
from PIL import Image

from cadset.manifest import ManifestRow
from cadset.synth.generate import _render, new_document
from cadset.synth.parts import diameter_dim, linear_dim
from cadset.synth.sheet import LAYER_PART, Sheet
from cadset.taxonomy import SYNTH_FAMILIES
from evalkit.scanbench import gt_line_render, gt_tokens, line_scores, make_photo, select_sheets, to_gt_frame

_APP = str(Path(__file__).resolve().parents[2] / "app")
if _APP not in sys.path:
    sys.path.insert(0, _APP)

from core.scan_cleanup import clean_photo, model_input  # noqa: E402
from core.scan_verify import binarize, line_overlap  # noqa: E402


def hline(h, w, y, x0=100, x1=None):
    m = np.zeros((h, w), bool)
    m[y - 1:y + 2, x0:(w - 100 if x1 is None else x1)] = True
    return m


def blob(cx, cy, r, shape=(1414, 2000)):
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    return (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r


def ink(png_path):
    return np.asarray(Image.open(png_path).convert("L")) < 128


def unwarp_gray(photo, corners):
    dst = np.float32([[0, 0], [2000, 0], [2000, 1414], [0, 1414]])
    m = cv2.getPerspectiveTransform(np.float32(corners), dst)
    return cv2.warpPerspective(np.asarray(photo.convert("L")), m, (2000, 1414), flags=cv2.INTER_LINEAR)


@pytest.fixture
def sheet_img():
    a = np.full((1414, 2000, 3), 255, np.uint8)
    a[40:43, 40:1960] = a[1371:1374, 40:1960] = 0
    a[40:1374, 40:43] = a[40:1374, 1957:1960] = 0
    a[703:712, 200:1800] = 0
    return Image.fromarray(a)


def test_gt_tokens_reads_text_and_drawn_dimensions(tmp_path):
    doc = new_document()
    msp = doc.modelspace()
    msp.add_text("DRAWING NO")
    msp.add_text("SYN-ADA-00001")
    msp.add_text("%%c25 H7")
    msp.add_mtext("NOTE 2X R3")
    linear_dim(msp, base=(0, 10), p1=(0, 0), p2=(60, 0))
    diameter_dim(msp, center=(0, 0), radius=50, angle=45)
    doc.saveas(tmp_path / "t.dxf")
    assert gt_tokens(tmp_path / "t.dxf") == Counter(
        {"SYN-ADA-00001": 1, "Ø25": 1, "H7": 1, "2X": 1, "R3": 1, "60": 1, "Ø100": 1}
    )


def test_gt_line_render_drops_text_only(tmp_path):
    doc = new_document()
    msp = doc.modelspace()
    msp.add_text("DRAWING NO")
    msp.add_text("SYN-ADA-00001")
    msp.add_text("%%c25 H7")
    msp.add_mtext("NOTE 2X R3")
    linear_dim(msp, base=(0, 10), p1=(0, 0), p2=(60, 0))
    diameter_dim(msp, center=(0, 0), radius=50, angle=45)
    msp.add_line((100, 100), (300, 100), dxfattribs={"layer": LAYER_PART})
    dxf = tmp_path / "t.dxf"
    doc.saveas(dxf)
    _render(doc, Sheet(), tmp_path / "full.png", 2000)
    gt_line_render(dxf, tmp_path / "lines.png")
    full, lines = ink(tmp_path / "full.png"), ink(tmp_path / "lines.png")
    assert lines.shape == (1414, 2000) and (lines & ~full).sum() == 0 and 0 < lines.sum() < full.sum()


def test_select_sheets_is_even_and_stable():
    rows = []
    for f in SYNTH_FAMILIES:
        for i in range(5):
            rows.append(ManifestRow("", "synth", f"{f}_{i:05d}", "", "own", f, "", "test", f, ""))
        for i in range(3):  # train 행은 source_id가 더 작아도 뽑히면 안 된다
            rows.append(ManifestRow("", "synth", f"{f}!{i}", "", "own", f, "", "train", f, ""))
    rows = rows[::-1]
    picked = select_sheets(rows, per_family=3)
    assert len(picked) == 39 and Counter(r.raw_label for r in picked) == Counter({f: 3 for f in SYNTH_FAMILIES})
    assert [r.source_id for r in picked if r.raw_label == "adapter"] == ["adapter_00000", "adapter_00001", "adapter_00002"]
    assert select_sheets(list(reversed(rows)), per_family=3) == picked


def test_make_photo_is_deterministic(sheet_img):
    a, ca = make_photo(sheet_img, "medium", "adapter_00001")
    b, cb = make_photo(sheet_img, "medium", "adapter_00001")
    assert a.size == (3000, 2250) and a.mode == "RGB" and ca == cb and np.array_equal(np.asarray(a), np.asarray(b))
    assert len(ca) == 4 and all(0 <= x <= 3000 and 0 <= y <= 2250 for x, y in ca)
    assert not np.array_equal(np.asarray(a), np.asarray(make_photo(sheet_img, "medium", "adapter_00002")[0]))


def test_levels_get_harder(sheet_img):
    def ratio(level):
        g = unwarp_gray(*make_photo(sheet_img, level, "k"))
        return np.median(g[707, 500:1500]) / np.median(g[680, 500:1500])

    r = [ratio(lv) for lv in ("none", "mild", "medium", "strong")]
    assert r == sorted(r) and r[0] < 0.15 and r[3] > 0.6


def test_to_gt_frame_undoes_a_wrong_quad(sheet_img):
    photo, true = make_photo(sheet_img, "none", "k")
    bgr = np.asarray(photo)[..., ::-1]
    auto = [[x + 12, y - 9] for x, y in true]
    clean = clean_photo(bgr, corners=auto).image
    back = to_gt_frame(clean, auto, true, (2000, 1414))
    r, p = line_overlap(binarize(np.asarray(sheet_img.convert("L"))), binarize(back))
    assert back.shape == (1414, 2000) and r >= 0.98 and p >= 0.98


def test_to_gt_frame_from_padded_input(sheet_img):
    photo, true = make_photo(sheet_img, "none", "k")
    clean = clean_photo(np.asarray(photo)[..., ::-1], corners=true).image
    back = to_gt_frame(np.asarray(model_input(clean)), true, true, (2000, 1414), pad_from=(clean.shape[1], clean.shape[0]))
    r, p = line_overlap(binarize(np.asarray(sheet_img.convert("L"))), binarize(back))
    assert r >= 0.98 and p >= 0.98


def test_line_scores_ignore_text_font():
    lines = hline(1414, 2000, 700)
    glyph = blob(300, 300, 20)
    other_font = blob(304, 303, 18)
    assert line_scores(lines | glyph, lines, lines | other_font) == (1.0, 1.0)


def test_line_scores_extra_missing_blank():
    lines = hline(1414, 2000, 700) | hline(1414, 2000, 900)
    r, p = line_scores(lines, lines, lines | hline(1414, 2000, 1200))
    assert r == 1.0 and p < 0.8
    r, p = line_scores(lines, lines, hline(1414, 2000, 700))
    assert r < 0.6 and p == 1.0
    assert line_scores(lines, lines, np.zeros((1414, 2000), bool)) == (0.0, 0.0)
