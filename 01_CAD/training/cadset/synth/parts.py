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



def _overlaps(a: Box, b: Box) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1


def place_views(views: list[list], rng: random.Random, area: Box) -> list[Box]:
    """뷰들을 잰 상자 그대로 한 덩어리로 area 안 무작위 위치로 옮긴다. 들어가지 않으면 ValueError."""
    boxes = [view_box(v) for v in views]
    for i, a in enumerate(boxes):
        if any(_overlaps(a, b) for b in boxes[i + 1 :]):
            raise ValueError(f"views overlap: {boxes}")
    u = Box(min(b.x0 for b in boxes), min(b.y0 for b in boxes), max(b.x1 for b in boxes), max(b.y1 for b in boxes))
    slack_x = (area.x1 - area.x0) - (u.x1 - u.x0)
    slack_y = (area.y1 - area.y0) - (u.y1 - u.y0)
    if slack_x < 0 or slack_y < 0:
        raise ValueError(f"views {u} do not fit drawing area {area}")
    dx = area.x0 - u.x0 + rng.uniform(0, slack_x)
    dy = area.y0 - u.y0 + rng.uniform(0, slack_y)
    for view in views:
        for e in view:
            e.translate(dx, dy, 0)  # DIMENSION은 렌더링된 블록까지 함께 옮겨진다
    return [Box(b.x0 + dx, b.y0 + dy, b.x1 + dx, b.y1 + dy) for b in boxes]


def _shaft(msp, rng: random.Random) -> list[list]:
    """정면도(단 2~4개, 길이·지름 치수)와 측면도(동심원, 바깥 지름 치수). 중심 (0, 0) 기준."""
    n = rng.randint(2, 4)
    dias = rng.sample(range(15, 65, 5), n)
    lens = [rng.randrange(20, 65, 5) for _ in range(n)]
    length, dmax = sum(lens), max(dias)

    xs = [0.0]
    for step in lens:
        xs.append(xs[-1] + step)
    top = [p for i, d in enumerate(dias) for p in ((xs[i], d / 2), (xs[i + 1], d / 2))]
    front = [msp.add_lwpolyline(top + [(x, -y) for x, y in reversed(top)], close=True, dxfattribs=_PART)]
    for i in range(1, n):  # 단 어깨선
        h = min(dias[i - 1], dias[i]) / 2
        front.append(msp.add_line((xs[i], -h), (xs[i], h), dxfattribs=_PART))
    front.append(msp.add_line((-3, 0), (length + 3, 0), dxfattribs=_PART))  # 중심선
    for i, d in enumerate(dias):
        xa, xb, xm = xs[i], xs[i + 1], (xs[i] + xs[i + 1]) / 2
        front.append(linear_dim(msp, (xm, dmax / 2 + 8), (xa, d / 2), (xb, d / 2)))
        front.append(linear_dim(msp, (xm, 0), (xm, -d / 2), (xm, d / 2), angle=90, text=f"%%c{d}"))
    front.append(linear_dim(msp, (length / 2, -dmax / 2 - 10), (0, -dias[0] / 2), (length, -dias[-1] / 2)))

    cx = length + 30 + dmax / 2
    side = [msp.add_circle((cx, 0), d / 2, dxfattribs=_PART) for d in sorted(set(dias))]
    side.append(diameter_dim(msp, (cx, 0), dmax / 2, angle=225))  # 문자가 오른쪽 위로 나간다
    return [front, side]


# 유형 함수는 뷰마다 엔티티 목록을 돌려준다. 위치는 place_views가 잰 상자로 정한다.
_FAMILIES: dict[str, Callable[[object, random.Random], list[list]]] = {
    "shaft": _shaft,
}


def draw_part(msp, family: str, rng: random.Random, area: Box) -> list[Box]:
    """치수가 붙은 투상 뷰마다 Box 하나(뷰 형상과 치수선·치수 문자를 모두 감싸는 최소 상자)."""
    try:
        draw = _FAMILIES[family]
    except KeyError:
        raise ValueError(f"unknown part family: {family!r}") from None
    return place_views(draw(msp, rng), rng, area)
