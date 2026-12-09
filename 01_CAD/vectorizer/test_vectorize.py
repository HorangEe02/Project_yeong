from vectorize import extract_svg, render_allowed


def test_extract_svg_takes_the_first_closed_svg():
    assert extract_svg('noise <svg viewBox="0 0 2048 2048"><path d="M0 0"/></svg> tail') == '<svg viewBox="0 0 2048 2048"><path d="M0 0"/></svg>'


def test_extract_svg_unclosed_is_none():
    assert extract_svg('<svg viewBox="0 0 2048 2048"><path d="M0 0"/>') is None


def test_extract_svg_no_svg_is_none():
    assert extract_svg("I cannot draw this.") is None


def test_render_refuses_external_references():
    for ok in ("<svg><path d='M0 0'/></svg>", '<svg><use href="#a"/></svg>', '<svg xmlns:xlink="x"><use xlink:href="#a"/></svg>'):
        assert render_allowed(ok) is True
    for bad in ('<svg><image href="file:///c:/x.png"/></svg>', '<svg><image href="#a"/></svg>', '<svg><use href="http://x/a.svg#a"/></svg>',
                "<svg><use href='file:///c:/x.svg#a'/></svg>", '<svg><use href=#a /></svg>', '<svg><a href="data:x"/></svg>',
                '<!DOCTYPE svg><svg/>', '<!ENTITY a "b"><svg/>'):
        assert render_allowed(bad) is False


def test_importing_does_not_load_torch():
    import sys, vectorize
    assert "torch" not in sys.modules and len(vectorize.REVISION) == 40


def test_local_easydict_is_used_and_reads_by_attribute():
    from pathlib import Path
    import easydict
    assert Path(easydict.__file__).resolve().parent == Path(__file__).resolve().parent  # 설치된 같은 이름 패키지가 아니라 이 폴더의 것
    d = easydict.EasyDict(a=1, b=[])
    assert isinstance(d, dict) and d.a == 1 and d.b == [] and d.get("missing", 7) == 7
    assert hasattr(d, "missing") is False
    d.c = 2
    assert d["c"] == 2


def test_render_refuses_a_size_out_of_range(tmp_path):
    import pytest
    from vectorize import main
    svg = tmp_path / "a.svg"
    svg.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    for size in ("0", "4097"):
        with pytest.raises(SystemExit) as e:  # 끝 코드 1(글로 끝냄)
            main(["--render", str(svg), "--out", str(tmp_path / "a.png"), "--size", size])
        assert isinstance(e.value.code, str) and not (tmp_path / "a.png").exists()
