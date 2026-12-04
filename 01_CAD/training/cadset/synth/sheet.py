"""도면 시트: 좌표 변환, 테두리, 표제란, 부품표, 뷰 영역. 단위 mm, 원점 좌하단."""

from dataclasses import dataclass

LAYER_SHEET = "SHEET"  # 테두리, 표제란, 부품표와 그 글자
LAYER_PART = "PART"  # 부품 형상
LAYER_DIM = "DIM"  # 치수

TITLE_W, TITLE_H = 180.0, 40.0
TITLE_ROW_H = 10.0
PARTS_ROW_H = 7.0
PARTS_TABLE_MAX_ROWS = 5  # 머리행 제외
PARTS_TABLE_MAX_H = (PARTS_TABLE_MAX_ROWS + 1) * PARTS_ROW_H
PARTS_COLS: tuple[tuple[str, float], ...] = (("ITEM", 20.0), ("DESCRIPTION", 100.0), ("MATERIAL", 60.0))
AREA_GAP = 5.0  # 뷰 영역과 테두리·표 사이 띄움

_SHEET = {"layer": LAYER_SHEET}


@dataclass(frozen=True)
class Box:
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass(frozen=True)
class Sheet:
    width: float = 420.0  # A3 가로
    height: float = 297.0
    margin: float = 10.0


def to_coco_bbox(box: Box, sheet: Sheet, img_w: int, img_h: int) -> tuple[float, float, float, float]:
    """[x, y, w, h] 픽셀, 원점 좌상단."""
    sx, sy = img_w / sheet.width, img_h / sheet.height
    return box.x0 * sx, (sheet.height - box.y1) * sy, (box.x1 - box.x0) * sx, (box.y1 - box.y0) * sy


def _rect(msp, b: Box) -> None:
    msp.add_lwpolyline([(b.x0, b.y0), (b.x1, b.y0), (b.x1, b.y1), (b.x0, b.y1)], close=True, dxfattribs=_SHEET)


def _text(msp, s: str, x: float, y: float, height: float) -> None:
    # style을 명시해야 ezdxf.bbox가 글꼴을 찾는다(없으면 "txt"로 잰다)
    msp.add_text(s, dxfattribs={**_SHEET, "height": height, "style": "Standard"}).set_placement((x, y))


def draw_frame(msp, sheet: Sheet) -> None:
    m = sheet.margin
    _rect(msp, Box(m, m, sheet.width - m, sheet.height - m))


def draw_title_block(msp, sheet: Sheet, fields: dict[str, str]) -> Box:
    """우하단, 180×40. 위에서부터 PART NAME / MATERIAL·SCALE / DRAWING NO·DATE / 고정 문구."""
    x1, y0 = sheet.width - sheet.margin, sheet.margin
    b = Box(x1 - TITLE_W, y0, x1, y0 + TITLE_H)
    _rect(msp, b)
    xm = b.x0 + TITLE_W / 2
    for i in (1, 2, 3):
        y = y0 + i * TITLE_ROW_H
        msp.add_line((b.x0, y), (x1, y), dxfattribs=_SHEET)
    msp.add_line((xm, y0), (xm, y0 + 3 * TITLE_ROW_H), dxfattribs=_SHEET)
    cells = [
        (3, b.x0, "PART NAME", fields["part_name"]),
        (2, b.x0, "MATERIAL", fields["material"]),
        (2, xm, "SCALE", fields["scale"]),
        (1, b.x0, "DRAWING NO", fields["drawing_no"]),
        (1, xm, "DATE", fields["date"]),
        (0, b.x0, "", "SYNTHETIC DRAWING"),
        (0, xm, "", "SHEET 1/1"),
    ]
    for row, x, label, value in cells:
        y = y0 + row * TITLE_ROW_H
        if label:
            _text(msp, label, x + 1.5, y + 7.0, 1.8)
        _text(msp, value, x + 3.0, y + 1.8, 3.5)
    return b


def draw_parts_table(msp, sheet: Sheet, rows: list[tuple[str, str, str]]) -> Box:
    """표제란 바로 위, 같은 폭. 머리행이 맨 아래, 항목은 위로 쌓인다."""
    if len(rows) > PARTS_TABLE_MAX_ROWS:
        raise ValueError(f"parts table holds at most {PARTS_TABLE_MAX_ROWS} rows, got {len(rows)}")
    x1 = sheet.width - sheet.margin
    y0 = sheet.margin + TITLE_H
    b = Box(x1 - TITLE_W, y0, x1, y0 + (len(rows) + 1) * PARTS_ROW_H)
    _rect(msp, b)
    for i in range(1, len(rows) + 1):
        y = y0 + i * PARTS_ROW_H
        msp.add_line((b.x0, y), (x1, y), dxfattribs=_SHEET)
    x = b.x0
    for _, w in PARTS_COLS[:-1]:
        x += w
        msp.add_line((x, y0), (x, b.y1), dxfattribs=_SHEET)
    header = tuple(name for name, _ in PARTS_COLS)
    for i, row in enumerate([header, *rows]):
        x = b.x0
        for cell, (_, w) in zip(row, PARTS_COLS):
            _text(msp, cell, x + 2.0, y0 + i * PARTS_ROW_H + 2.0, 3.0)
            x += w
    return b


def drawing_area(sheet: Sheet, has_parts_table: bool) -> Box:
    """뷰를 그려도 되는 영역: 테두리 안, 표제란(과 최대 높이 부품표) 위."""
    m = sheet.margin
    tables_top = m + TITLE_H + (PARTS_TABLE_MAX_H if has_parts_table else 0.0)
    return Box(m + AREA_GAP, tables_top + AREA_GAP, sheet.width - m - AREA_GAP, sheet.height - m - AREA_GAP)
