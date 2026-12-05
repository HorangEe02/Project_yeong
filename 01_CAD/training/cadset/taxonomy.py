"""원라벨(IPC 서브클래스, 합성 부품 유형)을 분류 헤드의 카테고리로 옮기는 체계(설계 6.1 초안)."""

_IPC_TO_CATEGORY: dict[str, str] = {
    "B60B": "wheels",
    "B60C": "tires",
    "B60D": "vehicle_coupling",
    "B60G": "suspension",
    "B60K": "powertrain",
    "B60R": "vehicle_accessories",
    "B60T": "brakes",
    "F16B": "fasteners",
    "F16C": "bearings",
    "F16D": "clutches_couplings",
    "F16H": "gears",
    "F16J": "pistons",
    "F16K": "valves",
    "F16L": "pipes",
}

_FAMILY_TO_CATEGORY: dict[str, str] = {
    "shaft": "shafts",
    "flange": "flanges",
    "housing": "housings",
    "bracket": "brackets",
    "valve": "valves",
    "gear": "gears",
    "adapter": "flanges",
    "shaft_assembly": "shafts",
    "flange_coupling": "clutches_couplings",
    "valve_body": "valves",
    "bracket_mount": "brackets",
    "pulley": "pulleys",
    "cover_plate": "covers",
}

# 배치를 흔든 합성 출처의 프리셋. 학습용과 시험 전용(OOD)이 겹치지 않는다.
LAYOUT_PRESETS: tuple[str, ...] = ("br_grid", "bl_grid", "br_compact", "bottom_strip", "tr_grid", "a2_br_grid")
LAYOUT_OOD_PRESETS: tuple[str, ...] = ("tl_grid", "bc_compact", "a2_br_stack", "a2_portrait_strip")

IPC_SUBCLASSES: tuple[str, ...] = tuple(_IPC_TO_CATEGORY)
SYNTH_FAMILIES: tuple[str, ...] = tuple(_FAMILY_TO_CATEGORY)

# 출처 전체가 한 카테고리인 곳은 원라벨을 보지 않는다. ""는 라벨 없는 출처.
_WHOLE_SOURCE: dict[str, str] = {
    "kaggle_airbag": "airbag_module",
    "archive_tm": "",
    "kaggle_2d": "",
}
_BY_LABEL: dict[str, dict[str, str]] = {
    "uspto": _IPC_TO_CATEGORY,
    "synth": _FAMILY_TO_CATEGORY,
    "synth_layout": dict.fromkeys(LAYOUT_PRESETS, ""),
    "synth_layout_ood": dict.fromkeys(LAYOUT_OOD_PRESETS, ""),
}

CATEGORIES: frozenset[str] = frozenset(_IPC_TO_CATEGORY.values()) | frozenset(
    _FAMILY_TO_CATEGORY.values()
) | {"airbag_module"}


def category_for(source: str, raw_label: str) -> str:
    """모르는 source, 또는 uspto·synth·배치 출처의 모르는 원라벨이면 KeyError."""
    if source in _WHOLE_SOURCE:
        return _WHOLE_SOURCE[source]
    return _BY_LABEL[source][raw_label]
