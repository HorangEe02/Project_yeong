import json
from itertools import product

import numpy as np
import pytest
from PIL import Image

from cadset.synth.generate import COCO_REL, generate_one, main
from cadset.synth.parts import ASSEMBLY_FAMILIES
from cadset.taxonomy import SYNTH_FAMILIES
from tests.synth_asserts import (
    assert_graph_nonempty,
    assert_margin_blank,
    assert_no_ink_outside_regions,
    assert_region_boxes_tight,
    assert_regions_contain_ink,
    assert_regions_valid,
    dark,
    overlaps,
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


def test_families_are_visually_distinct(sample):
    # 유형마다 seed 0으로 한 장씩, 256×181로 줄인 이진 이미지 13장이 서로 전부 다르다
    thumbs = {}
    for family in SYNTH_FAMILIES:
        mask = Image.fromarray(dark(sample(family, 0)).astype(np.uint8) * 255)
        thumbs[family] = (np.asarray(mask.resize((256, 181), Image.BOX)) > 0).tobytes()
    assert len(set(thumbs.values())) == len(SYNTH_FAMILIES)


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
