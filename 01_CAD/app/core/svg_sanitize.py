"""모델이 쓴 SVG 글을 허용 목록으로 거른다. 믿을 수 없는 글이 저장·표시되기 전의 경계다."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET

MAX_BYTES = 5 * 1024 * 1024
MAX_ELEMENTS = 50_000
MAX_DEPTH = 100  # 깊게 겹친 글이 복사·재귀에서 프로세스를 죽이지 못하게 한다
ALLOWED_TAGS = {"svg", "g", "path", "line", "polyline", "polygon", "rect", "circle", "ellipse", "text", "tspan"}
MARKER_ATTRS = {"id", "markerWidth", "markerHeight", "refX", "refY", "orient", "markerUnits", "preserveAspectRatio"}
MARKER_REFS = {"marker-start", "marker-mid", "marker-end"}
_MARKER_ID = r"[A-Za-z][A-Za-z0-9_.-]*"
_MARKER_REF = re.compile(rf"url\(#({_MARKER_ID})\)")
ALLOWED_ATTRS = {"x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height", "dx", "dy", "d", "points",
                 "transform", "viewBox", "fill", "stroke", "stroke-width", "stroke-dasharray", "stroke-linecap",
                 "stroke-linejoin", "stroke-miterlimit", "opacity", "fill-opacity", "stroke-opacity", "fill-rule",
                 "font-size", "font-family", "font-weight", "font-style", "text-anchor"}

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
USE_NOT_COPIED = {"x", "y", "width", "height", "href", XLINK_HREF}
TEXT_TAGS = {"text", "tspan"}
PAINT_ATTRS = {"fill", "stroke"}  # 버리면 기본값(검은 칠)이 되므로 none으로 바꾼다
# SVG 숫자 꼴만 받는다. float()는 "1_0"을, \d는 다른 문자의 숫자를 받는다
_NUMBER = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


class SvgRejected(ValueError):
    """받아들일 수 없는 SVG 글."""


def _name(el) -> str | None:
    """요소 이름. 이름공간이 SVG이거나 없을 때만 돌려주고, 그 밖은 None."""
    if not isinstance(el.tag, str):
        return None
    ns, _, local = el.tag.rpartition("}")
    return local if ns in ("", "{" + SVG_NS) else None


def _size(el) -> int:
    return len(el.tag) + len(el.text or "") + len(el.tail or "") + sum(len(k) + len(v) for k, v in el.attrib.items())


def _link(use, targets: dict):
    """풀 수 있는 use면 (가리키는 요소, translate 글 또는 None), 아니면 None."""
    ref = use.get("href") or use.get(XLINK_HREF) or ""
    target = targets.get(ref[1:]) if ref.startswith("#") else None
    if target is None:
        return None
    if use.get("x") is None and use.get("y") is None:
        return target, None
    x, y = use.get("x", "0"), use.get("y", "0")
    if not all(_NUMBER.fullmatch(v) and math.isfinite(float(v)) for v in (x, y)):
        return None
    return target, f"translate({x},{y})"


def _use_as_g(use, shift):
    g = ET.Element("g", {k: v for k, v in use.attrib.items() if k not in USE_NOT_COPIED})
    if shift:
        g.set("transform", f'{g.get("transform")} {shift}' if g.get("transform") else shift)
    g.tail = use.tail
    return g


def _expand_stats(starts, link, parents: dict) -> tuple[dict, dict]:
    """견본마다 중첩 use까지 다 푼 (요소 수, 글 길이, 깊이)를 한 번씩 반복문으로 잰다.
    걷는 중인 요소나 그 조상을 가리키는 use(순환)는 버리고, 요소마다 사본에 남길 자식을 한 번만 정해 둔다.
    그래서 재는 값과 뜨는 사본이 같은 나무가 되고, 사본은 결과에 들어가지 않는 자식을 다시 훑지 않는다."""
    stats: dict = {}
    kids: dict = {}  # id(요소) -> [(자식, None) 또는 (남길 use, link 결과)]
    dropped: set = set()
    blocked: set = set()  # 걷는 길 위의 요소와 그 조상들. 이것을 가리키면 다시 길 위로 돌아온다

    def enter(el, via_link: bool) -> list:
        added, node = [], el
        while node is not None and id(node) not in blocked:
            blocked.add(id(node))
            added.append(id(node))
            node = parents.get(id(node)) if via_link else None
        return added

    for start in starts:
        if id(start) in stats:
            continue
        stack = [(start, iter(start), enter(start, True))]
        while stack:
            el, children, _ = stack[-1]
            for child in children:
                nxt = child
                if _name(child) == "use":
                    found = link(child)
                    if found is None:
                        continue
                    nxt = found[0]
                    if id(nxt) in blocked:
                        dropped.add(id(child))
                        continue
                if id(nxt) not in stats:
                    stack.append((nxt, iter(nxt), enter(nxt, nxt is not child)))
                    break
            else:
                blocked.difference_update(stack.pop()[2])
                count, size, depth, keep = 1, _size(el), 1, []
                for child in el:
                    if _name(child) != "use":
                        c, s, d = stats[id(child)]
                        keep.append((child, None))
                    else:
                        found = link(child)
                        if found is None or id(child) in dropped:
                            continue
                        c, s, d = stats[id(found[0])]
                        c, s, d = c + 1, s + _size(child), d + 1  # use 자리에 들어가는 <g>
                        keep.append((child, found))
                    count, size, depth = count + c, size + s, max(depth, d + 1)
                # 여기서 잰 요소는 모두 결과에 한 번 이상 들어가므로 넘으면 바로 거부한다(두 배씩 겹친 사슬도 일찍 멈춘다)
                if count > MAX_ELEMENTS or size > MAX_BYTES:
                    raise SvgRejected("too big after use expansion")
                if depth > 2 * MAX_DEPTH:
                    raise SvgRejected("nested too deeply")
                stats[id(el)] = (count, size, depth)
                kids[id(el)] = keep
    return stats, kids


def _expanded_copy(el, kids: dict):
    """el의 사본. 안쪽 use도 같은 규칙으로 <g>로 푼다. _expand_stats가 남길 것으로 정한 자식만 따라간다. 깊이는 2 × MAX_DEPTH 안이다."""
    def dup(src):
        out = ET.Element(src.tag, dict(src.attrib))
        out.text, out.tail = src.text, src.tail
        for child, found in kids[id(src)]:
            if found is None:
                out.append(dup(child))
            else:
                g = _use_as_g(child, found[1])
                g.append(dup(found[0]))
                out.append(g)
        return out
    return dup(el)


def _inline_uses(root, n_read: int, n_bytes: int) -> None:
    """문서 안 참조(<use href="#id">)를 id가 가리키는 요소의 사본이 든 <g>로 바꾼다. 견본 안의 use도 푼다."""
    targets, parents, links = {}, {}, {}
    for el in root.iter():  # use 하위 나무 안의 요소도 견본이 될 수 있다
        ident = el.get("id")
        if ident and ident not in targets and _name(el) in ALLOWED_TAGS - {"svg"}:
            targets[ident] = el
        parents.update((id(child), el) for child in el)

    def link(use):  # use 하나에 _link는 한 번만 부른다
        if id(use) not in links:
            links[id(use)] = _link(use, targets)
        return links[id(use)]

    plan, stack = [], [(root, 1)]
    while stack:  # 문서에 놓인 use를 찾는다. use의 하위 나무는 어차피 결과에 남지 않아 들어가지 않는다
        parent, depth = stack.pop()
        for i, child in enumerate(parent):
            if _name(child) != "use":
                stack.append((child, depth + 1))
            elif (found := link(child)) is not None:
                plan.append((parent, i, child, found, depth + 1))
    stats, kids = _expand_stats([found[0] for *_, found, _ in plan], link, parents)
    total, grown = n_read, n_bytes
    for *_, found, depth in plan:
        count, size, sub = stats[id(found[0])]
        total, grown = total + count, grown + size
        if total > MAX_ELEMENTS:
            raise SvgRejected(f"too many elements after use expansion: {total}")
        if grown > MAX_BYTES:
            raise SvgRejected(f"too big after use expansion: {grown} bytes")
        if depth + sub > 2 * MAX_DEPTH:
            raise SvgRejected("nested too deeply")
    # 사본은 상한을 다 본 뒤에, 아무것도 바꾸기 전의 나무에서 뜬다
    copies = [_expanded_copy(found[0], kids) for *_, found, _ in plan]
    for (parent, i, use, found, _), dup in zip(plan, copies):
        g = _use_as_g(use, found[1])
        g.append(dup)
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


def _clean(el, in_marker: bool = False):
    """허용 목록의 요소만 새로 만들어 돌려준다. 목록 밖이면 None(자식도 함께 버린다).
    marker-* 값은 모양만 보고 두고, marker의 중복 id와 정의가 있는지는 _resolve_markers가 마지막에 가린다."""
    name = _name(el)
    is_marker = name == "marker"
    if name not in ALLOWED_TAGS and name not in ("marker", "defs"):
        return None
    if in_marker and name in ("svg", "marker", "defs"):
        return None
    if is_marker and not re.fullmatch(_MARKER_ID, el.get("id", "")):
        return None
    if is_marker:
        allowed = ALLOWED_ATTRS | MARKER_ATTRS
    elif name == "defs":
        allowed = set()
    else:
        allowed = ALLOWED_ATTRS
    refs = set() if in_marker or is_marker or name == "defs" else MARKER_REFS
    attrs = dict(el.attrib)
    for decl in attrs.pop("style", "").split(";"):
        key, sep, value = decl.partition(":")
        key = key.strip()
        if sep and key != "id" and key in allowed | refs:  # id는 style로 바꿀 수 없다
            attrs[key] = value.strip()  # CSS처럼 style이 속성을 이기고, 뒤의 선언이 앞을 이긴다
    out = ET.Element(name, {k: v if _safe_value(v) else "none" for k, v in attrs.items()
                            if k in allowed and (k in PAINT_ATTRS or _safe_value(v))})
    out.attrib.update({k: v.strip() for k, v in attrs.items() if k in refs and _MARKER_REF.fullmatch(v.strip())})
    in_text = name in TEXT_TAGS
    if in_text:
        out.text = el.text
    for child in el:
        cleaned = _clean(child, in_marker or is_marker)
        if cleaned is not None and name == "defs" and _name(child) != "marker":
            cleaned = None
        if cleaned is not None:
            out.append(cleaned)
            if in_text:
                cleaned.tail = child.tail
        elif in_text and child.tail:
            _add_text(out, child.tail)
    return None if name == "defs" and not len(out) else out


def _resolve_markers(el, seen: set) -> None:
    """결과 나무에서 문서 순서로 marker id를 등록한다. 같은 id가 또 나오면 뒤의 것을 버리고, 비게 된 defs도 버린다.
    이미 버려진 가지는 나무에 없으므로 남은 marker만 등록된다."""
    for child in list(el):
        if child.tag == "marker":
            if child.get("id") in seen:
                el.remove(child)
                if el.tag in TEXT_TAGS and child.tail:
                    _add_text(el, child.tail)
                continue
            seen.add(child.get("id"))
        _resolve_markers(child, seen)
        if child.tag == "defs" and not len(child):
            el.remove(child)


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
    seen: set = set()
    _resolve_markers(out, seen)
    for el in out.iter():  # 정의가 쓰는 곳보다 뒤에 있어도 되므로 참조는 등록이 다 끝난 뒤에 가린다
        for attr in MARKER_REFS & set(el.keys()):
            if _MARKER_REF.fullmatch(el.get(attr)).group(1) not in seen:
                del el.attrib[attr]
    out.set("xmlns", SVG_NS)
    text = ET.tostring(out, encoding="unicode")
    if len(text.encode("utf-8", "surrogatepass")) > MAX_BYTES:  # 위의 어림은 읽은 글자 수라 이스케이프로 늘어난 몫을 모른다
        raise SvgRejected("too big after sanitizing")
    return text
