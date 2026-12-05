"""부품 투상 뷰와 치수. 유형마다 함수 하나를 _FAMILIES에 등록한다."""

import math
import random
from typing import Callable

from ezdxf import bbox
from ezdxf.enums import TextEntityAlignment

from cadset.synth.sheet import LAYER_DIM, LAYER_PART, Box

# 조립 유형의 부품표 항목. i번째 이름이 도면의 i번 풍선이 가리키는 부품이다
ASSEMBLY_ITEMS: dict[str, tuple[str, ...]] = {
    "shaft_assembly": ("SHAFT", "BEARING", "GEAR", "KEY"),
    "flange_coupling": ("FLANGE HUB", "BOLT", "NUT", "SHAFT"),
    "valve_body": ("BODY", "BONNET", "DISC", "STEM"),
    "bracket_mount": ("BASE BRACKET", "PIN", "ROD END", "BOLT"),
}
ASSEMBLY_FAMILIES: frozenset[str] = frozenset(ASSEMBLY_ITEMS)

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


def diameter_dim(msp, center, radius: float, angle: float, text: str = "<>"):
    d = msp.add_diameter_dim(
        center=center, radius=radius, angle=angle, text=text, override=_DIM_STYLE, dxfattribs={"layer": LAYER_DIM}
    )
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


_B90 = math.tan(math.pi / 8)  # LWPOLYLINE 볼록도: 반시계 90° 호 (음수면 시계)


def _line(msp, a, b):
    return msp.add_line(a, b, dxfattribs=_PART)


def _circle(msp, c, r: float):
    return msp.add_circle(c, r, dxfattribs=_PART)


def _rect(msp, x0, y0, x1, y1):
    return msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs=_PART)


def _poly(msp, pts, close: bool = True):
    """(x, y) 또는 볼록도가 붙은 (x, y, b) 점들."""
    return msp.add_lwpolyline([(*p, 0)[:3] for p in pts], format="xyb", close=close, dxfattribs=_PART)


def _section(msp, top) -> list:
    """축 위쪽 단면 윤곽 top과 축에 대칭인 아래쪽 윤곽. 가운데 구멍이 있는 회전체 단면."""
    return [_poly(msp, top), _poly(msp, [(x, -y) for x, y in top])]


def _ring(c, r: float, n: int, phase: float = 0.0) -> list[tuple[float, float]]:
    return [(c[0] + r * math.cos(phase + 2 * math.pi * k / n), c[1] + r * math.sin(phase + 2 * math.pi * k / n)) for k in range(n)]


def _cross(msp, c, rx: float, ry: float) -> list:
    """중심선 한 쌍, 형상 밖으로 3 mm 나온다."""
    return [_line(msp, (c[0] - rx - 3, c[1]), (c[0] + rx + 3, c[1])), _line(msp, (c[0], c[1] - ry - 3), (c[0], c[1] + ry + 3))]


def _keyed_bore(msp, c, d: float):
    """키홈 있는 구멍(폭 d/4, 깊이 d/8, 위쪽)."""
    r, b = d / 2, d / 4
    y1 = math.sqrt(r * r - b * b / 4)
    long_arc = 2 * math.pi - 2 * math.asin(b / d)
    pts = [(-b / 2, y1), (-b / 2, r + d / 8), (b / 2, r + d / 8), (b / 2, y1, -math.tan(long_arc / 4))]
    return _poly(msp, [(c[0] + p[0], c[1] + p[1], *p[2:]) for p in pts])


def _hex(msp, c, r: float):
    return _poly(msp, _ring(c, r, 6))


def _balloons(msp, family: str, cx: float, y: float, targets) -> list:
    """조립도 부품 번호 1, 2, ...: 높이 y에 cx를 가운데로 14 mm 간격으로 늘어선 원과, 부품을 가리키는 지시선.
    targets[i]는 ASSEMBLY_ITEMS[family][i]를 가리킨다. 개수가 다르면 ValueError."""
    dim = {"layer": LAYER_DIM}
    out = []
    for i, (_, to) in enumerate(zip(ASSEMBLY_ITEMS[family], targets, strict=True)):
        at = (cx + 14 * (i - (len(targets) - 1) / 2), y)
        ux, uy = to[0] - at[0], to[1] - at[1]
        k = 4.5 / math.hypot(ux, uy)
        text = msp.add_text(str(i + 1), dxfattribs={**dim, "height": 3.5, "style": "Standard"})
        text.set_placement(at, align=TextEntityAlignment.MIDDLE_CENTER)
        out += [msp.add_circle(at, 4.5, dxfattribs=dim), text, msp.add_line((at[0] + ux * k, at[1] + uy * k), to, dxfattribs=dim)]
    return out


def _row(views: list[list], gap: float = 15.0) -> list[list]:
    """뷰를 잰 상자대로 왼쪽부터 gap 띄워 가로로 늘어놓는다. 세로 위치(투상 정렬)는 그대로 둔다."""
    x = view_box(views[0]).x1
    for view in views[1:]:
        b = view_box(view)
        for e in view:
            e.translate(x + gap - b.x0, 0, 0)
        x += gap + b.x1 - b.x0
    return views


def _flange(msp, rng: random.Random) -> list[list]:
    """정면도(바깥지름, 허브, 보어, PCD 원 위 볼트 구멍 n개)와 측단면도(플랜지 두께, 허브)."""
    D = rng.randrange(90, 151, 5)
    h = rng.choice([x for x in (9, 11, 14, 18) if x <= D / 8])
    n = rng.choice((4, 6, 8))
    pcd = D - 2 * h - rng.randrange(4, 11, 2)
    d = rng.randrange(15, round(D * 0.3) + 1, 5)
    dh = round((d + pcd - h) / 2)
    t = rng.randrange(12, 25, 2)
    L = t + rng.randrange(10, 31, 5)

    front = [_circle(msp, (0, 0), r) for r in (D / 2, dh / 2, d / 2, pcd / 2)]
    front += [_circle(msp, c, h / 2) for c in _ring((0, 0), pcd / 2, n)]
    front += _cross(msp, (0, 0), D / 2, D / 2)
    front.append(diameter_dim(msp, (0, 0), D / 2, angle=225))
    front.append(linear_dim(msp, (0, -D / 2 - 10), (-pcd / 2, 0), (pcd / 2, 0), text=f"PCD {pcd}"))
    hole = _ring((0, 0), pcd / 2, n)[n * 3 // 8]  # 왼쪽 위 구멍: 문자가 바깥지름 치수와 반대쪽으로 나간다
    front.append(diameter_dim(msp, hole, h / 2, angle=315, text=f"Ø{h} x{n}"))

    side = _section(msp, [(0, d / 2), (0, D / 2), (t, D / 2), (t, dh / 2), (L, dh / 2), (L, d / 2)])
    for y in (pcd / 2 - h / 2, pcd / 2 + h / 2, -pcd / 2 - h / 2, -pcd / 2 + h / 2):
        side.append(_line(msp, (0, y), (t, y)))
    side.append(_line(msp, (-3, 0), (L + 3, 0)))
    side.append(linear_dim(msp, (t / 2, D / 2 + 8), (0, D / 2), (t, D / 2)))
    side.append(linear_dim(msp, (L / 2, -D / 2 - 10), (0, -D / 2), (L, -dh / 2)))
    side.append(linear_dim(msp, (L + 10, 0), (L, -dh / 2), (L, dh / 2), angle=90, text=f"%%c{dh}"))
    return _row([front, side])


def _housing(msp, rng: random.Random) -> list[list]:
    """정면도(받침 다리와 볼트 구멍, 축 높이의 보어를 감싼 둥근 보스)와 평면도(다리 볼트 구멍 2개, 보스 폭)."""
    hb = rng.randrange(12, 21, 2)
    d = rng.randrange(25, 46, 5)
    R = d / 2 + rng.randrange(8, 15, 2)
    H = hb + R + rng.randrange(0, 11, 5)
    hole = rng.choice((9, 11, 14))
    e = rng.randrange(10, 15, 2)
    W = round(2 * (R + e + hole / 2 + 4)) + rng.randrange(0, 21, 10)
    B = rng.randrange(40, 71, 5)
    xh = W / 2 - e

    front = [_poly(msp, [(-W / 2, 0), (W / 2, 0), (W / 2, hb), (R, hb), (R, H, 1), (-R, H), (-R, hb), (-W / 2, hb)])]
    front.append(_circle(msp, (0, H), d / 2))
    front += _cross(msp, (0, H), R, R)
    for x in (-xh, xh):
        front += [_line(msp, (x - hole / 2, 0), (x - hole / 2, hb)), _line(msp, (x + hole / 2, 0), (x + hole / 2, hb))]
        front.append(_line(msp, (x, -3), (x, hb + 3)))
    front.append(linear_dim(msp, (0, -12), (-W / 2, 0), (W / 2, 0)))
    front.append(linear_dim(msp, (-W / 2 - 10, H / 2), (-W / 2, 0), (-R, H), angle=90))
    front.append(diameter_dim(msp, (0, H), d / 2, angle=225))

    top = [_rect(msp, -W / 2, -B / 2, W / 2, B / 2), _line(msp, (-R, -B / 2), (-R, B / 2)), _line(msp, (R, -B / 2), (R, B / 2))]
    for x in (-xh, xh):
        top.append(_circle(msp, (x, 0), hole / 2))
        top += _cross(msp, (x, 0), hole / 2, hole / 2)
    top.append(linear_dim(msp, (0, -B / 2 - 10), (-xh, 0), (xh, 0)))
    top.append(linear_dim(msp, (W / 2 + 10, 0), (W / 2, -B / 2), (W / 2, B / 2), angle=90))
    return _row([front, top])


def _bracket(msp, rng: random.Random) -> list[list]:
    """측면도(L자 굽힘과 안·바깥 굽힘 호, 양쪽 다리 구멍 단면, 리브)와 평면도(굽힘선, 수평 다리 구멍 2개)."""
    a = rng.randrange(60, 101, 10)
    b = rng.randrange(50, 91, 10)
    t = rng.choice((4, 5, 6, 8))
    r = t * rng.choice((1, 1.5, 2))
    w = rng.randrange(40, 71, 10)
    hole = rng.choice((7, 9, 11))
    k = r + t  # 굽힘이 끝나는 곳
    xh, yh = (k + a) / 2, (k + b) / 2

    side = [_poly(msp, [(a, 0), (k, 0, -_B90), (0, k), (0, b), (t, b), (t, k, _B90), (k, t), (a, t)])]
    side += [_line(msp, (xh - hole / 2, 0), (xh - hole / 2, t)), _line(msp, (xh + hole / 2, 0), (xh + hole / 2, t))]
    side += [_line(msp, (0, yh - hole / 2), (t, yh - hole / 2)), _line(msp, (0, yh + hole / 2), (t, yh + hole / 2))]
    side += [_line(msp, (xh, -3), (xh, t + 3)), _line(msp, (-3, yh), (t + 3, yh))]
    if rng.random() < 0.5:  # 리브
        side.append(_line(msp, (t, k + (b - k) * 0.45), (k + (a - k) * 0.45, t)))
    side.append(linear_dim(msp, (a / 2, -10), (0, k), (a, 0)))
    side.append(linear_dim(msp, (-10, b / 2), (k, 0), (0, b), angle=90))
    side.append(linear_dim(msp, (t / 2, b + 8), (0, b), (t, b)))

    top = [_rect(msp, 0, -w / 2, a, w / 2), _line(msp, (t, -w / 2), (t, w / 2)), _line(msp, (k, -w / 2), (k, w / 2))]
    for y in (-w / 4, w / 4):
        top.append(_circle(msp, (xh, y), hole / 2))
        top += _cross(msp, (xh, y), hole / 2, hole / 2)
    top.append(linear_dim(msp, (a + 10, 0), (a, -w / 2), (a, w / 2), angle=90))
    top.append(linear_dim(msp, (xh - hole - 6, 0), (xh, -w / 4), (xh, w / 4), angle=90))
    top.append(diameter_dim(msp, (xh, w / 4), hole / 2, angle=225, text=f"Ø{hole} x2"))
    return _row([side, top])


def _valve(msp, rng: random.Random) -> list[list]:
    """정면도(양끝 플랜지, 둥근 몸통, 보닛, 스템, 핸들휠 옆모습)와 평면도(스포크 핸들휠, 플랜지, 관)."""
    L = rng.randrange(110, 151, 10)
    Df = rng.randrange(60, 91, 10)
    tf = rng.randrange(10, 17, 2)
    Rb = rng.randrange(22, 31, 2)
    dn = round(Df * 0.45)
    hb = rng.randrange(15, 31, 5)
    ls = rng.randrange(15, 31, 5)
    Dw = rng.randrange(60, L - 2 * tf - 9, 5)
    k = rng.choice((3, 4, 5))
    wb = round(Rb * 1.1)
    yb = math.sqrt(Rb * Rb - wb * wb / 4)  # 보닛이 몸통에 붙는 높이
    xn = math.sqrt(Rb * Rb - dn * dn / 4)  # 관이 몸통에 붙는 곳
    top = Rb + hb + ls  # 핸들휠 아랫면
    an, ab = math.degrees(math.asin(dn / 2 / Rb)), math.degrees(math.acos(wb / 2 / Rb))

    front = [_rect(msp, -L / 2, -Df / 2, -L / 2 + tf, Df / 2), _rect(msp, L / 2 - tf, -Df / 2, L / 2, Df / 2)]
    for s in (-1, 1):
        front += [_line(msp, (s * (L / 2 - tf), y), (s * xn, y)) for y in (-dn / 2, dn / 2)]
    for a0, a1 in ((an, ab), (180 - ab, 180 - an), (180 + an, 360 - an)):
        front.append(msp.add_arc((0, 0), Rb, a0, a1, dxfattribs=_PART))
    front.append(_rect(msp, -wb / 2 - 5, yb, wb / 2 + 5, yb + 6))
    front.append(_poly(msp, [(-wb / 2, yb + 6), (-wb / 4, Rb + hb), (wb / 4, Rb + hb), (wb / 2, yb + 6)], close=False))
    front += [_line(msp, (x, Rb + hb), (x, top)) for x in (-3, 3)]
    front.append(_rect(msp, -Dw / 2, top, Dw / 2, top + 8))
    front += [_line(msp, (-L / 2 - 3, 0), (L / 2 + 3, 0)), _line(msp, (0, -Rb - 3), (0, top + 11))]
    front.append(linear_dim(msp, (0, -Df / 2 - 10), (-L / 2, -Df / 2), (L / 2, -Df / 2)))
    front.append(linear_dim(msp, (-L / 2 - 10, 0), (-L / 2, -Df / 2), (-L / 2, Df / 2), angle=90, text=f"%%c{Df}"))
    front.append(linear_dim(msp, (L / 2 + 10, 0), (L / 2, 0), (Dw / 2, top + 8), angle=90))

    plan = [_rect(msp, -L / 2, -Df / 2, -L / 2 + tf, Df / 2), _rect(msp, L / 2 - tf, -Df / 2, L / 2, Df / 2)]
    for s in (-1, 1):
        plan += [_line(msp, (s * (L / 2 - tf), y), (s * Dw / 2, y)) for y in (-dn / 2, dn / 2)]
    plan += [_circle(msp, (0, 0), r) for r in (Dw / 2, Dw / 2 - 6, 8)]
    plan += [_line(msp, p, q) for p, q in zip(_ring((0, 0), 8, k, math.pi / 2), _ring((0, 0), Dw / 2 - 6, k, math.pi / 2))]
    plan.append(_rect(msp, -3, -3, 3, 3))
    plan.append(diameter_dim(msp, (0, 0), Dw / 2, angle=225))
    return _row([front, plan])


def _gear(msp, rng: random.Random) -> list[list]:
    """정면도(이 z개 윤곽, 피치원, 림·웨브 구멍, 키홈 보어, m·z 표기)와 측단면도(이폭, 웨브, 허브)."""
    m = rng.choice((2, 2.5, 3, 4))
    z = rng.randrange(18, int(130 / m) - 1)
    rp = m * z / 2
    ra, rf = rp + m, rp - 1.25 * m
    d = rng.randrange(10, max(10, round(0.35 * rf) * 2) + 1, 5)
    dh = round(min(d * 1.8, 2 * rf - 12))
    b = rng.randrange(15, 41, 5)
    bh = b + rng.randrange(0, 21, 10)
    rim = rf - 8
    web = rim - dh / 2 > 20

    p = 2 * math.pi / z
    teeth = [
        (r * math.cos(i * p + f * p), r * math.sin(i * p + f * p))
        for i in range(z)
        for r, f in ((rf, -0.27), (ra, -0.12), (ra, 0.12), (rf, 0.27))
    ]
    front = [_poly(msp, teeth), _circle(msp, (0, 0), rp), _circle(msp, (0, 0), dh / 2), _keyed_bore(msp, (0, 0), d)]
    if web:
        front.append(_circle(msp, (0, 0), rim))
        hr = (rim - dh / 2) * 0.3
        front += [_circle(msp, c, hr) for c in _ring((0, 0), (rim + dh / 2) / 2, rng.choice((4, 5, 6)), math.pi / 4)]
    front += _cross(msp, (0, 0), ra, ra)
    front.append(diameter_dim(msp, (0, 0), ra, angle=225))
    note = msp.add_text(f"m {m:g}  z {z}", dxfattribs={"layer": LAYER_DIM, "height": 3.5, "style": "Standard"})
    note.set_placement((-ra, -ra - 10))
    front.append(note)

    wt = b * 0.4 if web else b
    side = _section(
        msp,
        [(-b / 2, ra), (b / 2, ra), (b / 2, rim), (wt / 2, rim), (wt / 2, dh / 2), (bh / 2, dh / 2), (bh / 2, d / 2),
         (-bh / 2, d / 2), (-bh / 2, dh / 2), (-wt / 2, dh / 2), (-wt / 2, rim), (-b / 2, rim)],
    )
    for y in (rp, rf, -rp, -rf):
        side.append(_line(msp, (-b / 2, y), (b / 2, y)))
    side.append(_line(msp, (-bh / 2 - 3, 0), (bh / 2 + 3, 0)))
    side.append(linear_dim(msp, (0, ra + 8), (-b / 2, ra), (b / 2, ra)))
    side.append(linear_dim(msp, (0, -ra - 10), (-bh / 2, -d / 2), (bh / 2, -d / 2)))
    side.append(linear_dim(msp, (max(b, bh) / 2 + 10, 0), (b / 2, -ra), (b / 2, ra), angle=90, text=f"%%c{2 * ra:g}"))
    return _row([front, side])


def _adapter(msp, rng: random.Random) -> list[list]:
    """측단면도(큰 플랜지 - 테이퍼 몸통 - 작은 플랜지, 테이퍼 관통 구멍)와 끝면도(지름이 다른 두 볼트 원)."""
    D1 = rng.randrange(100, 141, 10)
    D2 = rng.randrange(60, D1 - 29, 10)
    h1, h2 = rng.choice((11, 14)), 9
    n1, n2 = rng.choice((4, 6, 8)), 4
    pcd1, pcd2 = D1 - 2 * h1 - 6, D2 - 2 * h2 - 4
    dn1, dn2 = pcd1 - h1 - 6, pcd2 - h2 - 4
    wall = rng.randrange(5, 9)
    b1, b2 = dn1 - 2 * wall, dn2 - 2 * wall
    t1, t2 = rng.randrange(12, 19, 2), rng.randrange(10, 15, 2)
    L = t1 + rng.randrange(25, 51, 5) + t2
    xc = L - t2

    side = _section(
        msp,
        [(0, b1 / 2), (0, D1 / 2), (t1, D1 / 2), (t1, dn1 / 2), (xc, dn2 / 2), (xc, D2 / 2), (L, D2 / 2), (L, b2 / 2),
         (xc, b2 / 2), (t1, b1 / 2)],
    )
    for s in (-1, 1):
        side += [_line(msp, (0, s * (pcd1 / 2 + f * h1 / 2)), (t1, s * (pcd1 / 2 + f * h1 / 2))) for f in (-1, 1)]
        side += [_line(msp, (xc, s * (pcd2 / 2 + f * h2 / 2)), (L, s * (pcd2 / 2 + f * h2 / 2))) for f in (-1, 1)]
    side.append(_line(msp, (-3, 0), (L + 3, 0)))
    side.append(linear_dim(msp, (L / 2, -D1 / 2 - 10), (0, -D1 / 2), (L, -D2 / 2)))
    side.append(linear_dim(msp, (-10, 0), (0, -D1 / 2), (0, D1 / 2), angle=90, text=f"%%c{D1}"))
    side.append(linear_dim(msp, (L + 10, 0), (L, -D2 / 2), (L, D2 / 2), angle=90, text=f"%%c{D2}"))

    end = [_circle(msp, (0, 0), r) for r in (D1 / 2, D2 / 2, b2 / 2)]
    end += [_circle(msp, c, h1 / 2) for c in _ring((0, 0), pcd1 / 2, n1, math.pi / n1)]
    end += [_circle(msp, c, h2 / 2) for c in _ring((0, 0), pcd2 / 2, n2)]
    end += _cross(msp, (0, 0), D1 / 2, D1 / 2)
    end.append(diameter_dim(msp, (0, 0), D1 / 2, angle=225))
    return _row([side, end])


def _shaft_assembly(msp, rng: random.Random) -> list[list]:
    """조립 정면도(단 축, 양쪽 베어링 X 표시, 가운데 기어 허브와 키, 번호 풍선)와 측면도(기어·베어링·축 동심원)."""
    d = rng.randrange(25, 46, 5)
    dj, de = d - 5, d - 10
    B = rng.randrange(12, 21, 2)
    Do = dj + 2 * rng.randrange(10, 17, 2)
    lm = rng.randrange(60, 91, 10)
    lj = B + rng.randrange(5, 16, 5)
    le = rng.randrange(25, 41, 5)
    Dg = d + 2 * rng.randrange(20, 31, 5)
    bw = rng.randrange(20, min(lm - 20, 50) + 1, 5)
    xs = [0, le, le + lj, le + lj + lm, le + 2 * lj + lm]
    dias = [de, dj, d, dj]
    xm = (xs[2] + xs[3]) / 2

    top = [p for i, dd in enumerate(dias) for p in ((xs[i], dd / 2), (xs[i + 1], dd / 2))]
    front = [_poly(msp, top + [(x, -y) for x, y in reversed(top)])]
    front += [_line(msp, (xs[i], -min(dias[i - 1], dias[i]) / 2), (xs[i], min(dias[i - 1], dias[i]) / 2)) for i in (1, 2, 3)]
    for x0, x1 in ((xs[2] - B, xs[2]), (xs[3], xs[3] + B)):  # 베어링
        for s in (-1, 1):
            front.append(_rect(msp, x0, s * dj / 2, x1, s * Do / 2))
            front += [_line(msp, (x0, s * dj / 2), (x1, s * Do / 2)), _line(msp, (x0, s * Do / 2), (x1, s * dj / 2))]
    for s in (-1, 1):  # 기어 허브와 이뿌리선
        front.append(_rect(msp, xm - bw / 2, s * d / 2, xm + bw / 2, s * Dg / 2))
        front.append(_line(msp, (xm - bw / 2, s * (Dg / 2 - 5)), (xm + bw / 2, s * (Dg / 2 - 5))))
    front.append(_rect(msp, xm - bw / 2 + 3, d / 2 - 4, xm + bw / 2 - 3, d / 2))  # 키
    front.append(_line(msp, (-3, 0), (xs[-1] + 3, 0)))
    xb = xs[2] - B / 2
    front += _balloons(msp, "shaft_assembly", xm, Dg / 2 + 14, [(le / 2, de / 2), (xb, Do / 2), (xm, Dg / 2), (xm + bw / 2 - 3, d / 2 - 2)])
    front.append(linear_dim(msp, (xs[-1] / 2, -Dg / 2 - 10), (0, -de / 2), (xs[-1], -dj / 2)))
    front.append(linear_dim(msp, (xm, -Dg / 2 - 22), (xs[2] - B / 2, -Do / 2), (xs[3] + B / 2, -Do / 2)))

    end = [_circle(msp, (0, 0), r) for r in (Dg / 2, Dg / 2 - 5, Do / 2, dj / 2)]
    end += _cross(msp, (0, 0), Dg / 2, Dg / 2)
    end.append(diameter_dim(msp, (0, 0), Dg / 2, angle=225))
    return _row([front, end])


def _flange_coupling(msp, rng: random.Random) -> list[list]:
    """조립 단면도(마주 댄 두 플랜지 허브, 관통 볼트·머리·너트, 양쪽 축, 번호 풍선)와 측면도(육각 너트 n개, 키홈 보어)."""
    d = rng.randrange(20, 41, 5)
    dh = d + 2 * rng.randrange(10, 16)
    hb = rng.choice((8, 10, 12))
    pcd = dh + hb + 2 * rng.randrange(6, 11, 2)
    D = pcd + 2 * hb + rng.randrange(6, 13, 2)
    t = rng.randrange(12, 19, 2)
    lh = rng.randrange(20, 36, 5)
    ls = rng.randrange(15, 31, 5)
    n = rng.choice((4, 6))
    k = 0.7 * hb  # 머리·너트 높이
    xe = t + lh + ls

    front = []
    for s in (-1, 1):  # s: 왼쪽·오른쪽 반쪽
        front += _section(msp, [(s * (t + lh), d / 2), (s * (t + lh), dh / 2), (s * t, dh / 2), (s * t, D / 2), (0, D / 2), (0, d / 2)])
        front.append(_rect(msp, s * xe, -d / 2, s * 1, d / 2))  # 축
    for y in (-pcd / 2, pcd / 2):  # 볼트, 머리, 너트
        front.append(_rect(msp, -t, y - hb / 2, t + k + 3, y + hb / 2))
        front.append(_rect(msp, -t - k, y - 0.8 * hb, -t, y + 0.8 * hb))
        front.append(_rect(msp, t, y - 0.8 * hb, t + k, y + 0.8 * hb))
    front.append(_line(msp, (-xe - 3, 0), (xe + 3, 0)))
    yh = pcd / 2 + 0.8 * hb
    front += _balloons(msp, "flange_coupling", 0, D / 2 + 14, [(-t - lh / 2, dh / 2), (-t - k / 2, yh), (t + k / 2, yh), (t + lh + ls / 2, d / 2)])
    front.append(linear_dim(msp, (0, -D / 2 - 10), (-xe, -d / 2), (xe, -d / 2)))
    front.append(linear_dim(msp, (xe + 10, 0), (0, -D / 2), (0, D / 2), angle=90, text=f"%%c{D}"))

    end = [_circle(msp, (0, 0), r) for r in (D / 2, dh / 2, pcd / 2)] + [_keyed_bore(msp, (0, 0), d)]
    for c in _ring((0, 0), pcd / 2, n, math.pi / n):
        end += [_hex(msp, c, 0.9 * hb), _circle(msp, c, hb / 2)]
    end += _cross(msp, (0, 0), D / 2, D / 2)
    end.append(diameter_dim(msp, (0, 0), D / 2, angle=225))
    return _row([front, end])


def _valve_body(msp, rng: random.Random) -> list[list]:
    """조립 단면도(몸통 벽과 유로, 시트 격벽, 디스크, 스템, 보닛·그랜드, 번호 풍선)와 측면도(플랜지 볼트 구멍, 포트, 보닛)."""
    L = rng.randrange(110, 151, 10)
    Df = rng.randrange(60, 91, 10)
    tf = rng.randrange(10, 17, 2)
    Rb = rng.randrange(24, 33, 2)
    w = rng.randrange(5, 8)
    dn = round(Df * 0.45)
    dp = dn - 2 * w
    hb = max(rng.randrange(15, 31, 5), round(Df / 2 - Rb) + 10)  # 측면도에서 보닛이 플랜지 위로 보이게
    ls = rng.randrange(10, 26, 5)
    h = rng.choice((9, 11))
    wb = round(Rb * 1.1)
    ri = Rb - w
    yb = math.sqrt(Rb * Rb - wb * wb / 4)
    xn, xi = math.sqrt(Rb * Rb - dn * dn / 4), math.sqrt(ri * ri - dp * dp / 4)
    so = round(dp * 0.8)  # 시트 구멍
    yt = Rb + hb + 8 + ls  # 스템 끝
    an, ab = math.degrees(math.asin(dn / 2 / Rb)), math.degrees(math.acos(wb / 2 / Rb))

    front = [_rect(msp, -L / 2, -Df / 2, -L / 2 + tf, Df / 2), _rect(msp, L / 2 - tf, -Df / 2, L / 2, Df / 2)]
    for s in (-1, 1):
        front += [_line(msp, (s * (L / 2 - tf), y), (s * xn, y)) for y in (-dn / 2, dn / 2)]
        front += [_line(msp, (s * L / 2, y), (s * xi, y)) for y in (-dp / 2, dp / 2)]
        front.append(_rect(msp, s * ri, -3, s * so / 2, 3))  # 시트 격벽
    for a0, a1 in ((an, ab), (180 - ab, 180 - an), (180 + an, 360 - an)):
        front.append(msp.add_arc((0, 0), Rb, a0, a1, dxfattribs=_PART))
    front.append(_circle(msp, (0, 0), ri))
    front.append(_rect(msp, -so / 2 - 3, 3, so / 2 + 3, 9))  # 디스크
    front.append(_rect(msp, -wb / 2, yb, wb / 2, Rb + hb))  # 보닛
    front.append(_rect(msp, -wb / 3, Rb + hb, wb / 3, Rb + hb + 8))  # 그랜드
    front.append(_rect(msp, -3, 9, 3, yt))  # 스템
    front += [_line(msp, (-L / 2 - 3, 0), (L / 2 + 3, 0)), _line(msp, (0, -Rb - 3), (0, yt + 3))]
    front += _balloons(msp, "valve_body", 0, yt + 12, [(-Rb * 0.8, Rb * 0.6), (-wb / 2, Rb + hb / 2), (so / 2, 7), (3, yt - 4)])
    front.append(linear_dim(msp, (0, -Df / 2 - 10), (-L / 2, -Df / 2), (L / 2, -Df / 2)))
    front.append(linear_dim(msp, (L / 2 + 10, 0), (L / 2, 0), (3, yt), angle=90))

    pcd = Df - 2 * h - 6
    side = [_circle(msp, (0, 0), r) for r in (Df / 2, dp / 2)]
    side += [_circle(msp, c, h / 2) for c in _ring((0, 0), pcd / 2, 4, math.pi / 4)]
    side += [_line(msp, (x, Df / 2), (x, Rb + hb)) for x in (-wb / 2, wb / 2)] + [_line(msp, (-wb / 2, Rb + hb), (wb / 2, Rb + hb))]
    side += [_rect(msp, -wb / 3, Rb + hb, wb / 3, Rb + hb + 8), _rect(msp, -3, Rb + hb + 8, 3, yt)]
    side += _cross(msp, (0, 0), Df / 2, Df / 2)
    side.append(diameter_dim(msp, (0, 0), Df / 2, angle=315))
    return _row([front, side])


def _bracket_mount(msp, rng: random.Random) -> list[list]:
    """조립 정면도(밑판·볼트, 두 귀 사이 로드 아이, 머리 달린 핀과 분할핀, 번호 풍선)와 측면도(둥근 귀, 핀, 로드, 밑판 볼트)."""
    tp = rng.randrange(8, 15, 2)
    te = rng.randrange(8, 13, 2)
    g = rng.randrange(16, 31, 2)
    He = rng.randrange(40, 71, 5)
    we = rng.randrange(30, 46, 5)
    dp = rng.randrange(10, 19, 2)
    hb = rng.choice((8, 10, 12))
    xb = g / 2 + te + 0.8 * hb + rng.randrange(4, 11, 2)
    W = 2 * (xb + 0.8 * hb + rng.randrange(4, 11, 2))
    zb = we / 2 + 0.8 * hb + rng.randrange(4, 11, 2)
    W2 = 2 * (zb + 0.8 * hb + rng.randrange(4, 11, 2))
    rw = round(g * 0.6)
    ytop = He + we / 2 + 20  # 로드 끝
    xp = g / 2 + te  # 귀 바깥면

    front = [_rect(msp, -W / 2, 0, W / 2, tp)]
    front += [_rect(msp, s * g / 2, tp, s * xp, He + we / 2) for s in (-1, 1)]
    front.append(_rect(msp, -g / 2 + 1, He - we / 2 + 2, g / 2 - 1, He + we / 2 - 2))  # 로드 아이
    front.append(_rect(msp, -rw / 2, He + we / 2 - 2, rw / 2, ytop))  # 로드
    front.append(_rect(msp, -xp - 6, He - dp / 2, xp + 6, He + dp / 2))  # 핀
    front.append(_rect(msp, -xp - 6, He - 0.8 * dp, -xp, He + 0.8 * dp))  # 핀 머리
    front.append(_rect(msp, xp + 2, He - dp / 2 - 3, xp + 4, He + dp / 2 + 3))  # 분할핀
    for x in (-xb, xb):  # 밑판 볼트
        front.append(_rect(msp, x - 0.8 * hb, tp, x + 0.8 * hb, tp + 0.7 * hb))
        front += [_line(msp, (x + f * hb / 2, 0), (x + f * hb / 2, tp)) for f in (-1, 1)]
    front.append(_line(msp, (-xp - 9, He), (xp + 9, He)))
    front += _balloons(msp, "bracket_mount", 0, ytop + 12, [(-W / 2 + 6, tp), (-xp - 3, He + 0.8 * dp), (rw / 2, ytop - 6), (xb + 0.8 * hb, tp + 0.7 * hb)])
    front.append(linear_dim(msp, (0, -10), (-W / 2, 0), (W / 2, 0)))
    front.append(linear_dim(msp, (-W / 2 - 10, He / 2), (-W / 2, 0), (-xp - 6, He), angle=90))

    side = [_rect(msp, -W2 / 2, 0, W2 / 2, tp)]
    side.append(_poly(msp, [(-we / 2, tp), (we / 2, tp), (we / 2, He, 1), (-we / 2, He)]))  # 귀
    side += [_circle(msp, (0, He), dp / 2), _circle(msp, (0, He), 0.8 * dp)]
    side += [_line(msp, (x, He + we / 2), (x, ytop)) for x in (-rw / 2, rw / 2)] + [_line(msp, (-rw / 2, ytop), (rw / 2, ytop))]
    for z in (-zb, zb):
        side.append(_rect(msp, z - 0.8 * hb, tp, z + 0.8 * hb, tp + 0.7 * hb))
    side += _cross(msp, (0, He), dp * 0.8, dp * 0.8)
    side.append(linear_dim(msp, (0, -10), (-W2 / 2, 0), (W2 / 2, 0)))
    side.append(diameter_dim(msp, (0, He), dp / 2, angle=225))
    return _row([front, side])


def _pulley(msp, rng: random.Random) -> list[list]:
    """측단면도(림 위 V홈 1~4개, 웨브, 허브, 보어)와 정면도(바깥지름·홈 바닥원·림, 웨브 구멍, 키홈 보어)."""
    ng = rng.randint(1, 4)
    p = rng.choice((15, 19))  # 홈 피치
    gd = rng.randrange(10, 13)
    e = rng.randrange(8, 13, 2)
    D = rng.randrange(100, 141, 10)
    d = rng.randrange(15, 31, 5)
    dh = d + 2 * rng.randrange(8, 15, 2)
    bw = rng.randrange(8, 15, 2)
    wt, wbt = p - 3, 4  # 홈 윗폭, 바닥폭
    B = (ng - 1) * p + wt + 2 * e
    bh = rng.randrange(bw + 16, bw + 37, 5)
    R, Ri = D / 2, D / 2 - gd - 5

    upper = [(-B / 2, Ri), (-B / 2, R)]
    for i in range(ng):
        xc = -B / 2 + e + wt / 2 + i * p
        upper += [(xc - wt / 2, R), (xc - wbt / 2, R - gd), (xc + wbt / 2, R - gd), (xc + wt / 2, R)]
    upper += [(B / 2, R), (B / 2, Ri), (bw / 2, Ri), (bw / 2, dh / 2), (bh / 2, dh / 2), (bh / 2, d / 2),
              (-bh / 2, d / 2), (-bh / 2, dh / 2), (-bw / 2, dh / 2), (-bw / 2, Ri)]
    side = _section(msp, upper)
    side.append(_line(msp, (-max(B, bh) / 2 - 3, 0), (max(B, bh) / 2 + 3, 0)))
    side.append(linear_dim(msp, (0, R + 8), (-B / 2, R), (B / 2, R)))
    side.append(linear_dim(msp, (0, -R - 10), (-bh / 2, -d / 2), (bh / 2, -d / 2)))
    side.append(linear_dim(msp, (max(B, bh) / 2 + 10, 0), (B / 2, -R), (B / 2, R), angle=90, text=f"%%c{D}"))

    front = [_circle(msp, (0, 0), r) for r in (R, R - gd, Ri, dh / 2)] + [_keyed_bore(msp, (0, 0), d)]
    if Ri - dh / 2 >= 16:
        hr = (Ri - dh / 2) * 0.3
        front += [_circle(msp, c, hr) for c in _ring((0, 0), (Ri + dh / 2) / 2, rng.choice((4, 5, 6)), math.pi / 2)]
    front += _cross(msp, (0, 0), R, R)
    front.append(diameter_dim(msp, (0, 0), R, angle=225))
    return _row([side, front])


def _cover_plate(msp, rng: random.Random) -> list[list]:
    """정면도(모서리 둥근 사각 판, 둘레 볼트 구멍 4·6개, 가운데 스피곳과 구멍)와 측면도(판 두께, 스피곳 턱, 구멍 단면)."""
    W = rng.randrange(100, 161, 10)
    H = rng.randrange(70, 121, 10)
    r = rng.randrange(6, 15, 2)
    t = rng.randrange(6, 13, 2)
    h = rng.choice((7, 9, 11))
    e = max(r, h) + 2
    mid = rng.random() < 0.5 and W >= 130  # 긴 변 가운데 구멍
    ds = rng.randrange(20, max(21, int(H - 2 * e - h - 6)), 5)
    sh = rng.randrange(3, 7)
    dc = round(ds * 0.4)

    xh, yh = W / 2 - e, H / 2 - e
    holes = [(sx * xh, sy * yh) for sx in (-1, 1) for sy in (-1, 1)] + ([(0, yh), (0, -yh)] if mid else [])
    front = [_poly(msp, [(-W / 2 + r, -H / 2), (W / 2 - r, -H / 2, _B90), (W / 2, -H / 2 + r), (W / 2, H / 2 - r, _B90),
                         (W / 2 - r, H / 2), (-W / 2 + r, H / 2, _B90), (-W / 2, H / 2 - r), (-W / 2, -H / 2 + r, _B90)])]
    front += [_circle(msp, c, h / 2) for c in holes]
    front += [_circle(msp, (0, 0), ds / 2), _circle(msp, (0, 0), dc / 2)]
    front += _cross(msp, (0, 0), W / 2, H / 2)
    front.append(linear_dim(msp, (0, -H / 2 - 10), (-W / 2, -H / 2 + r), (W / 2, -H / 2 + r)))
    front.append(linear_dim(msp, (W / 2 + 10, 0), (W / 2 - r, -H / 2), (W / 2 - r, H / 2), angle=90))
    front.append(linear_dim(msp, (0, H / 2 + 8), (-xh, yh), (xh, yh)))
    front.append(diameter_dim(msp, (xh, yh), h / 2, angle=225, text=f"Ø{h} x{len(holes)}"))

    side = [_rect(msp, 0, -H / 2, t, H / 2), _rect(msp, t, -ds / 2, t + sh, ds / 2)]
    for y in (yh, -yh):
        side += [_line(msp, (0, y + f * h / 2), (t, y + f * h / 2)) for f in (-1, 1)]
    side += [_line(msp, (0, f * dc / 2), (t + sh, f * dc / 2)) for f in (-1, 1)]
    side.append(_line(msp, (-3, 0), (t + sh + 3, 0)))
    side.append(linear_dim(msp, (t / 2, H / 2 + 8), (0, H / 2), (t, H / 2)))
    side.append(linear_dim(msp, (t + sh + 10, 0), (t + sh, -ds / 2), (t + sh, ds / 2), angle=90, text=f"%%c{ds}"))
    return _row([front, side])


# 유형 함수는 뷰마다 엔티티 목록을 돌려준다. 위치는 place_views가 잰 상자로 정한다.
_FAMILIES: dict[str, Callable[[object, random.Random], list[list]]] = {
    "shaft": _shaft,
    "flange": _flange,
    "housing": _housing,
    "bracket": _bracket,
    "valve": _valve,
    "gear": _gear,
    "adapter": _adapter,
    "shaft_assembly": _shaft_assembly,
    "flange_coupling": _flange_coupling,
    "valve_body": _valve_body,
    "bracket_mount": _bracket_mount,
    "pulley": _pulley,
    "cover_plate": _cover_plate,
}


def draw_views(msp, family: str, rng: random.Random) -> list[list]:
    """뷰마다 엔티티 목록. 배치하기 전이라 위치는 유형 함수가 그린 그대로다."""
    try:
        draw = _FAMILIES[family]
    except KeyError:
        raise ValueError(f"unknown part family: {family!r}") from None
    return draw(msp, rng)


def draw_part(msp, family: str, rng: random.Random, area: Box) -> list[Box]:
    """치수가 붙은 투상 뷰마다 Box 하나(뷰 형상과 치수선·치수 문자를 모두 감싸는 최소 상자)."""
    return place_views(draw_views(msp, family, rng), rng, area)
