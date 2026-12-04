import json
from itertools import combinations, product

import ezdxf
import numpy as np
import pytest
from PIL import Image

from cadset.synth.generate import COCO_REL, generate_one, main
from cadset.synth.parts import ASSEMBLY_FAMILIES, ASSEMBLY_ITEMS
from cadset.synth.sheet import LAYER_DIM, LAYER_SHEET
from cadset.taxonomy import SYNTH_FAMILIES
from tests.synth_asserts import (
    assert_entities_on_known_layers,
    assert_graph_nonempty,
    assert_margin_blank,
    assert_no_ink_outside_regions,
    assert_region_boxes_tight,
    assert_regions_contain_ink,
    assert_regions_valid,
    assert_same_output,
    dark,
    overlaps,
    pixel_rect,
)

SEEDS = range(3)


@pytest.fixture
def root(tmp_path):
    return tmp_path / "with space"


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    """(family, seed) → 생성된 표본. 여러 테스트가 같은 표본을 한 번만 렌더링하게 모듈 안에서 캐시한다."""
    r = tmp_path_factory.mktemp("families") / "with space"
    cache = {}

    def get(family, seed):
        if (family, seed) not in cache:
            cache[family, seed] = generate_one(f"{family}_{seed:05d}", family, seed, r)
        return cache[family, seed]

    return get


@pytest.mark.parametrize("family", SYNTH_FAMILIES)
def test_every_family_generates(family, sample):
    # Task 4의 영역·잉크·그래프 단언과 픽셀 단위 라벨 검사를 유형마다 seed 0~2로 반복
    for seed in SEEDS:
        s = sample(family, seed)
        assert s.family == family
        assert_regions_valid(s)
        assert_regions_contain_ink(s)
        assert_margin_blank(s)
        assert_no_ink_outside_regions(s)
        assert_region_boxes_tight(s)
    pytest.importorskip("torch_geometric")
    assert_graph_nonempty(sample(family, 0))


def test_unknown_family_raises(root):
    assert "bolt" not in SYNTH_FAMILIES
    with pytest.raises(ValueError):
        generate_one("x", "bolt", 0, root)


THUMB = (128, 96)


def view_thumbnail(s) -> np.ndarray:
    """dimension_area 상자들의 합집합만 잘라 THUMB 크기로 줄인 이진 이미지. 표제란·부품표 글자와 배치 위치에 무관하다."""
    rects = [pixel_rect(b, s) for n, b in s.regions if n == "dimension_area"]
    x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
    x1, y1 = max(r[2] for r in rects), max(r[3] for r in rects)
    crop = Image.fromarray(dark(s)[y0:y1, x0:x1].astype(np.uint8) * 255)
    return np.asarray(crop.resize(THUMB, Image.BOX)) > 0


def test_families_are_visually_distinct(sample):
    # 유형마다 seed 0으로 한 장씩, 뷰 영역만 잘라 줄인 이진 이미지 13장이 서로 전부 다르다
    thumbs = {f: view_thumbnail(sample(f, 0)) for f in SYNTH_FAMILIES}
    for a, b in combinations(SYNTH_FAMILIES, 2):
        assert (thumbs[a] != thumbs[b]).any(), (a, b)


@pytest.mark.parametrize("family", SYNTH_FAMILIES)
def test_entities_on_known_layers(family, sample):
    assert_entities_on_known_layers(sample(family, 0))


@pytest.mark.parametrize("family", SYNTH_FAMILIES)
def test_same_seed_same_output(family, sample, root):
    assert_same_output(sample(family, 1), generate_one(f"{family}_00001", family, 1, root))


def parts_table_rows(s) -> list[tuple[str, ...]]:
    """DXF의 부품표 글자를 행마다 (ITEM, DESCRIPTION, MATERIAL)로, 항목 1부터. 머리행은 뺀다."""
    (box,) = [b for n, b in s.regions if n == "parts_table"]
    rows = {}
    for e in ezdxf.readfile(s.dxf_path).modelspace():
        if e.dxftype() != "TEXT" or e.dxf.layer != LAYER_SHEET:
            continue
        x, y = e.dxf.insert.x, e.dxf.insert.y
        if box.x0 < x < box.x1 and box.y0 < y < box.y1:
            rows.setdefault(round(y, 3), []).append((x, e.dxf.text))
    ordered = [tuple(text for _, text in sorted(cells)) for _, cells in sorted(rows.items())]
    assert ordered[0] == ("ITEM", "DESCRIPTION", "MATERIAL")
    return ordered[1:]


def balloon_numbers(s) -> list[int]:
    msp = ezdxf.readfile(s.dxf_path).modelspace()
    return sorted(int(e.dxf.text) for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == LAYER_DIM and e.dxf.text.isdigit())


@pytest.mark.parametrize("family", sorted(ASSEMBLY_FAMILIES))
def test_assembly_parts_table_matches_balloons(family, sample):
    items = ASSEMBLY_ITEMS[family]
    for seed in range(5):
        s = sample(family, seed)
        rows = parts_table_rows(s)
        assert [(r[0], r[1]) for r in rows] == [(str(i), name) for i, name in enumerate(items, 1)], (family, seed)
        assert balloon_numbers(s) == list(range(1, len(items) + 1)), (family, seed)


# 조립도 부품표를 고치기 전에 잡은 값. 조립이 아닌 유형의 영역은 그대로여야 한다(PNG 바이트는 기계마다 다를 수 있어 영역만 본다)
_UNCHANGED = {
    ("shaft", 0): (("title_block", (230.0, 10.0, 410.0, 50.0)), ("dimension_area", (37.85053683327501, 76.31134451918314, 183.85053683327502, 150.81054083294225)), ("dimension_area", (210.85053683327502, 87.81134451918314, 263.7812546901436, 143.94791115500823))),
    ("shaft", 1): (("title_block", (230.0, 10.0, 410.0, 50.0)), ("parts_table", (230.0, 50.0, 410.0, 85.0)), ("dimension_area", (18.997204396507748, 168.7753700068595, 149.99720439650775, 243.27456632061862)), ("dimension_area", (176.99720439650775, 180.2753700068595, 229.92792225337638, 236.4119366426846))),
    ("flange", 0): (("title_block", (230.0, 10.0, 410.0, 50.0)), ("dimension_area", (113.16159345648242, 76.58289054791375, 244.16159345648242, 217.00458686167286)), ("dimension_area", (259.1615934564824, 77.50458686167286, 308.6615934564824, 227.00378317543198))),
    ("flange", 1): (("title_block", (230.0, 10.0, 410.0, 50.0)), ("parts_table", (230.0, 50.0, 410.0, 85.0)), ("dimension_area", (122.88550188773797, 99.51265229557056, 263.885501887738, 249.93434860932967)), ("dimension_area", (278.885501887738, 100.43434860932967, 330.385501887738, 259.9335449230888))),
}


@pytest.mark.parametrize("key", sorted(_UNCHANGED))
def test_non_assembly_output_unchanged(key, sample):
    got = [(n, (b.x0, b.y0, b.x1, b.y1)) for n, b in sample(*key).regions]
    want = _UNCHANGED[key]
    assert [n for n, _ in got] == [n for n, _ in want]
    for (_, g), (_, w) in zip(got, want):
        assert g == pytest.approx(w, abs=1e-6)


@pytest.mark.parametrize("family", sorted(ASSEMBLY_FAMILIES))
def test_assembly_families_always_have_parts_table(family, sample):
    for seed in range(5):
        names = [n for n, _ in sample(family, seed).regions]
        assert names.count("parts_table") == 1, (family, seed)


def test_views_stay_inside_drawing_area(sample):
    # 13종 × seed 0~2: dimension_area가 표제란·부품표와 겹치지 않는다
    for family, seed in product(SYNTH_FAMILIES, SEEDS):
        regions = sample(family, seed).regions
        tables = [b for n, b in regions if n != "dimension_area"]
        for v in (b for n, b in regions if n == "dimension_area"):
            assert not any(overlaps(v, t) for t in tables), (family, seed, v)


def test_main_writes_one_sample_per_family(root):
    assert main(["--per-family", "1", "--root", str(root)]) == 0
    assert len(list((root / "images").rglob("*.png"))) == len(SYNTH_FAMILIES)
    assert len(list((root / "dxf").rglob("*.dxf"))) == len(SYNTH_FAMILIES)
    coco = json.loads((root / COCO_REL).read_text(encoding="utf-8"))
    assert len(coco["images"]) == len(SYNTH_FAMILIES)
