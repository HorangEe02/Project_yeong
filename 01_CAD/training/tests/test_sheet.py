import ezdxf
import pytest

from cadset.synth.sheet import (
    PARTS_TABLE_MAX_ROWS,
    Box,
    Sheet,
    draw_parts_table,
    draw_title_block,
    drawing_area,
    to_coco_bbox,
)

FIELDS = {
    "part_name": "SHAFT",
    "material": "S45C",
    "drawing_no": "SYN-SHA-00000",
    "scale": "1:1",
    "date": "2020-01-01",
}


def overlaps(a: Box, b: Box) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1


def test_full_sheet_maps_to_full_image():
    assert to_coco_bbox(Box(0, 0, 420, 297), Sheet(), 2000, 1414) == pytest.approx((0, 0, 2000, 1414))


def test_bottom_right_quadrant_flips_y():
    assert to_coco_bbox(Box(210, 0, 420, 148.5), Sheet(), 2000, 1414) == pytest.approx((1000, 707, 1000, 707))


def test_title_block_is_bottom_right_inside_margin():
    t = draw_title_block(ezdxf.new().modelspace(), Sheet(), FIELDS)
    assert (t.x1, t.y0) == (410, 10)
    assert (t.x1 - t.x0, t.y1 - t.y0) == (180, 40)


def test_parts_table_sits_on_title_block():
    msp = ezdxf.new().modelspace()
    t = draw_title_block(msp, Sheet(), FIELDS)
    p = draw_parts_table(msp, Sheet(), [("1", "SHAFT", "S45C"), ("2", "KEY", "SS400")])
    assert p.y0 == t.y1 and (p.x0, p.x1) == (t.x0, t.x1) and p.y1 > p.y0


def test_drawing_area_excludes_tables():
    s = Sheet()
    msp = ezdxf.new().modelspace()
    title = draw_title_block(msp, s, FIELDS)
    biggest = draw_parts_table(msp, s, [("1", "X", "S45C")] * PARTS_TABLE_MAX_ROWS)
    plain, with_table = drawing_area(s, False), drawing_area(s, True)
    assert plain != with_table
    for area in (plain, with_table):
        assert not overlaps(area, title)
        assert s.margin < area.x0 < area.x1 < s.width - s.margin
        assert s.margin < area.y0 < area.y1 < s.height - s.margin
    assert not overlaps(with_table, biggest)


def test_parts_table_rejects_too_many_rows():
    with pytest.raises(ValueError):
        draw_parts_table(ezdxf.new().modelspace(), Sheet(), [("1", "X", "S45C")] * (PARTS_TABLE_MAX_ROWS + 1))
