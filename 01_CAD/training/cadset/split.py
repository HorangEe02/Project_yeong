"""매니페스트 행을 train/val/test로 나눈다. 그룹(특허, 매뉴얼, 합성 표본 등)은 쪼개지 않고,
(source, raw_label)별로 따로 나눠 층마다 비율이 같게 한다. 같은 행은 입력 순서와 무관하게 늘 같은 분할을 받는다."""
import dataclasses
import math
import random

from cadset.manifest import ManifestRow

TEST_ONLY_SOURCES: frozenset[str] = frozenset({"synth_layout_ood"})  # 분포 밖 시험용이라 학습에 쓰지 않는다


def assign_splits(
    rows: list[ManifestRow], seed: int = 42, ratios: tuple[float, float, float] = (0.8, 0.1, 0.1)
) -> list[ManifestRow]:
    if len(ratios) != 3 or min(ratios) < 0 or not math.isclose(sum(ratios), 1.0, abs_tol=1e-9):
        raise ValueError(f"ratios는 합이 1인 음이 아닌 수 3개여야 함: {ratios!r}")

    group_label: dict[tuple[str, str], str] = {}
    for r in rows:
        first = group_label.setdefault((r.source, r.group), r.raw_label)
        if first != r.raw_label:
            raise ValueError(
                f"그룹 {r.group!r}(source {r.source!r})에 raw_label이 둘: {first!r}, {r.raw_label!r}"
            )

    strata: dict[tuple[str, str], list[str]] = {}
    for (source, group), label in group_label.items():
        strata.setdefault((source, label), []).append(group)

    split_of: dict[tuple[str, str], str] = {}
    for (source, label), groups in strata.items():
        if source in TEST_ONLY_SOURCES:
            split_of.update(((source, g), "test") for g in groups)
            continue
        groups.sort()
        random.Random(f"{seed}|{source}|{label}").shuffle(groups)
        n = len(groups)
        n_val = int(n * ratios[1] + 0.5)
        n_test = int(n * ratios[2] + 0.5)
        while n_val + n_test >= n and n_val + n_test > 0:
            if n_test > 0:
                n_test -= 1
            else:
                n_val -= 1
        for i, g in enumerate(groups):
            split_of[(source, g)] = "val" if i < n_val else "test" if i < n_val + n_test else "train"

    return [dataclasses.replace(r, split=split_of[(r.source, r.group)]) for r in rows]
