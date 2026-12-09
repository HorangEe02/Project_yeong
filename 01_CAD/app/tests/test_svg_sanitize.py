"""SVG 거르기 테스트: 허용 목록 밖의 요소·속성은 버리고, 받을 수 없는 글은 거부한다"""

from __future__ import annotations

import time
import xml.etree.ElementTree as ET

import pytest

from core import svg_sanitize
from core.svg_sanitize import SvgRejected, sanitize_svg

NS = 'xmlns="http://www.w3.org/2000/svg"'


def wrap(body):
    return f'<svg {NS} viewBox="0 0 2048 2048">{body}</svg>'


def test_keeps_drawing_elements_and_text():
    out = sanitize_svg(wrap('<g transform="translate(1,2)"><path d="M0 0L10 10" stroke="#000" stroke-width="2"/>'
                            '<text x="5" y="9" font-size="12">Ø25</text></g>'))
    root = ET.fromstring(out)
    assert root.tag.endswith("svg") and root.get("viewBox") == "0 0 2048 2048"
    assert "Ø25" in out and 'd="M0 0L10 10"' in out and 'transform="translate(1,2)"' in out


@pytest.mark.parametrize("body,gone", [
    ("<script>alert(1)</script>", "script"), ("<foreignObject><div/></foreignObject>", "foreignObject"),
    ('<image href="http://x/a.png"/>', "image"), ("<style>*{fill:red}</style>", "style"),
    ('<a href="http://x"><path d="M0 0"/></a>', "<a"), ('<use href="#p"/>', "use"), ("<!-- note -->", "note")])
def test_drops_disallowed_elements(body, gone):
    assert gone not in sanitize_svg(wrap(body + '<path d="M0 0"/>'))


@pytest.mark.parametrize("attr", ['onload="x()"', 'onclick="x()"', 'href="http://x"', 'style="fill:red"',
                                  'fill="url(#g)"', 'xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="#a"'])
def test_drops_disallowed_attributes(attr):
    out = sanitize_svg(wrap(f'<path d="M0 0" {attr}/>'))
    assert 'd="M0 0"' in out and not any(s in out for s in ("onload", "onclick", "href", "style", "url("))


def test_text_that_looks_like_markup_stays_text():
    out = sanitize_svg(wrap("<text>&lt;script&gt;1&lt;/script&gt;</text>"))
    assert [e.tag.rsplit("}", 1)[-1] for e in ET.fromstring(out).iter()] == ["svg", "text"]


def test_style_properties_become_attributes():
    out = sanitize_svg(wrap('<path d="M0 0L9 9" style="fill:none; stroke:#000; stroke-width:2; background:url(http://x)"/>'))
    el = ET.fromstring(out)[0]
    assert (el.get("fill"), el.get("stroke"), el.get("stroke-width")) == ("none", "#000", "2")
    assert el.get("style") is None and "url(" not in out and "background" not in out


def test_drops_foreign_namespace_elements():
    out = sanitize_svg(wrap('<h:text xmlns:h="http://www.w3.org/1999/xhtml">x</h:text><path d="M0 0"/>'))
    assert [e.tag for e in ET.fromstring(out).iter()] == ["{http://www.w3.org/2000/svg}svg", "{http://www.w3.org/2000/svg}path"]


def tags(out):
    return [e.tag.rsplit("}", 1)[-1] for e in ET.fromstring(out).iter()]


def test_inlines_local_use():
    out = sanitize_svg(wrap('<defs><path id="arrow" d="M0 0L7 2L7 -2Z" fill="#000"/></defs>'
                            '<use href="#arrow" transform="rotate(90)" x="5" y="6" stroke="#f00"/>'))
    g = ET.fromstring(out)[0]
    assert tags(out) == ["svg", "g", "path"] and g.get("transform") == "rotate(90) translate(5,6)" and g.get("stroke") == "#f00"
    assert g[0].get("d") == "M0 0L7 2L7 -2Z" and g[0].get("fill") == "#000"
    assert not any(s in out for s in ("use", "defs", "href", "id="))


def test_inlines_xlink_href_and_keeps_the_target_outside_defs():
    out = sanitize_svg(f'<svg {NS} xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 9 9"><circle id="h" r="3"/><use xlink:href="#h" x="4"/></svg>')
    assert tags(out) == ["svg", "circle", "g", "circle"] and 'transform="translate(4,0)"' in out and "xlink" not in out


@pytest.mark.parametrize("body", ['<use href="http://x/a.svg#arrow"/>', '<use href="#nope"/>', '<use href="#arrow" x="abc"/>',
                                  '<symbol id="s"><path d="M2 2"/></symbol><use href="#s"/>', '<use href="#arrow" x="1_0"/>',
                                  '<use href="#arrow" x="inf"/>', '<use href="#arrow" y="nan"/>', '<use href="#arrow" x="1e999"/>',
                                  '<use href="#arrow" x="１"/>'])
def test_drops_use_it_cannot_inline(body):
    out = sanitize_svg(wrap('<defs><path id="arrow" d="M1 1"/></defs>' + body + '<path d="M0 0"/>'))
    assert tags(out) == ["svg", "path"] and 'd="M0 0"' in out


def test_self_reference_inside_a_target_is_dropped():
    out = sanitize_svg(wrap('<defs><g id="a"><path d="M1 1"/><use href="#a"/></g></defs><use href="#a"/>'))
    assert tags(out) == ["svg", "g", "g", "path"]


def test_nested_use_is_expanded_like_a_gear():
    tooth = '<path id="tooth" d="M0 0L4 9L8 0Z"/>'
    quadrant = '<g id="quadrant">' + "".join(f'<use href="#tooth" transform="rotate({a})" x="1" y="-2"/>' for a in (0, 30, 60)) + "</g>"
    body = "".join(f'<use href="#quadrant" transform="rotate({a} 50 50)"/>' for a in (0, 90, 180, 270))
    out = sanitize_svg(wrap(f"<defs>{tooth}{quadrant}</defs>{body}"))
    root = ET.fromstring(out)
    assert [p.get("d") for p in root.findall(".//{*}path")] == ["M0 0L4 9L8 0Z"] * 12
    assert root[1].get("transform") == "rotate(90 50 50)" and root[1][0][1].get("transform") == "rotate(30) translate(1,-2)"
    assert not any(s in out for s in ("use", "defs", "id=", "href"))


def test_reference_cycle_is_cut_and_the_rest_expanded():
    out = sanitize_svg(wrap('<defs><g id="a"><path d="M1 1"/><use href="#b"/></g><g id="b"><path d="M2 2"/><use href="#a"/></g></defs>'
                            '<use href="#a"/>'))
    assert sorted(p.get("d") for p in ET.fromstring(out).findall(".//{*}path")) == ["M1 1", "M2 2"] and "use" not in out
    # 견본 x가 자기를 품은 조상 p를 부른다: p를 풀면 x로 다시 들어가므로 그 use는 버린다
    out = sanitize_svg(wrap('<g id="p"><g id="x"><path d="M2 2"/><use href="#p"/></g></g><use href="#x"/>'))
    assert tags(out)[-3:] == ["g", "g", "path"] and "use" not in out


def doubling(levels):
    """a0이 a1을 두 번, a1이 a2를 두 번 … 부르는 사슬. 다 풀면 2**levels개."""
    defs = "".join(f'<g id="a{n}"><use href="#a{n + 1}"/><use href="#a{n + 1}"/></g>' for n in range(levels))
    return wrap(f'<defs>{defs}<path id="a{levels}" d="M0 0"/></defs><use href="#a0"/>')


def test_doubling_chain_is_rejected_before_any_copy(copies):
    t0 = time.perf_counter()
    with pytest.raises(SvgRejected):
        sanitize_svg(doubling(30))
    assert copies == [] and time.perf_counter() - t0 < 2


def test_long_reference_chain_is_rejected_not_a_recursion_error(copies):
    chain = "".join(f'<g id="c{n}"><use href="#c{n + 1}"/></g>' for n in range(3000))
    with pytest.raises(SvgRejected, match="nested too deeply"):
        sanitize_svg(wrap(f'<defs>{chain}<path id="c3000" d="M0 0"/></defs><use href="#c0"/>'))
    assert copies == []


def test_expanded_depth_at_the_cap_is_accepted_and_one_deeper_is_rejected():
    n = svg_sanitize.MAX_DEPTH - 2  # 입력에서 s 안의 use가 깊이 n + 2 = MAX_DEPTH로 가장 깊다

    def doc(d):  # 깊이 d의 use가 s를, s 안 상대 깊이 n + 1의 use가 깊이 n짜리 t를 부른다: 다 푼 깊이 = d + 2n + 1
        s = '<g id="s">' + "<g>" * (n - 1) + '<use href="#t"/>' + "</g>" * (n - 1) + "</g>"
        t = '<g id="t">' + "<g>" * (n - 1) + "</g>" * (n - 1) + "</g>"
        return wrap(s + t + "<g>" * (d - 2) + '<use href="#s"/>' + "</g>" * (d - 2))
    sanitize_svg(doc(3))  # 3 + 196 + 1 = 200 = 2 × MAX_DEPTH
    with pytest.raises(SvgRejected, match="nested too deeply"):
        sanitize_svg(doc(4))


@pytest.mark.parametrize("value", ["URL(#g)", "u\\rl(#g)", "a\\b"])
def test_unsafe_paint_becomes_none_and_other_attributes_are_dropped(value):
    el = ET.fromstring(sanitize_svg(wrap(f'<path d="M0 0" fill="{value}" stroke="{value}" font-family="{value}"/>')))[0]
    assert (el.get("fill"), el.get("stroke"), el.get("font-family")) == ("none", "none", None)


def test_style_wins_over_the_attribute_and_the_last_declaration_wins():
    el = ET.fromstring(sanitize_svg(wrap('<path d="M0 0" fill="black" stroke="#000" style="fill:red; fill:none"/>')))[0]
    assert (el.get("fill"), el.get("stroke")) == ("none", "#000")


def test_output_over_the_byte_cap_is_rejected(monkeypatch):
    monkeypatch.setattr(svg_sanitize, "MAX_BYTES", 1000)
    text = wrap("<text font-family='" + '"' * 300 + "'>x</text>")  # "가 &quot;로 늘어난다
    assert len(text.encode("utf-8")) < 1000
    with pytest.raises(SvgRejected):
        sanitize_svg(text)


def test_rejects_use_expansion_over_the_cap(monkeypatch):
    monkeypatch.setattr(svg_sanitize, "MAX_ELEMENTS", 12)
    body = '<defs><g id="a">' + '<path d="M0 0"/>' * 4 + '</g></defs>' + '<use href="#a"/>' * 3
    with pytest.raises(SvgRejected):
        sanitize_svg(wrap(body))


@pytest.mark.parametrize("bad", ['<!DOCTYPE svg [<!ENTITY a "b">]><svg/>', '<!doctype svg><svg/>', "<svg><path></svg>",
                                 f"<svg {NS}>&xxe;</svg>", "<html><body/></html>", "", "not xml"])
def test_rejects(bad):
    with pytest.raises(SvgRejected):
        sanitize_svg(bad)


def test_rejects_too_big(monkeypatch):
    monkeypatch.setattr(svg_sanitize, "MAX_BYTES", 50)
    with pytest.raises(SvgRejected):
        sanitize_svg(wrap('<path d="M0 0"/>'))


def test_rejects_too_many_elements(monkeypatch):
    monkeypatch.setattr(svg_sanitize, "MAX_ELEMENTS", 5)
    with pytest.raises(SvgRejected):
        sanitize_svg(wrap('<path d="M0 0"/>' * 6))


def nested(levels):
    return wrap("<g>" * levels + "</g>" * levels)


def test_depth_at_the_cap_is_accepted_and_one_deeper_is_rejected():
    assert tags(sanitize_svg(nested(svg_sanitize.MAX_DEPTH - 1))).count("g") == svg_sanitize.MAX_DEPTH - 1
    with pytest.raises(SvgRejected):
        sanitize_svg(nested(svg_sanitize.MAX_DEPTH))


def test_rejects_use_expansion_over_the_byte_cap(monkeypatch):
    monkeypatch.setattr(svg_sanitize, "MAX_BYTES", 1500)
    def doc(uses):
        return wrap('<defs><path id="a" d="M' + "0" * 300 + '"/></defs>' + '<use href="#a"/>' * uses)
    assert tags(sanitize_svg(doc(2))) == ["svg", "g", "path", "g", "path"]
    with pytest.raises(SvgRejected):
        sanitize_svg(doc(5))


@pytest.fixture
def copies(monkeypatch):
    """_expanded_copy(사본 뜨기) 호출 수를 센다."""
    calls = []
    real = svg_sanitize._expanded_copy
    monkeypatch.setattr(svg_sanitize, "_expanded_copy", lambda el, *a: calls.append(el) or real(el, *a))
    return calls


def test_no_copy_is_made_without_an_expandable_use(copies):
    body = "".join(f'<g id="x{n}"><g id="y{n}"><path d="M0 0"/></g></g>' for n in range(20))
    assert tags(sanitize_svg(wrap(body + '<use href="#nope"/>'))).count("g") == 40
    assert copies == []


@pytest.mark.parametrize("cap", ["MAX_ELEMENTS", "MAX_BYTES"])
def test_over_the_cap_is_rejected_before_any_copy(monkeypatch, copies, cap):
    body = '<defs><g id="a"><path d="M' + "0" * 300 + '"/></g></defs>' + '<use href="#a"/>' * 6
    monkeypatch.setattr(svg_sanitize, cap, 15 if cap == "MAX_ELEMENTS" else 1500)
    with pytest.raises(SvgRejected):
        sanitize_svg(wrap(body))
    assert copies == []


def test_one_copy_per_expanded_use(copies):
    out = sanitize_svg(wrap('<g id="a"><path d="M0 0"/><use href="#a"/></g><use href="#a"/><use href="#a"/>'))
    assert len(copies) == 3 and tags(out).count("path") == 4 and "use" not in tags(out)


@pytest.mark.parametrize("body,expected", [
    ('<use href="#b"><g id="a"><path d="M0 0"/></g></use><use href="#a"/>', ["svg", "g", "g", "path"]),
    ('<use href="#x"><path id="p" d="M0 0"/></use><use href="#p"/>', ["svg", "g", "path"])])
def test_use_may_point_at_an_element_inside_another_use(body, expected):
    out = sanitize_svg(wrap(body))
    assert tags(out) == expected and ET.fromstring(out).find(".//{*}path").get("d") == "M0 0"


@pytest.fixture
def link_calls(monkeypatch):
    """_link(use 하나를 풀 수 있는지 보기) 호출 수를 센다."""
    calls = []
    real = svg_sanitize._link
    monkeypatch.setattr(svg_sanitize, "_link", lambda use, *a: calls.append(use) or real(use, *a))
    return calls


N_UNUSED = 8_000


@pytest.mark.parametrize("body", [
    # (가) 견본 a 안에 a를 가리키는 use가 n개: 문서에서는 n번 풀리고, 사본 안에서는 모두 순환이라 버린다
    '<g id="a"><path d="M0 0"/>' + '<use href="#a"/>' * N_UNUSED + "</g>",
    # (나) 풀 수 없는 use n개를 품은 견본을 문서가 n번 부른다
    '<defs><g id="t"><path d="M0 0"/>' + '<use href="#nope"/>' * N_UNUSED + "</g></defs>" + '<use href="#t"/>' * N_UNUSED], ids=["self-cycle", "unresolved"])
def test_uses_left_out_of_the_result_are_not_rescanned_per_copy(link_calls, body):
    t0 = time.perf_counter()
    out = sanitize_svg(wrap(body))
    assert tags(out).count("path") == N_UNUSED + body.startswith("<g")      # 사본마다 path 하나(가에는 원래 것 하나 더)
    assert len(link_calls) <= 3 * N_UNUSED and time.perf_counter() - t0 < 5  # 일이 n의 상수 배 안이다


MARKER = ('<marker id="arrow" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">'
          '<path d="M0 0L6 3L0 6Z"/></marker>')
LINE = '<line x1="0" y1="0" x2="9" y2="0" stroke="#000" {}/>'


def test_keeps_marker_and_its_reference():
    out = sanitize_svg(wrap(f"<defs>{MARKER}</defs>" + LINE.format('marker-end="url(#arrow)"')))
    assert '<marker id="arrow"' in out and 'marker-end="url(#arrow)"' in out and "<defs>" in out
    assert all(a in out for a in ('markerWidth="6"', 'refX="5"', 'orient="auto"'))


def test_marker_defined_after_its_use_is_kept():
    out = sanitize_svg(wrap(LINE.format('marker-start=" url(#arrow) "') + MARKER))
    assert "<marker" in out and "marker-start=" in out


@pytest.mark.parametrize("value", ["url(#nope)", "url(other.svg#arrow)", "url(#arrow) url(#arrow)", "url('#arrow')", "arrow"])
def test_drops_marker_reference_it_cannot_resolve(value):
    assert "marker-end" not in sanitize_svg(wrap(MARKER + LINE.format(f'marker-end="{value}"')))


def test_paint_url_is_still_none():
    assert 'fill="none"' in sanitize_svg(wrap(MARKER + '<rect width="1" height="1" fill="url(#arrow)"/>'))


@pytest.mark.parametrize("ident", ["1a", "a b", "a)", ""])
def test_marker_with_bad_id_is_dropped(ident):
    out = sanitize_svg(wrap(f'<defs><marker id="{ident}"><path d="M0 0"/></marker></defs><path d="M1 1"/>'))
    assert "marker" not in out and "defs" not in out


def test_defs_keeps_only_markers():
    out = sanitize_svg(wrap(f'<defs><path id="p" d="M9 9"/>{MARKER}<pattern id="h"><path d="M8 8"/></pattern></defs>'))
    assert "<marker" in out and "pattern" not in out and 'id="p"' not in out and "M9 9" not in out


def test_second_marker_with_the_same_id_is_dropped():
    out = sanitize_svg(wrap(MARKER + '<marker id="arrow"><path d="M7 7"/></marker>'))
    assert out.count("<marker") == 1 and "M7 7" not in out


def test_marker_content_cannot_nest_or_reference_markers():
    inner = '<marker id="a"><path d="M0 0" marker-end="url(#a)"/><marker id="b"><path d="M1 1"/></marker></marker>'
    out = sanitize_svg(wrap(inner))
    assert out.count("<marker") == 1 and "marker-end" not in out and "M1 1" not in out


def test_use_pointing_at_a_marker_is_dropped():
    out = sanitize_svg(wrap(MARKER + '<use href="#arrow"/>'))
    assert "use" not in out and out.count("<marker") == 1 and "<g" not in out   # 풀어서 빈 <g>로 남기는 것도 틀린 것이다


def test_marker_reference_in_style_follows_the_same_rule():
    out = sanitize_svg(wrap(MARKER + LINE.format('style="marker-end:url(#arrow);marker-start:url(#nope)"')))
    assert 'marker-end="url(#arrow)"' in out and "marker-start" not in out


def test_style_cannot_change_marker_id():
    out = sanitize_svg(wrap(f'<defs><marker id="a" style="id:1x"><path d="M0 0"/></marker></defs>' + LINE.format('marker-end="url(#a)"')))
    assert '<marker id="a"' in out and "1x" not in out and 'marker-end="url(#a)"' in out


def test_style_cannot_swap_marker_ids():
    out = sanitize_svg(wrap('<marker id="a" style="id:b"><path d="M1 1"/></marker><marker id="b" style="id:a"><path d="M2 2"/></marker>'))
    root = ET.fromstring(out)
    assert [(m.get("id"), m[0].get("d")) for m in root] == [("a", "M1 1"), ("b", "M2 2")]


@pytest.mark.parametrize("body", [
    '<defs><defs><marker id="a"><path d="M0 0"/></marker></defs></defs>',
    '<defs><g><marker id="a"><path d="M0 0"/></marker></g></defs>'])
def test_marker_dropped_with_its_container_leaves_no_reference(body):
    out = sanitize_svg(wrap(body + LINE.format('marker-end="url(#a)"')))
    assert "marker" not in out


def test_dropped_marker_does_not_make_a_later_one_a_duplicate():
    out = sanitize_svg(wrap('<defs><g><marker id="a"><path d="M1 1"/></marker></g></defs>' + MARKER.replace('arrow', 'a')
                            + LINE.format('marker-end="url(#a)"')))
    assert out.count("<marker") == 1 and "M0 0L6 3" in out and 'marker-end="url(#a)"' in out

