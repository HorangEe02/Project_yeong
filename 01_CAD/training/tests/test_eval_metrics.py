import numpy as np
import pytest

from evalkit.metrics import (
    average_precision_at_k,
    bootstrap_ci,
    cluster_bootstrap_ci,
    ndcg_at_k,
    paired_bootstrap_diff,
    precision_at_k,
    reciprocal_rank_at_k,
)

REL = np.array([1, 0, 1, 0, 0, 0, 0, 0, 0, 0])


def test_precision_at_5():
    assert precision_at_k(np.array([1, 0, 1, 0, 0])) == pytest.approx(0.4)
    assert precision_at_k(np.array([1, 1])) == pytest.approx(0.4)


def test_ap_at_10_few_relevant():
    assert average_precision_at_k(REL, 2) == pytest.approx(0.8333, abs=1e-4)


def test_ap_at_10_many_relevant():
    assert average_precision_at_k(REL, 20) == pytest.approx(0.16667, abs=1e-4)


def test_ap_ignores_ranks_after_k():
    longer = np.concatenate([REL, [1]])
    assert average_precision_at_k(longer, 2) == average_precision_at_k(REL, 2)


def test_ndcg_at_10():
    rel = np.zeros(10)
    rel[1] = 1
    assert ndcg_at_k(rel, 1) == pytest.approx(0.63093, abs=1e-5)
    assert ndcg_at_k(np.array([1, 1, 0]), 2) == pytest.approx(1.0)


def test_rr_at_10():
    assert reciprocal_rank_at_k(np.array([0, 0, 1])) == pytest.approx(1 / 3)
    assert reciprocal_rank_at_k(np.array([0] * 10 + [1])) == 0.0


def test_zero_relevant_is_error():
    with pytest.raises(ValueError):
        average_precision_at_k(REL, 0)
    with pytest.raises(ValueError):
        ndcg_at_k(REL, 0)


def test_bootstrap_constant():
    assert bootstrap_ci(np.full(20, 0.7)) == pytest.approx((0.7, 0.7, 0.7))


def test_bootstrap_interval():
    mean, lo, hi = bootstrap_ci(np.array([0] * 50 + [1] * 50))
    assert mean == pytest.approx(0.5)
    assert 0.38 < lo < 0.45
    assert 0.55 < hi < 0.62


def test_bootstrap_deterministic():
    v = np.linspace(0, 1, 37)
    assert bootstrap_ci(v, seed=1) == bootstrap_ci(v, seed=1)
    assert bootstrap_ci(v, seed=1)[1:] != bootstrap_ci(v, seed=2)[1:]


def test_bootstrap_empty_is_error():
    with pytest.raises(ValueError):
        bootstrap_ci(np.array([]))


def test_paired_diff():
    b = np.linspace(0, 0.8, 30)
    assert paired_bootstrap_diff(b, b) == pytest.approx((0, 0, 0), abs=1e-9)
    assert paired_bootstrap_diff(b + 0.1, b) == pytest.approx((0.1, 0.1, 0.1), abs=1e-9)


def test_paired_diff_length_mismatch():
    with pytest.raises(ValueError):
        paired_bootstrap_diff(np.zeros(3), np.zeros(4))


def _blocks(*block_values):
    """군집 이름 c0, c1, ... 마다 (값, 개수)를 이어 붙인 (값, 군집) 쌍."""
    vals = np.concatenate([np.full(n, v, dtype=float) for v, n in block_values])
    return vals, [f"c{i}" for i, (_, n) in enumerate(block_values) for _ in range(n)]


def test_cluster_bootstrap_pools_items():
    mean, _, _ = cluster_bootstrap_ci(np.array([1, 0, 0, 0]), ["a", "b", "b", "b"])
    assert mean == pytest.approx(0.25)  # 군집 평균의 평균이면 0.5


def test_cluster_bootstrap_two_clusters():
    v = np.array([1.0] * 20 + [0.0] * 20)
    assert cluster_bootstrap_ci(v, ["a"] * 20 + ["b"] * 20) == (0.5, 0.0, 1.0)


def test_cluster_bootstrap_wider_than_item_level():
    v, c = _blocks(*[(0, 20)] * 4, *[(1, 20)] * 4)
    _, lo, hi = cluster_bootstrap_ci(v, c)
    _, item_lo, item_hi = bootstrap_ci(v)
    assert hi - lo > item_hi - item_lo


def test_cluster_bootstrap_one_cluster_gain():
    v, c = _blocks((0.6, 40), (0, 40), (0, 40), (0, 40))
    mean, lo, hi = cluster_bootstrap_ci(v, c)
    assert mean == pytest.approx(0.15) and lo == 0.0 and hi > mean


def test_cluster_bootstrap_deterministic():
    v, c = np.linspace(0, 1, 40), [f"c{i:02d}" for i in range(40)]
    assert cluster_bootstrap_ci(v, c) == cluster_bootstrap_ci(v, c)
    assert cluster_bootstrap_ci(v, c, seed=0)[1:] != cluster_bootstrap_ci(v, c, seed=1)[1:]


def test_cluster_bootstrap_errors():
    with pytest.raises(ValueError):
        cluster_bootstrap_ci(np.array([1.0, 0.0]), ["a"])
    with pytest.raises(ValueError):
        cluster_bootstrap_ci(np.array([]), [])
    with pytest.raises(ValueError):
        cluster_bootstrap_ci(np.array([1.0, 0.0]), ["a", "a"])
