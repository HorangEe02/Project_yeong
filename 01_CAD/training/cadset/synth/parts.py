"""부품 투상 뷰와 치수. 유형마다 함수 하나를 _FAMILIES에 등록한다."""

import random
from typing import Callable

from ezdxf import bbox

from cadset.synth.sheet import LAYER_DIM, LAYER_PART, Box

_PART = {"layer": LAYER_PART}
_DIM_STYLE = {
    "dimtxt": 3.5,  # 문자 높이
    "dimasz": 3.0,  # 화살표
    "dimexe": 1.5,
    "dimexo": 1.0,
    "dimgap": 1.0,
    "dimtad": 1,  # 문자를 치수선 위에
    "dimdec": 0,
    "dimtih": 0,
    "dimtoh": 0,
}


def view_box(entities) -> Box:
    """그린 엔티티(렌더링된 치수 블록과 글자 포함)를 감싸는 최소 상자."""
    b = bbox.extents(entities)
    return Box(b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y)


def linear_dim(msp, base, p1, p2, angle: float = 0.0, text: str = "<>"):
    d = msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=angle, text=text, override=_DIM_STYLE, dxfattribs={"layer": LAYER_DIM})
    d.render()
    return d.dimension


def diameter_dim(msp, center, radius: float, angle: float):
    d = msp.add_diameter_dim(center=center, radius=radius, angle=angle, override=_DIM_STYLE, dxfattribs={"layer": LAYER_DIM})
    d.render()
    return d.dimension


def _shaft(msp, rng: random.Random, area: Box) -> list[Box]:
    """정면도(단 2~4개, 길이·지름 치수)와 측면도(동심원, 바깥 지름 치수)."""
    n = rng.randint(2, 4)
    dias = rng.sample(range(15, 65, 5), n)
    lens = [rng.randrange(20, 65, 5) for _ in range(n)]
    length, dmax = sum(lens), max(dias)
    # 치수가 차지하는 띠: 위 사슬 치수·아래 전장 치수 각 16, 뷰 사이 30, 측면도 지름 문자 오른쪽 12
    slack_x = area.x1 - area.x0 - (length + 30 + dmax + 12)
    slack_y = area.y1 - area.y0 - (dmax + 32)
    if slack_x < 0 or slack_y < 0:
        raise ValueError(f"drawing area too small for shaft: {area}")
    x0 = area.x0 + rng.uniform(0, slack_x)
    cy = area.y0 + 16 + dmax / 2 + rng.uniform(0, slack_y)

    xs = [x0]
    for step in lens:
        xs.append(xs[-1] + step)
    top = [p for i, d in enumerate(dias) for p in ((xs[i], cy + d / 2), (xs[i + 1], cy + d / 2))]
    front = [msp.add_lwpolyline(top + [(x, 2 * cy - y) for x, y in reversed(top)], close=True, dxfattribs=_PART)]
    for i in range(1, n):  # 단 어깨선
        h = min(dias[i - 1], dias[i]) / 2
        front.append(msp.add_line((xs[i], cy - h), (xs[i], cy + h), dxfattribs=_PART))
    front.append(msp.add_line((x0 - 3, cy), (xs[-1] + 3, cy), dxfattribs=_PART))  # 중심선
    for i, d in enumerate(dias):
        xa, xb, yt = xs[i], xs[i + 1], cy + d / 2
        front.append(linear_dim(msp, ((xa + xb) / 2, cy + dmax / 2 + 8), (xa, yt), (xb, yt)))
        front.append(linear_dim(msp, ((xa + xb) / 2, cy), (xa + lens[i] / 2, cy - d / 2), (xa + lens[i] / 2, yt), angle=90, text=f"%%c{d}"))
    front.append(linear_dim(msp, (x0 + length / 2, cy - dmax / 2 - 10), (x0, cy - dias[0] / 2), (xs[-1], cy - dias[-1] / 2)))

    cx = xs[-1] + 30 + dmax / 2
    side = [msp.add_circle((cx, cy), d / 2, dxfattribs=_PART) for d in sorted(set(dias))]
    side.append(diameter_dim(msp, (cx, cy), dmax / 2, angle=225))  # 문자가 오른쪽 위로 나간다

    boxes = [view_box(front), view_box(side)]
    for b in boxes:
        assert area.x0 <= b.x0 and b.x1 <= area.x1 and area.y0 <= b.y0 and b.y1 <= area.y1, (b, area)
    return boxes


_FAMILIES: dict[str, Callable[[object, random.Random, Box], list[Box]]] = {
    "shaft": _shaft,
}


def draw_part(msp, family: str, rng: random.Random, area: Box) -> list[Box]:
    """치수가 붙은 투상 뷰마다 Box 하나(뷰 형상과 치수선·치수 문자를 모두 감싸는 최소 상자)."""
    try:
        draw = _FAMILIES[family]
    except KeyError:
        raise ValueError(f"unknown part family: {family!r}") from None
    return draw(msp, rng, area)
