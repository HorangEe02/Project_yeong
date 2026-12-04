import dataclasses

import numpy as np
import pytest

from cadset.manifest import ManifestError, ManifestIndex
from evalkit.retrieval import Embeddings, evaluate_retrieval, load_embeddings, main, save_embeddings
from evalkit.runs import load_run, subset_digest
from tests.eval_fixtures import make_index

A, B, C = "F16C", "F16H", "F16K"  # bearings, gears, valves
_ONEHOT = {A: [1, 0, 0], B: [0, 1, 0], C: [0, 0, 1]}


def _specs(n_a_index, n_b_index, queries=(A, B)):
    return ([("uspto", A, "train")] * n_a_index + [("uspto", B, "val")] * n_b_index
            + [("uspto", q, "test") for q in queries])


def _emb(index, vec=lambda r: _ONEHOT[r.raw_label]) -> Embeddings:
    return Embeddings([r.path for r in index.rows], np.array([vec(r) for r in index.rows], dtype=np.float32))


def _run(index, emb, source="uspto"):
    return evaluate_retrieval(index, source, emb, name="t", model="m", config={}, notes="", date="2026-12-04")


def _item(run, index, category, metric):
    paths = {r.path: r for r in index.rows}
    return next(v for i, v in zip(run.ids, run.per_item[metric]) if paths[i].raw_label == category)


def test_perfect_embeddings(tmp_path):
    index = make_index(tmp_path, _specs(6, 6))
    run = _run(index, _emb(index))
    assert run.summary["p_at_5"] == [1.0, 1.0, 1.0]
    assert run.summary["ap_at_10"] == [1.0, 1.0, 1.0]
    assert run.task == "retrieval"


def test_known_ranking(tmp_path):
    # 순위는 스펙 위치 순서: 관련, 무관, 관련, 무관, 관련, 무관
    specs = [("uspto", A if i % 2 == 0 else B, "train") for i in range(6)] + [("uspto", A, "test"), ("uspto", B, "test")]
    index = make_index(tmp_path, specs)

    def vec(r):
        i = int(r.source_id.split("_")[1])
        if i < 6:
            return [np.cos(0.1 * i), np.sin(0.1 * i)]
        return [1.0, 0.0] if r.raw_label == A else [0.0, 1.0]

    run = _run(index, _emb(index, vec))
    assert _item(run, index, A, "p_at_5") == pytest.approx(0.6)
    assert _item(run, index, A, "ap_at_10") == pytest.approx((1 + 2 / 3 + 3 / 5) / 3)


def test_few_relevant_in_index(tmp_path):
    index = make_index(tmp_path, _specs(3, 6))
    run = _run(index, _emb(index))
    assert _item(run, index, A, "p_at_5") == pytest.approx(0.6)
    assert _item(run, index, A, "ap_at_10") == pytest.approx(1.0)


def test_query_without_relevant_is_skipped(tmp_path):
    index = make_index(tmp_path, _specs(6, 6, queries=(A, B, C)))
    run = _run(index, _emb(index))
    assert run.config["skipped_queries"] == 1
    assert run.config["n_queries"] == 3 and run.config["n_categories"] == 3
    assert len(run.ids) == 2 and run.summary["p_at_5"][0] == 1.0


def test_ties_are_deterministic(tmp_path):
    index = make_index(tmp_path, _specs(6, 6))
    emb = _emb(index, lambda r: [1, 1, 1])
    a, b = _run(index, emb), _run(index, emb)
    assert a == b
    # 인덱스는 path 오름차순이라 F16C(A) 6건이 먼저 온다
    assert _item(a, index, A, "p_at_5") == 1.0
    assert _item(a, index, B, "p_at_5") == 0.0


def test_other_sources_do_not_leak(tmp_path):
    base = [("uspto", "F16H", "train")] * 6 + [("uspto", "F16K", "train")] * 6 + [("uspto", "F16H", "test"), ("uspto", "F16K", "test")]
    plain = make_index(tmp_path / "a", base)
    extra = make_index(tmp_path / "b", base + [("synth", "gear", "train")] * 6 + [("synth", "valve", "test")] * 2)
    vec = lambda r: [1, 0] if r.category == "gears" else [0, 1]  # noqa: E731
    r1, r2 = _run(plain, _emb(plain, vec)), _run(extra, _emb(extra, vec))
    assert (r1.per_item, r1.summary, r1.config) == (r2.per_item, r2.summary, r2.config)
    assert r1.ids == r2.ids and r1.subset_digest == r2.subset_digest


def test_unlabeled_rows_are_not_indexed(tmp_path):
    index = make_index(tmp_path, _specs(6, 6))
    extra = dataclasses.replace(index.rows[0], path="images/uspto/none/x.png", category="", split="train")
    index2 = ManifestIndex(index.root, index.rows + [extra])
    run = _run(index2, _emb(index2))
    assert run.config["n_index"] == 12
    assert run.subset_digest == subset_digest(index.rows)


def test_missing_embedding_is_error(tmp_path):
    index = make_index(tmp_path, _specs(6, 6))
    e = _emb(index)
    with pytest.raises(ValueError, match="2 target rows"):
        _run(index, Embeddings(e.paths[:-2], e.emb[:-2]))


def test_unknown_path_is_error(tmp_path):
    index = make_index(tmp_path, _specs(6, 6))
    e = _emb(index)
    with pytest.raises(ManifestError):
        _run(index, Embeddings(e.paths + ["images/nope.png"], np.vstack([e.emb, e.emb[:1]])))


def test_single_category_is_error(tmp_path):
    index = make_index(tmp_path, _specs(6, 6, queries=(A, A)))
    with pytest.raises(ValueError, match="2 categories"):
        _run(index, _emb(index))


def test_duplicate_path_and_zero_vector_are_errors(tmp_path):
    index = make_index(tmp_path, _specs(6, 6))
    e = _emb(index)
    with pytest.raises(ValueError, match="duplicate"):
        _run(index, Embeddings(e.paths + e.paths[:1], np.vstack([e.emb, e.emb[:1]])))
    zero = e.emb.copy()
    zero[0] = 0
    with pytest.raises(ValueError, match="zero vector"):
        _run(index, Embeddings(e.paths, zero))


def test_digest_and_ids_are_recorded(tmp_path):
    index = make_index(tmp_path, _specs(6, 6))
    run = _run(index, _emb(index))
    assert run.subset_digest == subset_digest(index.select(source="uspto", labeled=True))
    assert run.ids == sorted(run.ids) and len(run.ids) == 2
    assert run.config["n_index"] == 12


def test_embeddings_roundtrip(tmp_path):
    e = Embeddings(["images/a b/한글.png", "images/c.png"], np.array([[1, 2], [3, 4]], dtype=np.float32))
    f = tmp_path / "한글 폴더" / "e x.npz"
    save_embeddings(e, f)
    got = load_embeddings(f)
    assert got.paths == e.paths and got.emb.dtype == np.float32
    assert np.array_equal(got.emb, e.emb)


def test_main_writes_run(tmp_path, monkeypatch, capsys):
    root = tmp_path / "data"
    index = make_index(root, _specs(6, 6))
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    save_embeddings(_emb(index), tmp_path / "e.npz")
    runs = tmp_path / "runs"
    code = main(["--emb", str(tmp_path / "e.npz"), "--source", "uspto", "--name", "x1", "--model", "onehot",
                 "--runs-dir", str(runs)])
    assert code == 0
    out = capsys.readouterr().out
    assert "P@5 1.000" in out and "mAP@10 1.000" in out
    rec = load_run(runs / "x1.json")
    assert rec.config["embeddings"] == "e.npz" and rec.config["dim"] == 3


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_non_finite_embedding_is_error(tmp_path, bad):
    index = make_index(tmp_path, _specs(6, 6))
    e = _emb(index)
    m = e.emb.copy()
    m[[1, 3], 0] = bad
    with pytest.raises(ValueError, match=r"2 rows .*not finite.*" + e.paths[1]):
        _run(index, Embeddings(e.paths, m))
