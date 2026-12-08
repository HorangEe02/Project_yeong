"""모델이 쓴 SVG 글을 허용 목록으로 거른다. 믿을 수 없는 글이 저장·표시되기 전의 경계다."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET

MAX_BYTES = 5 * 1024 * 1024
MAX_ELEMENTS = 50_000
MAX_DEPTH = 100  # 깊게 겹친 글이 복사·재귀에서 프로세스를 죽이지 못하게 한다
ALLOWED_TAGS = {"svg", "g", "path", "line", "polyline", "polygon", "rect", "circle", "ellipse", "text", "tspan"}
ALLOWED_ATTRS = {"x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height", "dx", "dy", "d", "points",
                 "transform", "viewBox", "fill", "stroke", "stroke-width", "stroke-dasharray", "stroke-linecap",
                 "stroke-linejoin", "stroke-miterlimit", "opacity", "fill-opacity", "stroke-opacity", "fill-rule",
                 "font-size", "font-family", "font-weight", "font-style", "text-anchor"}

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
USE_NOT_COPIED = {"x", "y", "width", "height", "href", XLINK_HREF}
TEXT_TAGS = {"text", "tspan"}


class SvgRejected(ValueError):
    """받아들일 수 없는 SVG 글."""


def _name(el) -> str | None:
    """요소 이름. 이름공간이 SVG이거나 없을 때만 돌려주고, 그 밖은 None."""
    if not isinstance(el.tag, str):
        return None
    ns, _, local = el.tag.rpartition("}")
    return local if ns in ("", "{" + SVG_NS) else None


def _without_use(el):
    """use 자손을 모두 뺀 사본(중첩 참조는 풀지 않는다). 깊이는 MAX_DEPTH 안이다."""
    def strip(src):
        dup = ET.Element(src.tag, dict(src.attrib))
        dup.text, dup.tail = src.text, src.tail
        dup.extend(strip(child) for child in src if _name(child) != "use")
        return dup
    return strip(el)


def _measure(el, stats: dict) -> tuple[int, int]:
    """use 자손을 뺀 하위 나무의 (요소 수, 글 길이). 모든 요소를 한 번씩만 걷는다."""
    count, size = 1, len(el.tag) + len(el.text or "") + len(el.tail or "") + sum(
        len(k) + len(v) for k, v in el.attrib.items())
    for child in el:
        c, s = _measure(child, stats)  # use 안의 요소도 견본이 될 수 있어 재되, 바깥 합계에는 넣지 않는다
        if _name(child) != "use":
            count, size = count + c, size + s
    stats[id(el)] = (count, size)
    return count, size


def _inline_uses(root, n_read: int, n_bytes: int) -> None:
    """문서 안 참조(<use href="#id">)를 id가 가리키는 요소의 사본이 든 <g>로 바꾼다."""
    targets = {}
    for el in root.iter():
        ident = el.get("id")
        if ident and ident not in targets and _name(el) in ALLOWED_TAGS - {"svg"}:
            targets[ident] = el
    stats: dict = {}
    _measure(root, stats)
    plan, total, grown = [], n_read, n_bytes
    for parent in root.iter():
        for i, use in enumerate(parent):
            if _name(use) != "use":
                continue
            ref = use.get("href") or use.get(XLINK_HREF) or ""
            target = targets.get(ref[1:]) if ref.startswith("#") else None
            if target is None:
                continue
            shift = None
            if use.get("x") is not None or use.get("y") is not None:
                x, y = use.get("x", "0"), use.get("y", "0")
                try:
                    if not (math.isfinite(float(x)) and math.isfinite(float(y))):
                        continue
                except ValueError:
                    continue
                shift = f"translate({x},{y})"
            count, size = stats[id(target)]
            total, grown = total + count, grown + size
            if total > MAX_ELEMENTS:
                raise SvgRejected(f"too many elements after use expansion: {total}")
            if grown > MAX_BYTES:
                raise SvgRejected(f"too big after use expansion: {grown} bytes")
            plan.append((parent, i, use, target, shift))
    # 사본은 상한을 다 본 뒤에, 아무것도 바꾸기 전의 나무에서 뜬다
    plan = [(p, i, u, _without_use(t), s) for p, i, u, t, s in plan]
    for parent, i, use, dup, shift in plan:
        g = ET.Element("g", {k: v for k, v in use.attrib.items() if k not in USE_NOT_COPIED})
        if shift:
            g.set("transform", f'{g.get("transform")} {shift}' if g.get("transform") else shift)
        g.append(dup)
        g.tail = use.tail
        parent[i] = g


def _too_deep(root) -> bool:
    stack = [(root, 1)]
    while stack:
        el, depth = stack.pop()
        if depth > MAX_DEPTH:
            return True
        stack.extend((child, depth + 1) for child in el)
    return False


def _safe_value(value: str) -> bool:
    return "url(" not in value.lower() and "\\" not in value


def _add_text(el, text: str) -> None:
    if len(el):
        el[-1].tail = (el[-1].tail or "") + text
    else:
        el.text = (el.text or "") + text


def _clean(el):
    """허용 목록의 요소만 새로 만들어 돌려준다. 목록 밖이면 None(자식도 함께 버린다)."""
    name = _name(el)
    if name not in ALLOWED_TAGS:
        return None
    attrs = dict(el.attrib)
    for decl in attrs.pop("style", "").split(";"):
        key, sep, value = decl.partition(":")
        if sep and key.strip() in ALLOWED_ATTRS:
            attrs.setdefault(key.strip(), value.strip())
    out = ET.Element(name, {k: v for k, v in attrs.items() if k in ALLOWED_ATTRS and _safe_value(v)})
    in_text = name in TEXT_TAGS
    if in_text:
        out.text = el.text
    for child in el:
        cleaned = _clean(child)
        if cleaned is not None:
            out.append(cleaned)
            if in_text:
                cleaned.tail = child.tail
        elif in_text and child.tail:
            _add_text(out, child.tail)
    return out


def sanitize_svg(text: str) -> str:
    """거른 SVG 글. 받아들일 수 없으면 SvgRejected."""
    n_bytes = len(text.encode("utf-8", "surrogatepass"))
    if n_bytes > MAX_BYTES:
        raise SvgRejected("too big")
    low = text.lower()
    # DTD가 없으면 엔티티를 선언할 길이 없다. 선언 없는 엔티티 참조는 읽기 오류로 거부된다.
    if "<!doctype" in low or "<!entity" in low:
        raise SvgRejected("DTD and entity declarations are not allowed")
    try:
        root = ET.fromstring(text)
    except (ET.ParseError, ValueError) as e:
        raise SvgRejected(f"not parseable: {e}") from e
    if _name(root) != "svg":
        raise SvgRejected("root is not <svg>")
    n_read = sum(1 for _ in root.iter())
    if n_read > MAX_ELEMENTS:
        raise SvgRejected(f"too many elements: {n_read}")
    if _too_deep(root):
        raise SvgRejected("nested too deeply")
    _inline_uses(root, n_read, n_bytes)
    out = _clean(root)
    out.set("xmlns", SVG_NS)
    return ET.tostring(out, encoding="unicode")
