import random
from collections import Counter, defaultdict

import pytest

from cadset.manifest import ManifestRow
from cadset.split import assign_splits


def row(path, source="uspto", group="g", raw_label="F16C") -> ManifestRow:
    return ManifestRow(path, source, path, "", "PD", raw_label, "", "train", group, "")


def make_rows(n_groups, per_group=3, source="uspto", raw_label="F16C") -> list[ManifestRow]:
    return [
        row(f"{source}/{raw_label}/{g}/{i}.png", source, f"{raw_label}-g{g:04d}", raw_label)
        for g in range(n_groups)
        for i in range(per_group)
    ]


def group_counts(rows) -> Counter:
    splits: dict[str, set] = defaultdict(set)
    for r in rows:
        splits[(r.source, r.group)].add(r.split)
    return Counter(next(iter(s)) for s in splits.values())


def test_groups_never_straddle_splits():
    out = assign_splits(make_rows(200))
    splits: dict[str, set] = defaultdict(set)
    for r in out:
        splits[r.group].add(r.split)
    assert len(splits) == 200
    assert all(len(s) == 1 for s in splits.values())


def test_ratios_per_source_and_label():
    out = assign_splits(make_rows(200) + make_rows(200, raw_label="F16H"))
    for label in ("F16C", "F16H"):
        c = group_counts([r for r in out if r.raw_label == label])
        assert abs(c["train"] / 200 - 0.8) <= 0.05
        assert abs(c["val"] / 200 - 0.1) <= 0.05
        assert abs(c["test"] / 200 - 0.1) <= 0.05


def test_deterministic():
    rows = make_rows(60)
    shuffled = rows[:]
    random.Random(1).shuffle(shuffled)
    a = assign_splits(rows, seed=7)
    assert a == assign_splits(rows, seed=7)
    by_path = {r.path: r.split for r in a}
    assert {r.path: r.split for r in assign_splits(shuffled, seed=7)} == by_path


def test_tiny_class_keeps_train_nonempty():
    out = assign_splits(make_rows(3))
    assert group_counts(out)["train"] >= 1
    assert all(len({r.split for r in out if r.group == g}) == 1 for g in {r.group for r in out})


def test_single_group_class_goes_to_train():
    out = assign_splits(make_rows(1))
    assert {r.split for r in out} == {"train"}


def test_unlabeled_source_is_split_too():
    rows = [row(f"a/{g}/{i}.png", "archive_tm", f"tm{g:03d}", "") for g in range(100) for i in range(2)]
    c = group_counts(assign_splits(rows))
    assert (c["train"], c["val"], c["test"]) == (80, 10, 10)


def test_five_groups_give_three_one_one_split():
    c = group_counts(assign_splits(make_rows(5, per_group=1)))
    assert (c["train"], c["val"], c["test"]) == (3, 1, 1)


def test_group_in_two_strata_is_error():
    rows = [row("a.png", group="p1", raw_label="F16C"), row("b.png", group="p1", raw_label="F16H")]
    with pytest.raises(ValueError, match="p1"):
        assign_splits(rows)


def test_same_group_name_in_two_sources_is_independent():
    rows = [row("a.png", "uspto", "x", "F16C"), row("b.png", "synth", "x", "shaft")]
    assert len(assign_splits(rows)) == 2


@pytest.mark.parametrize("ratios", [(0.5, 0.2, 0.2), (1.2, -0.1, -0.1), (0.8, 0.1)])
def test_bad_ratios_are_error(ratios):
    with pytest.raises(ValueError):
        assign_splits(make_rows(5), ratios=ratios)


def test_keeps_order_and_does_not_mutate_input():
    rows = make_rows(20)
    snapshot = list(rows)
    out = assign_splits(rows)
    assert [r.path for r in out] == [r.path for r in rows]
    assert rows == snapshot
    assert all(r.split == "train" for r in rows)


def test_ood_source_is_all_test():
    out = assign_splits(make_rows(30, per_group=1, source="synth_layout_ood", raw_label="tl_grid"))
    assert {r.split for r in out} == {"test"}


def test_layout_source_splits_per_preset():
    out = assign_splits(make_rows(20, per_group=1, source="synth_layout", raw_label="br_grid"))
    assert group_counts(out) == {"train": 16, "val": 2, "test": 2}


def test_other_sources_keep_their_split_when_layout_rows_are_added():
    old = make_rows(10, per_group=1) + make_rows(10, per_group=1, source="synth", raw_label="shaft")
    assert "".join({"train": "a", "val": "v", "test": "e"}[r.split] for r in assign_splits(old)) == "avaaaeaaaaaaaavaaaae"  # 고치기 전 값
    new = make_rows(20, per_group=1, source="synth_layout", raw_label="br_grid") + make_rows(
        30, per_group=1, source="synth_layout_ood", raw_label="tl_grid"
    )
    mixed = assign_splits(new[:20] + old + new[20:])
    assert [r.split for r in mixed if r.source in ("uspto", "synth")] == [r.split for r in assign_splits(old)]
