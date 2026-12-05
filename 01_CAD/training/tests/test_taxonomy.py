import pytest

from cadset.manifest import ALLOWED_LICENSE
from cadset.taxonomy import CATEGORIES, IPC_SUBCLASSES, LAYOUT_OOD_PRESETS, LAYOUT_PRESETS, SYNTH_FAMILIES, category_for

# 설계 6.1 초안 매핑표: (source, raw_label, category)
TABLE = [
    ("uspto", "B60B", "wheels"),
    ("uspto", "B60C", "tires"),
    ("uspto", "B60D", "vehicle_coupling"),
    ("uspto", "B60G", "suspension"),
    ("uspto", "B60K", "powertrain"),
    ("uspto", "B60R", "vehicle_accessories"),
    ("uspto", "B60T", "brakes"),
    ("uspto", "F16B", "fasteners"),
    ("uspto", "F16C", "bearings"),
    ("uspto", "F16D", "clutches_couplings"),
    ("synth", "flange_coupling", "clutches_couplings"),
    ("uspto", "F16H", "gears"),
    ("synth", "gear", "gears"),
    ("uspto", "F16J", "pistons"),
    ("uspto", "F16K", "valves"),
    ("synth", "valve", "valves"),
    ("synth", "valve_body", "valves"),
    ("uspto", "F16L", "pipes"),
    ("synth", "shaft", "shafts"),
    ("synth", "shaft_assembly", "shafts"),
    ("synth", "flange", "flanges"),
    ("synth", "adapter", "flanges"),
    ("synth", "housing", "housings"),
    ("synth", "bracket", "brackets"),
    ("synth", "bracket_mount", "brackets"),
    ("synth", "pulley", "pulleys"),
    ("synth", "cover_plate", "covers"),
]


def test_counts():
    assert len(IPC_SUBCLASSES) == 14
    assert len(SYNTH_FAMILIES) == 13
    assert len(CATEGORIES) == 21


@pytest.mark.parametrize("ipc", IPC_SUBCLASSES)
def test_every_ipc_maps_into_categories(ipc):
    assert category_for("uspto", ipc) in CATEGORIES


@pytest.mark.parametrize("family", SYNTH_FAMILIES)
def test_every_family_maps_into_categories(family):
    assert category_for("synth", family) in CATEGORIES


def test_all_14_ipc_and_13_families_are_covered_by_table():
    assert {r for s, r, _ in TABLE if s == "uspto"} == set(IPC_SUBCLASSES)
    assert {r for s, r, _ in TABLE if s == "synth"} == set(SYNTH_FAMILIES)


@pytest.mark.parametrize("source,raw,expected", TABLE)
def test_mapping_table(source, raw, expected):
    assert category_for(source, raw) == expected


def test_categories_are_exactly_the_table_plus_airbag():
    assert CATEGORIES == {c for _, _, c in TABLE} | {"airbag_module"}


def test_patent_and_synth_labels_meet_in_one_category():
    assert category_for("uspto", "F16K") == category_for("synth", "valve_body") == "valves"


def test_unlabelled_sources_give_empty_string():
    assert category_for("archive_tm", "") == ""
    assert category_for("kaggle_2d", "") == ""


def test_airbag_source_is_its_own_category():
    assert category_for("kaggle_airbag", "") == "airbag_module"
    assert category_for("kaggle_airbag", "anything") == "airbag_module"


@pytest.mark.parametrize("source", ["uspto", "synth"])
def test_unknown_raw_label_raises(source):
    with pytest.raises(KeyError):
        category_for(source, "nope")


def test_unknown_source_raises():
    with pytest.raises(KeyError):
        category_for("nowhere", "")


def test_every_manifest_source_is_accepted():
    valid = {"uspto": "F16K", "synth": "valve", "synth_layout": "br_grid", "synth_layout_ood": "tl_grid"}
    for source in ALLOWED_LICENSE:
        category_for(source, valid.get(source, ""))


def test_layout_presets_have_empty_category():
    assert len(LAYOUT_PRESETS) + len(LAYOUT_OOD_PRESETS) == 10
    assert all(category_for("synth_layout", p) == "" for p in LAYOUT_PRESETS)
    assert all(category_for("synth_layout_ood", p) == "" for p in LAYOUT_OOD_PRESETS)


def test_layout_unknown_preset_is_key_error():
    with pytest.raises(KeyError):
        category_for("synth_layout", "nope")


def test_layout_preset_under_wrong_source_is_key_error():
    with pytest.raises(KeyError):
        category_for("synth_layout", "tl_grid")
    with pytest.raises(KeyError):
        category_for("synth_layout_ood", "br_grid")


def test_layout_presets_are_disjoint():
    assert set(LAYOUT_PRESETS) & set(LAYOUT_OOD_PRESETS) == set()
