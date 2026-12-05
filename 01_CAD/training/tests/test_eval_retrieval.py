import dataclasses

import numpy as np
import pytest

from cadset.manifest import ManifestError, ManifestIndex
from evalkit.metrics import cluster_bootstrap_ci
from evalkit.retrieval import (
    Embeddings,
    evaluate_retrieval,
    labeled_units,
    load_embeddings,
    main,
    save_embeddings,
)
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


BR, BM, VA, VB, GE = "bracket", "bracket_mount", "valve", "valve_body", "gear"  # brackets 둘, valves 둘, gears 하나


def _synth_specs(counts, queries=(BR, VA)):
    return ([("synth", f, "train") for f, n in counts.items() for _ in range(n)]
            + [("synth", q, "test") for q in queries])


_FIVE = {BR: 5, BM: 5, VA: 5, VB: 5, GE: 5}


def _vec(**near):
    """유형마다 단위 축 하나. near={"gear": "bracket"}면 gear 벡터를 bracket 쪽으로 살짝 기운 위치에 둔다."""
    axis = {f: i for i, f in enumerate([BR, BM, VA, VB, GE])}

    def vec(r):
        v = np.zeros(5)
        v[axis[r.raw_label]] = 1.0
        if r.raw_label in near:
            v[axis[near[r.raw_label]]] = 3.0
        return v
    return vec


def _lfo(index, emb, **kw):
    return evaluate_retrieval(index, "synth", emb, name="t", model="m", config={}, notes="", date="2026-12-05",
                              leave_family_out=True, **kw)


def test_save_embeddings_keeps_extensionless_path(tmp_path):
    e = Embeddings(["a.png"], np.ones((1, 2), dtype=np.float32), {"encoder": "e"})
    save_embeddings(e, tmp_path / "foo")
    assert (tmp_path / "foo").exists() and not (tmp_path / "foo.npz").exists()
    got = load_embeddings(tmp_path / "foo")
    assert got.paths == e.paths and np.array_equal(got.emb, e.emb) and got.meta == e.meta


def test_embeddings_meta_roundtrip(tmp_path):
    meta = {"encoder": "dinov3", "resolution": "448", "revision": "abc"}
    save_embeddings(Embeddings(["a.png"], np.ones((1, 2), dtype=np.float32), meta), tmp_path / "m.npz")
    assert load_embeddings(tmp_path / "m.npz").meta == meta
    np.savez(tmp_path / "old.npz", paths=np.array(["a.png"]), emb=np.ones((1, 2), dtype=np.float32))
    assert load_embeddings(tmp_path / "old.npz").meta == {}


def test_labeled_units_sorted_and_normalized(tmp_path):
    index = make_index(tmp_path, _specs(3, 3))
    order = list(reversed(index.rows))
    e = Embeddings([r.path for r in order], np.array([[3, 4, 0]] * len(order), dtype=np.float32) * np.arange(1, 9)[:, None])
    rows, m = labeled_units(index, "uspto", e)
    assert [r.path for r in rows] == sorted(r.path for r in rows) and len(rows) == 8
    assert m.shape == (8, 3) and np.allclose(np.linalg.norm(m, axis=1), 1.0)
    assert np.allclose(m, [0.6, 0.8, 0.0])


def test_lfo_removes_own_family(tmp_path):
    index = make_index(tmp_path, _synth_specs(_FIVE))
    emb = _emb(index, _vec(gear=BR))  # gear가 bracket에 붙어 있고 bracket_mount는 멀다
    assert _item(_run(index, emb, "synth"), index, BR, "p_at_5") == 1.0
    assert _item(_lfo(index, emb), index, BR, "p_at_5") == 0.0


def test_lfo_finds_sibling(tmp_path):
    index = make_index(tmp_path, _synth_specs(_FIVE))
    run = _lfo(index, _emb(index, _vec(bracket_mount=BR)))
    assert _item(run, index, BR, "p_at_5") == 1.0


def test_lfo_relevant_count_is_sibling_rows(tmp_path):
    index = make_index(tmp_path, _synth_specs({**_FIVE, BM: 3}))
    run = _lfo(index, _emb(index, _vec(bracket_mount=BR)))
    assert _item(run, index, BR, "p_at_5") == pytest.approx(0.6)
    assert _item(run, index, BR, "ap_at_10") == pytest.approx(1.0)


def test_lfo_skips_categories_with_one_family(tmp_path):
    index = make_index(tmp_path, _synth_specs(_FIVE, queries=(BR, VA, GE, GE)))
    run = _lfo(index, _emb(index, _vec()))
    assert run.config["skipped_queries"] == 2 and run.config["n_queries"] == 4
    assert not any("gear" in i for i in run.ids)


def test_lfo_record_fields(tmp_path):
    counts = {BR: 5, BM: 3, VA: 4, VB: 5, GE: 5}
    index = make_index(tmp_path, _synth_specs(counts))
    emb = _emb(index, _vec())
    run, std = _lfo(index, emb), _run(index, emb, "synth")
    paths = {r.path: r for r in index.rows}
    assert run.task == "retrieval" and run.config["protocol"] == "leave_family_out"
    assert run.config["clusters"] == [paths[i].category for i in run.ids]
    assert run.config["families"] == [paths[i].raw_label for i in run.ids]
    assert sorted(set(run.config["families"])) == [BR, VA]
    n = sum(counts.values())
    assert run.config["chance_p_at_5"] == pytest.approx((counts[BM] / (n - counts[BR]) + counts[VB] / (n - counts[VA])) / 2)
    assert run.subset_digest == std.subset_digest


def test_lfo_summary_uses_category_clusters(tmp_path):
    index = make_index(tmp_path, _synth_specs(_FIVE, queries=(BR, BR, BM, BM, VA, VA, VB, VB)))
    run = _lfo(index, _emb(index, _vec(bracket_mount=GE)))  # bracket_mount 질의만 실패해 카테고리 안에서 값이 갈린다
    assert len(set(run.config["clusters"])) == 2 and len(set(run.config["families"])) == 4
    for m in ("p_at_5", "ap_at_10"):
        assert run.summary[m] == list(cluster_bootstrap_ci(run.per_item[m], run.config["clusters"]))
        assert run.summary[m] != list(cluster_bootstrap_ci(run.per_item[m], run.config["families"]))


def test_lfo_source_without_sibling_families_is_error(tmp_path):
    index = make_index(tmp_path, _specs(6, 6))
    with pytest.raises(ValueError, match="sibling"):
        evaluate_retrieval(index, "uspto", _emb(index), name="t", model="m", config={}, notes="", date="d",
                           leave_family_out=True)


def test_lfo_one_scored_category_is_error(tmp_path):
    index = make_index(tmp_path, _synth_specs({BR: 5, BM: 5, VA: 5, GE: 5}))  # valves는 유형이 하나뿐
    with pytest.raises(ValueError, match="clusters"):
        _lfo(index, _emb(index, _vec()))


def test_standard_record_has_no_protocol_key(tmp_path):
    index = make_index(tmp_path, _specs(6, 6))
    run = _run(index, _emb(index))
    assert set(run.config) == {"n_queries", "n_index", "skipped_queries", "n_categories"}


def test_main_puts_embedding_meta_in_config(tmp_path, monkeypatch):
    root = tmp_path / "data"
    index = make_index(root, _specs(6, 6))
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    e = _emb(index)
    meta = {"encoder": "dinov3", "resolution": "448", "revision": "abc"}
    save_embeddings(Embeddings(e.paths, e.emb, meta), tmp_path / "with.npz")
    np.savez(tmp_path / "without.npz", paths=np.array(e.paths), emb=e.emb)
    for stem in ("with", "without"):
        assert main(["--emb", str(tmp_path / f"{stem}.npz"), "--source", "uspto", "--name", stem, "--model", "m",
                     "--runs-dir", str(tmp_path / "runs")]) == 0
    cfg = load_run(tmp_path / "runs" / "with.json").config
    assert {k: cfg[k] for k in meta} == meta
    assert not set(meta) & set(load_run(tmp_path / "runs" / "without.json").config)


def test_main_config_takes_only_known_meta_keys(tmp_path, monkeypatch):
    root = tmp_path / "data"
    index = make_index(root, _specs(6, 6))
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    e = _emb(index)
    save_embeddings(Embeddings(e.paths, e.emb, {"encoder": "e", "protocol": "leave_family_out", "dim": "1"}),
                    tmp_path / "e.npz")
    assert main(["--emb", str(tmp_path / "e.npz"), "--source", "uspto", "--name", "x", "--model", "m",
                 "--runs-dir", str(tmp_path / "runs")]) == 0
    cfg = load_run(tmp_path / "runs" / "x.json").config
    assert cfg["dim"] == 3 and "protocol" not in cfg and cfg["encoder"] == "e"


def test_main_leave_family_out(tmp_path, monkeypatch, capsys):
    root = tmp_path / "data"
    index = make_index(root, _synth_specs(_FIVE))
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    save_embeddings(_emb(index, _vec(bracket_mount=BR)), tmp_path / "e.npz")
    assert main(["--emb", str(tmp_path / "e.npz"), "--source", "synth", "--name", "lfo", "--model", "m",
                 "--leave-family-out", "--runs-dir", str(tmp_path / "runs")]) == 0
    out = capsys.readouterr().out.splitlines()
    assert load_run(tmp_path / "runs" / "lfo.json").config["protocol"] == "leave_family_out"
    assert out == ["lfo: synth [유형 제외] P@5 0.500 mAP@10 0.500 (n=2, 건너뜀 0, 우연 0.250)",
                   "유형별 P@5: bracket 1.00 · valve 0.00"]
