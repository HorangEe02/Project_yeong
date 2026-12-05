"""배치를 흔든 도면 시트: 프리셋, 표제란·부품표·주기 문단·뷰 영역의 자리, 그리고 그 칸들. 단위 mm, 원점 좌하단."""

import random
from dataclasses import dataclass

from ezdxf import bbox

from cadset.synth.sheet import _SHEET, AREA_GAP, PARTS_COLS, Box, Sheet, _rect, _text

COLS4: tuple[tuple[str, float], ...] = (("NO", 12.0), ("PART NAME", 70.0), ("QTY", 15.0), ("MATERIAL", 43.0))
COLS5: tuple[tuple[str, float], ...] = (
    ("ITEM", 12.0), ("PART NO", 40.0), ("DESCRIPTION", 70.0), ("QTY", 14.0), ("REMARKS", 44.0)
)
NOTES_W, NOTES_H = 60.0, 20.0
NOTE_LINES: tuple[str, ...] = (
    "ALL DIMENSIONS IN MM",
    "REMOVE ALL BURRS",
    "BREAK SHARP EDGES 0.5",
    "GENERAL TOL. ISO 2768-m",
    "SURFACE Ra 3.2 UNLESS NOTED",
    "HEAT TREAT HRC 40-45",
    "PAINT AFTER ASSEMBLY",
)

_A3, _A2, _A2_PORTRAIT = Sheet(420.0, 297.0), Sheet(594.0, 420.0), Sheet(420.0, 594.0)
_ROW_A3, _ROW_A2 = (6.0, 7.0), (6.0, 8.0)


@dataclass(frozen=True)
class Layout:
    name: str
    sheet: Sheet
    title_anchor: str  # "br" | "bl" | "tr" | "tl" | "bc" | "bottom"
    title_style: str  # "grid" | "compact" | "strip" | "stack"
    title_w: tuple[float, float] | None  # None이면 테두리 안쪽 전폭
    title_h: tuple[float, float]
    parts_anchor: str  # "above_title" | "below_title" | "tr" | "tl" | "br" | "bl"
    parts_cols: tuple[tuple[str, float], ...]
    parts_w: tuple[float, float] | None  # None이면 표제란 폭
    parts_max_rows: int
    parts_header: str  # "top" | "bottom"
    row_h: tuple[float, float]


LAYOUTS: dict[str, Layout] = {
    lay.name: lay
    for lay in (
        Layout("br_grid", _A3, "br", "grid", (150, 200), (30, 40), "above_title", PARTS_COLS, None, 5, "bottom", _ROW_A3),
        Layout("bl_grid", _A3, "bl", "grid", (150, 200), (30, 40), "above_title", PARTS_COLS, None, 5, "bottom", _ROW_A3),
        Layout("br_compact", _A3, "br", "compact", (120, 170), (20, 26), "tr", COLS4, (120, 160), 7, "top", _ROW_A3),
        Layout("bottom_strip", _A3, "bottom", "strip", None, (14, 19), "tr", COLS4, (120, 160), 8, "top", _ROW_A3),
        Layout("tr_grid", _A3, "tr", "grid", (150, 200), (30, 40), "br", PARTS_COLS, (150, 190), 5, "bottom", _ROW_A3),
        Layout("a2_br_grid", _A2, "br", "grid", (170, 220), (40, 55), "above_title", COLS4, None, 10, "bottom", _ROW_A2),
        Layout("tl_grid", _A3, "tl", "grid", (150, 200), (30, 40), "below_title", PARTS_COLS, None, 5, "top", _ROW_A3),
        Layout("bc_compact", _A3, "bc", "compact", (120, 170), (20, 26), "tl", COLS4, (120, 160), 7, "top", _ROW_A3),
        Layout("a2_br_stack", _A2, "br", "stack", (60, 80), (110, 150), "bl", COLS5, (170, 220), 10, "bottom", _ROW_A2),
        Layout("a2_portrait_strip", _A2_PORTRAIT, "bottom", "strip", None, (16, 22), "tr", COLS5, (170, 220), 10, "top",
               _ROW_A2),
    )
}


@dataclass(frozen=True)
class Placed:
    title: Box
    parts: Box | None
    notes: Box | None
    area: Box  # 뷰를 둘 영역
    row_h: float


def _overlaps(a: Box, b: Box) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1


def _corner(anchor: str, f: Box, w: float, h: float) -> Box:
    """anchor "br" 같은 두 글자: 위(t)·아래(b), 왼(l)·오른(r). 닿는 변은 테두리 값을 그대로 쓴다."""
    x0, x1 = (f.x1 - w, f.x1) if anchor[1] == "r" else (f.x0, f.x0 + w)
    y0, y1 = (f.y0, f.y0 + h) if anchor[0] == "b" else (f.y1 - h, f.y1)
    return Box(x0, y0, x1, y1)


def _parts_box(anchor: str, f: Box, title: Box, w: float, h: float) -> Box:
    if anchor == "above_title":
        return Box(title.x0, title.y1, title.x1, title.y1 + h)
    if anchor == "below_title":
        return Box(title.x0, title.y0 - h, title.x1, title.y0)
    return _corner(anchor, f, w, h)


def _side(b: Box, f: Box) -> str:
    """위나 아래 변에 닿고 폭이 높이 이상이면 가로 띠, 아니면 닿은 쪽 세로 띠."""
    wide = b.x1 - b.x0 >= b.y1 - b.y0
    if wide and b.y0 == f.y0:
        return "bottom"
    if wide and b.y1 == f.y1:
        return "top"
    return "right" if b.x1 == f.x1 else "left"


def _gaps(lo: float, hi: float, spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out, at = [], lo
    for a, b in sorted(spans):
        if a > at:
            out.append((at, min(a, hi)))
        at = max(at, b)
    if hi > at:
        out.append((at, hi))
    return out


def _notes_box(f: Box, area: Box, held: list[tuple[Box, str]], rng: random.Random) -> Box | None:
    """잡힌 띠 안에서 표제란·부품표(최대 높이)와 AREA_GAP 떨어진 빈 자리. 60×20이 안 남으면 None."""
    g = AREA_GAP
    bands = {
        "bottom": Box(f.x0 + g, f.y0 + g, f.x1 - g, area.y0 - g),
        "top": Box(f.x0 + g, area.y1 + g, f.x1 - g, f.y1 - g),
        "left": Box(f.x0 + g, f.y0 + g, area.x0 - g, f.y1 - g),
        "right": Box(area.x1 + g, f.y0 + g, f.x1 - g, f.y1 - g),
    }
    free = []
    for side in dict.fromkeys(s for _, s in held):
        band = bands[side]
        hits = [b for b, _ in held if _overlaps(b, band)]
        if side in ("bottom", "top"):
            free += [Box(a, band.y0, c, band.y1) for a, c in _gaps(band.x0, band.x1, [(b.x0 - g, b.x1 + g) for b in hits])]
        else:
            free += [Box(band.x0, a, band.x1, c) for a, c in _gaps(band.y0, band.y1, [(b.y0 - g, b.y1 + g) for b in hits])]
    free = [r for r in free if r.x1 - r.x0 >= NOTES_W and r.y1 - r.y0 >= NOTES_H]
    if not free:
        return None
    r = rng.choice(free)
    x, y = rng.uniform(r.x0, r.x1 - NOTES_W), rng.uniform(r.y0, r.y1 - NOTES_H)
    return Box(x, y, x + NOTES_W, y + NOTES_H)


def place(layout: Layout, rng: random.Random, *, n_rows: int, has_notes: bool) -> Placed:
    """n_rows 0이면 부품표 없음. 뷰 영역은 n_rows와 무관하게 parts_max_rows 높이의 부품표를 비켜 잡는다."""
    if not 0 <= n_rows <= layout.parts_max_rows:
        raise ValueError(f"{layout.name}: n_rows must be 0..{layout.parts_max_rows}, got {n_rows}")
    s = layout.sheet
    f = Box(s.margin, s.margin, s.width - s.margin, s.height - s.margin)
    tw = rng.uniform(*layout.title_w) if layout.title_w else f.x1 - f.x0
    th = rng.uniform(*layout.title_h)
    if layout.title_anchor == "bottom":
        title = Box(f.x0, f.y0, f.x1, f.y0 + th)
    elif layout.title_anchor == "bc":
        cx = (f.x0 + f.x1) / 2 + rng.uniform(-30, 30)
        title = Box(cx - tw / 2, f.y0, cx + tw / 2, f.y0 + th)
    else:
        title = _corner(layout.title_anchor, f, tw, th)
    row_h = rng.uniform(*layout.row_h)
    pw = rng.uniform(*layout.parts_w) if layout.parts_w else title.x1 - title.x0
    parts_max = _parts_box(layout.parts_anchor, f, title, pw, (layout.parts_max_rows + 1) * row_h)
    parts = _parts_box(layout.parts_anchor, f, title, pw, (n_rows + 1) * row_h) if n_rows else None

    title_side = _side(title, f)
    held = [(title, title_side), (parts_max, title_side if layout.parts_anchor.endswith("_title") else _side(parts_max, f))]
    x0, y0, x1, y1 = f.x0 + AREA_GAP, f.y0 + AREA_GAP, f.x1 - AREA_GAP, f.y1 - AREA_GAP
    for b, side in held:
        if side == "bottom":
            y0 = max(y0, b.y1 + AREA_GAP)
        elif side == "top":
            y1 = min(y1, b.y0 - AREA_GAP)
        elif side == "left":
            x0 = max(x0, b.x1 + AREA_GAP)
        else:
            x1 = min(x1, b.x0 - AREA_GAP)
    area = Box(x0, y0, x1, y1)
    notes = _notes_box(f, area, held, rng) if has_notes else None
    return Placed(title, parts, notes, area, row_h)


def _fit_text(msp, s: str, x: float, y: float, height: float, max_w: float) -> None:
    """(x, y)에서 시작하는 글자. 오른쪽 끝이 x + max_w를 넘으면 그만큼 높이를 줄인다."""
    if not s:
        return
    _text(msp, s, x, y, height)
    e = msp[-1]  # _text는 엔티티를 돌려주지 않는다
    right = bbox.extents([e]).extmax.x - x
    if right > max_w:
        e.dxf.height = height * max_w / right


_FIXED = {"synthetic": "SYNTHETIC DRAWING", "sheet": "SHEET 1/1"}
# 양식마다 위에서부터 행, 행마다 칸 (폭 비율, 라벨, 값 키). 라벨이 빈 칸은 고정 문구다
_TITLE_ROWS: dict[str, tuple[tuple[tuple[float, str, str], ...], ...]] = {
    "grid": (
        ((1.0, "PART NAME", "part_name"),),
        ((0.5, "MATERIAL", "material"), (0.5, "SCALE", "scale")),
        ((0.5, "DRAWING NO", "drawing_no"), (0.5, "DATE", "date")),
        ((0.5, "", "synthetic"), (0.5, "", "sheet")),
    ),
    "compact": (
        ((1.0, "PART NAME", "part_name"),),
        ((1 / 3, "DRAWING NO", "drawing_no"), (1 / 3, "SCALE", "scale"), (1 / 3, "DATE", "date")),
    ),
    "strip": (
        (
            (0.30, "PART NAME", "part_name"),
            (0.15, "MATERIAL", "material"),
            (0.10, "SCALE", "scale"),
            (0.25, "DRAWING NO", "drawing_no"),
            (0.20, "DATE", "date"),
        ),
    ),
    "stack": tuple(
        ((1.0, label, key),)
        for label, key in (
            ("PART NAME", "part_name"), ("MATERIAL", "material"), ("SCALE", "scale"),
            ("DRAWING NO", "drawing_no"), ("DATE", "date"),
        )
    ),
}


def draw_title(msp, box: Box, style: str, fields: dict[str, str]) -> None:
    """라벨은 행 높이의 0.18배, 값은 0.35배에서 시작해 칸을 넘지 않을 때까지 줄인다."""
    rows = _TITLE_ROWS[style]
    values = {**_FIXED, **fields}
    rh = (box.y1 - box.y0) / len(rows)
    pad = 0.15 * min(rh, 10.0)
    _rect(msp, box)
    for i, cells in enumerate(rows):
        y = box.y1 - (i + 1) * rh
        if i:
            msp.add_line((box.x0, y + rh), (box.x1, y + rh), dxfattribs=_SHEET)
        x = box.x0
        for j, (frac, label, key) in enumerate(cells):
            w = frac * (box.x1 - box.x0)
            if j:
                msp.add_line((x, y), (x, y + rh), dxfattribs=_SHEET)
            if label:
                _fit_text(msp, label, x + pad, y + 0.70 * rh, 0.18 * rh, w - 2 * pad)
            _fit_text(msp, values[key], x + 2 * pad, y + 0.18 * rh, 0.35 * rh, w - 4 * pad)
            x += w


def draw_parts(msp, box: Box, cols, rows: list[tuple[str, ...]], header: str) -> None:
    """열 폭은 cols 비율대로. header "bottom"이면 머리행이 맨 아래고 항목이 위로 쌓인다."""
    n = len(rows) + 1
    rh = (box.y1 - box.y0) / n
    _rect(msp, box)
    for i in range(1, n):
        msp.add_line((box.x0, box.y0 + i * rh), (box.x1, box.y0 + i * rh), dxfattribs=_SHEET)
    total = sum(w for _, w in cols)
    widths = [(box.x1 - box.x0) * w / total for _, w in cols]
    x = box.x0
    for w in widths[:-1]:
        x += w
        msp.add_line((x, box.y0), (x, box.y1), dxfattribs=_SHEET)
    for i, row in enumerate([tuple(name for name, _ in cols), *rows]):
        y = box.y0 + (i if header == "bottom" else n - 1 - i) * rh
        x = box.x0
        for cell, w in zip(row, widths, strict=True):
            _fit_text(msp, cell, x + 0.3 * rh, y + 0.3 * rh, 0.4 * rh, w - 0.6 * rh)
            x += w


def draw_notes(msp, box: Box, rng: random.Random) -> None:
    """"NOTES:"와 번호 붙은 2~4줄, 글자 3.0 mm, 테두리 없음. 다섯 줄이 20 mm 안에 든다."""
    picked = rng.sample(NOTE_LINES, rng.randint(2, 4))
    for k, s in enumerate(["NOTES:", *(f"{i}. {line}" for i, line in enumerate(picked, start=1))]):
        _fit_text(msp, s, box.x0, box.y1 - 3.0 - 4.0 * k, 3.0, box.x1 - box.x0)
