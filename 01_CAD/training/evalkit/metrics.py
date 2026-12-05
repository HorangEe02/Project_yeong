import numpy as np


def _top(rel: np.ndarray, k: int) -> np.ndarray:
    return np.asarray(rel, dtype=float)[:k]


def precision_at_k(rel: np.ndarray, k: int = 5) -> float:
    return float(_top(rel, k).sum() / k)  # 길이가 짧아도 분모는 k


def average_precision_at_k(rel: np.ndarray, n_relevant: int, k: int = 10) -> float:
    if n_relevant <= 0:
        raise ValueError("n_relevant must be positive")
    r = _top(rel, k)
    prec = np.cumsum(r) / np.arange(1, len(r) + 1)
    return float((prec * r).sum() / min(n_relevant, k))


def ndcg_at_k(rel: np.ndarray, n_relevant: int, k: int = 10) -> float:
    if n_relevant <= 0:
        raise ValueError("n_relevant must be positive")
    r = _top(rel, k)
    dcg = (r / np.log2(np.arange(2, len(r) + 2))).sum()
    idcg = (1 / np.log2(np.arange(2, min(n_relevant, k) + 2))).sum()
    return float(dcg / idcg)


def reciprocal_rank_at_k(rel: np.ndarray, k: int = 10) -> float:
    hits = np.flatnonzero(_top(rel, k))
    return float(1 / (hits[0] + 1)) if len(hits) else 0.0


def bootstrap_ci(
    values: np.ndarray, n_boot: int = 2000, seed: int = 0
) -> tuple[float, float, float]:
    v = np.asarray(values, dtype=float)
    if v.size == 0:
        raise ValueError("values is empty")
    rng = np.random.default_rng(seed)
    means = v[rng.integers(0, v.size, (n_boot, v.size))].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(v.mean()), float(lo), float(hi)


def paired_bootstrap_diff(
    a: np.ndarray, b: np.ndarray, n_boot: int = 2000, seed: int = 0
) -> tuple[float, float, float]:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != b.shape:
        raise ValueError("a and b must have the same length")
    return bootstrap_ci(a - b, n_boot, seed)


def cluster_bootstrap_ci(
    values: np.ndarray, clusters: list[str], n_boot: int = 2000, seed: int = 0
) -> tuple[float, float, float]:
    v = np.asarray(values, dtype=float)
    if v.size == 0:
        raise ValueError("values is empty")
    if v.size != len(clusters):
        raise ValueError(f"values has {v.size} items for {len(clusters)} clusters")
    _, idx = np.unique(np.asarray(clusters), return_inverse=True)
    sums, counts = np.bincount(idx, weights=v), np.bincount(idx)
    if len(counts) < 2:
        raise ValueError("need at least 2 clusters")
    # 군집을 통째로 다시 뽑고, 평균은 군집 평균의 평균이 아니라 항목 평균이다
    pick = np.random.default_rng(seed).integers(0, len(counts), size=(n_boot, len(counts)))
    means = sums[pick].sum(axis=1) / counts[pick].sum(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(v.mean()), float(lo), float(hi)
