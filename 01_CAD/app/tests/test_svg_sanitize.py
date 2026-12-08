"""SVG 거르기 테스트: 허용 목록 밖의 요소·속성은 버리고, 받을 수 없는 글은 거부한다"""

from __future__ import annotations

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
                                  '<symbol id="s"><path d="M2 2"/></symbol><use href="#s"/>'])
def test_drops_use_it_cannot_inline(body):
    out = sanitize_svg(wrap('<defs><path id="arrow" d="M1 1"/></defs>' + body + '<path d="M0 0"/>'))
    assert tags(out) == ["svg", "path"] and 'd="M0 0"' in out


def test_use_inside_a_target_is_not_expanded():
    out = sanitize_svg(wrap('<defs><g id="a"><path d="M1 1"/><use href="#a"/></g></defs><use href="#a"/>'))
    assert tags(out) == ["svg", "g", "g", "path"]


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
    """_without_use(사본 뜨기) 호출 수를 센다."""
    calls = []
    real = svg_sanitize._without_use
    monkeypatch.setattr(svg_sanitize, "_without_use", lambda el: calls.append(el) or real(el))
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
