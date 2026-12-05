import hashlib
import json
import re
import warnings

import numpy as np
import pytest

from evalkit.classification import evaluate_classification, load_cls_predictions
from evalkit.heads import (
    LinearHead,
    fit_linear_head,
    head_predict,
    knn_predict,
    load_head,
    main,
    save_head,
    write_predictions,
)
from evalkit.retrieval import Embeddings, save_embeddings
from evalkit.runs import subset_digest
from tests.eval_fixtures import make_index

RAW = {"bearings": "F16C", "gears": "F16H", "valves": "F16K"}
AXIS = {"bearings": 0, "gears": 1, "valves": 2}
META = {"encoder": "enc-a", "resolution": "224", "revision": "r1"}


def _make(tmp_path, items, meta=None):
    """items: (카테고리, split, 벡터). uspto 행과 같은 순서의 임베딩을 만든다."""
    index = make_index(tmp_path, [("uspto", RAW[c], s) for c, s, _ in items])
    emb = np.array([v for _, _, v in items], dtype=np.float32)
    return index, Embeddings([r.path for r in index.rows], emb, meta or {})


def _blobs(counts, seed=0):
    """counts: {(카테고리, split): 행 수}. 카테고리마다 한 축 위의 점들."""
    rng = np.random.default_rng(seed)
    return [(c, s, np.eye(3)[AXIS[c]] + 0.05 * rng.normal(size=3))
            for (c, s), n in counts.items() for _ in range(n)]


def _separable(tmp_path, meta=META):
    counts = {(c, s): n for c in RAW for s, n in (("train", 4), ("val", 2), ("test", 2))}
    return _make(tmp_path, _blobs(counts), meta)


def _test_cats(index):
    return {r.path: r.category for r in index.rows if r.split == "test"}


def test_knn_votes_and_order(tmp_path):
    items = [("bearings", "train", [1, 0.01 * j, 0]) for j in range(1, 7)]
    items += [("gears", "val", [1, 0.3 + 0.01 * j, 0]) for j in range(3)]
    items += [("valves", "train", [1, 0, 0.5])]
    items += [("valves", "train", [0, 0, 1])] * 2  # 가까운 10개 밖
    items += [("bearings", "test", [1, 0, 0])]
    index, emb = _make(tmp_path, items)
    preds = knn_predict(index, "uspto", emb, k=10)
    assert list(preds.values()) == [[("bearings", 0.6), ("gears", 0.3), ("valves", 0.1)]]
    assert list(preds) == [r.path for r in index.rows if r.split == "test"]


def test_knn_tie_goes_to_nearer_neighbour(tmp_path):
    items = [("bearings", "train", [1, 0.5, 0]), ("gears", "val", [1, 0.1, 0]),
             ("valves", "train", [0, 0, 1]), ("bearings", "test", [1, 0, 0])]
    index, emb = _make(tmp_path, items)
    (top,) = knn_predict(index, "uspto", emb, k=2).values()
    assert top == [("gears", 0.5), ("bearings", 0.5)]


def test_knn_index_smaller_than_k(tmp_path):
    items = [("bearings", "train", [1, 0, 0]), ("gears", "val", [0, 1, 0]), ("valves", "train", [0, 0, 1]),
             ("bearings", "test", [1, 0, 0])]
    index, emb = _make(tmp_path, items)
    (top,) = knn_predict(index, "uspto", emb, k=10).values()
    assert sum(p for _, p in top) == pytest.approx(1.0)
    assert [p for _, p in top] == pytest.approx([1 / 3] * 3)
    assert top[0][0] == "bearings"


def test_knn_output_passes_evaluator(tmp_path):
    counts = {(c, s): 2 for c in RAW for s in ("train", "val", "test")}
    index, emb = _make(tmp_path, _blobs(counts))
    write_predictions(knn_predict(index, "uspto", emb), tmp_path / "p.jsonl")
    run = evaluate_classification(index, "uspto", load_cls_predictions(tmp_path / "p.jsonl"),
                                  name="t", model="m", config={}, notes="", date="2026-12-05")
    assert run.summary["top1"] == [1.0, 1.0, 1.0]


def test_linear_head_separable(tmp_path):
    index, emb = _separable(tmp_path)
    head = fit_linear_head(index, "uspto", emb)
    assert head.classes == ["bearings", "gears", "valves"]
    assert head.weight.shape == (3, 3) and head.weight.dtype == np.float32
    assert head.bias.shape == (3,) and head.bias.dtype == np.float32
    preds = head_predict(head, index, "uspto", emb)
    want = _test_cats(index)
    assert preds.keys() == want.keys()
    for path, top in preds.items():
        assert top[0][0] == want[path]
        assert len(top) == min(5, len(head.classes))
        probs = [p for _, p in top]
        assert probs == sorted(probs, reverse=True) and sum(probs) <= 1 + 1e-9


def test_linear_head_inherits_embedding_meta(tmp_path):
    index, emb = _separable(tmp_path)
    head = fit_linear_head(index, "uspto", emb)
    assert {k: head.meta[k] for k in META} == META
    assert head.meta["dim"] == "3"
    assert head.meta["subset_digest"] == subset_digest(index.select(source="uspto", labeled=True))
    assert {"c", "val_top1"} <= head.meta.keys()
    assert all(isinstance(v, str) for v in head.meta.values())


def test_linear_head_tie_picks_smallest_c(tmp_path):
    index, emb = _separable(tmp_path)
    head = fit_linear_head(index, "uspto", emb)
    assert head.meta["c"] == "0.1" and head.meta["val_top1"] == "1.0"


def test_linear_head_c_chosen_on_val(tmp_path):
    counts = {("bearings", "train"): 20, ("gears", "train"): 2, ("valves", "train"): 2,
              ("bearings", "val"): 2, ("gears", "val"): 2, ("valves", "val"): 2,
              ("bearings", "test"): 1}
    index, emb = _make(tmp_path, _blobs(counts), META)
    head = fit_linear_head(index, "uspto", emb, c_grid=(1e-6, 100.0))
    assert head.meta["c"] == "100.0" and head.meta["val_top1"] == "1.0"


def test_linear_head_needs_val_rows(tmp_path):
    counts = {(c, s): 3 for c in RAW for s in ("train", "test")}
    index, emb = _make(tmp_path, _blobs(counts), META)
    with pytest.raises(ValueError, match="val"):
        fit_linear_head(index, "uspto", emb)


def test_linear_head_needs_encoder_meta(tmp_path):
    index, emb = _separable(tmp_path, meta={})
    with pytest.raises(ValueError, match="encoder"):
        fit_linear_head(index, "uspto", emb)


def test_linear_head_needs_all_meta_keys(tmp_path):
    index, emb = _separable(tmp_path, meta={"encoder": "enc-a"})
    with pytest.raises(ValueError, match="resolution"):
        fit_linear_head(index, "uspto", emb)


def test_linear_head_convergence_failure_is_error(tmp_path, monkeypatch):
    import sklearn.linear_model
    from sklearn.exceptions import ConvergenceWarning

    class NeverConverges:
        def __init__(self, C, max_iter):
            pass

        def fit(self, x, y):
            warnings.warn("lbfgs failed to converge", ConvergenceWarning)

    monkeypatch.setattr(sklearn.linear_model, "LogisticRegression", NeverConverges)
    index, emb = _separable(tmp_path)
    with pytest.raises(ValueError, match=r"converge.*0\.1|0\.1.*converge"):
        fit_linear_head(index, "uspto", emb)


def test_linear_head_one_train_category_is_error(tmp_path):
    counts = {("bearings", "train"): 4, ("gears", "val"): 2, ("bearings", "val"): 2, ("bearings", "test"): 1}
    index, emb = _make(tmp_path, _blobs(counts), META)
    with pytest.raises(ValueError, match="train"):
        fit_linear_head(index, "uspto", emb)


def test_linear_head_two_categories(tmp_path):
    counts = {(c, s): n for c in ("bearings", "gears") for s, n in (("train", 4), ("val", 2), ("test", 2))}
    index, emb = _make(tmp_path, _blobs(counts), META)
    head = fit_linear_head(index, "uspto", emb)
    assert head.classes == ["bearings", "gears"]
    assert head.weight.shape == (2, 3) and head.bias.shape == (2,)
    preds = head_predict(head, index, "uspto", emb)
    want = _test_cats(index)
    assert all(top[0][0] == want[p] and len(top) == 2 for p, top in preds.items())
    assert all(sum(q for _, q in top) == pytest.approx(1.0) for top in preds.values())


def test_head_roundtrip(tmp_path):
    index, emb = _separable(tmp_path)
    head = fit_linear_head(index, "uspto", emb)
    save_head(head, tmp_path / "sub" / "h.npz")
    got = load_head(tmp_path / "sub" / "h.npz")
    assert got.classes == head.classes and got.meta == head.meta
    assert np.array_equal(got.weight, head.weight) and np.array_equal(got.bias, head.bias)
    assert got.weight.dtype == np.float32 and got.bias.dtype == np.float32
    with np.load(tmp_path / "sub" / "h.npz", allow_pickle=False) as z:
        assert sorted(z.files) == ["bias", "classes", "meta", "weight"]


def _head3():
    return LinearHead(["bearings", "gears"], np.eye(2, 3, dtype=np.float32), np.zeros(2, dtype=np.float32),
                      dict(META, dim="3"))


def test_head_dim_mismatch_is_error(tmp_path):
    index, emb = _make(tmp_path, [("bearings", "test", [1, 0, 0, 0])], META)
    with pytest.raises(ValueError, match="3.*4"):
        head_predict(_head3(), index, "uspto", emb)


@pytest.mark.parametrize("key, other", [("encoder", "enc-b"), ("resolution", "448"), ("revision", "r2")])
def test_head_rejects_other_embedding_meta(tmp_path, key, other):
    index, emb = _make(tmp_path, [("bearings", "test", [1, 0, 0])], dict(META, **{key: other}))
    with pytest.raises(ValueError) as e:
        head_predict(_head3(), index, "uspto", emb)
    assert META[key] in str(e.value) and other in str(e.value)


def test_write_predictions_roundtrip(tmp_path):
    preds = {"b/2.png": [("gears", 0.75), ("bearings", 0.25)], "a/1.png": [("valves", 1.0)]}
    write_predictions(preds, tmp_path / "p.jsonl")
    got = load_cls_predictions(tmp_path / "p.jsonl")
    assert got == preds
    lines = (tmp_path / "p.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["path"] for x in lines] == ["a/1.png", "b/2.png"]


def test_bad_embeddings_are_rejected(tmp_path):
    index, emb = _separable(tmp_path)
    emb.emb[0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        knn_predict(index, "uspto", emb)
    with pytest.raises(ValueError, match="finite"):
        fit_linear_head(index, "uspto", emb)


def _main_setup(tmp_path, monkeypatch):
    root = tmp_path / "data"
    counts = {(c, s): n for c in RAW for s, n in (("train", 4), ("val", 2), ("test", 2))}
    index, emb = _make(root, _blobs(counts), META)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    save_embeddings(emb, tmp_path / "e.npz")
    return index


def test_main_knn_then_linear(tmp_path, monkeypatch, capsys):
    index = _main_setup(tmp_path, monkeypatch)
    base = ["--emb", str(tmp_path / "e.npz"), "--source", "uspto"]
    assert main(["--method", "knn", *base, "--pred-out", str(tmp_path / "knn.jsonl")]) == 0
    assert len(load_cls_predictions(tmp_path / "knn.jsonl")) == len(_test_cats(index))
    capsys.readouterr()
    assert main(["--method", "linear", *base, "--pred-out", str(tmp_path / "lin.jsonl"),
                 "--head-out", str(tmp_path / "h.npz")]) == 0
    out = capsys.readouterr().out
    assert "C " in out and "val Top-1" in out
    digest = hashlib.sha256((tmp_path / "h.npz").read_bytes()).hexdigest()
    assert re.search(r"\b[0-9a-f]{64}\b", out).group() == digest
    assert load_head(tmp_path / "h.npz").classes == ["bearings", "gears", "valves"]
    assert len(load_cls_predictions(tmp_path / "lin.jsonl")) == len(_test_cats(index))


def test_main_refuses_existing_outputs(tmp_path, monkeypatch, capsys):
    _main_setup(tmp_path, monkeypatch)
    base = ["--emb", str(tmp_path / "e.npz"), "--source", "uspto"]
    pred, head = tmp_path / "p.jsonl", tmp_path / "h.npz"
    head.write_bytes(b"keep-head")
    assert main(["--method", "linear", *base, "--pred-out", str(pred), "--head-out", str(head)]) == 1
    assert head.read_bytes() == b"keep-head" and not pred.exists()
    pred.write_text("keep-pred", encoding="utf-8")
    assert main(["--method", "knn", *base, "--pred-out", str(pred)]) == 1
    assert pred.read_text(encoding="utf-8") == "keep-pred"
    assert main(["--method", "knn", *base, "--pred-out", str(pred), "--overwrite"]) == 0
    assert pred.read_text(encoding="utf-8") != "keep-pred"


def test_main_knn_writes_sidecar(tmp_path, monkeypatch):
    _main_setup(tmp_path, monkeypatch)
    pred = tmp_path / "knn.jsonl"
    assert main(["--method", "knn", "--emb", str(tmp_path / "e.npz"), "--source", "uspto", "--pred-out", str(pred),
                 "--k", "7"]) == 0
    assert json.loads((tmp_path / "knn.jsonl.meta.json").read_text(encoding="utf-8")) == {
        "embeddings": "e.npz", "method": "knn", "k": "7", **META}


def test_main_linear_writes_sidecar(tmp_path, monkeypatch):
    _main_setup(tmp_path, monkeypatch)
    pred, head = tmp_path / "lin.jsonl", tmp_path / "h.npz"
    assert main(["--method", "linear", "--emb", str(tmp_path / "e.npz"), "--source", "uspto",
                 "--pred-out", str(pred), "--head-out", str(head)]) == 0
    meta = json.loads((tmp_path / "lin.jsonl.meta.json").read_text(encoding="utf-8"))
    assert meta == {"embeddings": "e.npz", "method": "linear", **META, "c": meta["c"], "val_top1": meta["val_top1"],
                    "head_sha256": hashlib.sha256(head.read_bytes()).hexdigest()}
    assert meta["c"] == load_head(head).meta["c"] and meta["val_top1"] == load_head(head).meta["val_top1"]


def test_main_refuses_existing_sidecar(tmp_path, monkeypatch, capsys):
    _main_setup(tmp_path, monkeypatch)
    pred = tmp_path / "p.jsonl"
    side = tmp_path / "p.jsonl.meta.json"
    side.write_text("{}", encoding="utf-8")
    assert main(["--method", "knn", "--emb", str(tmp_path / "e.npz"), "--source", "uspto",
                 "--pred-out", str(pred)]) == 1
    assert not pred.exists() and side.read_text(encoding="utf-8") == "{}"
    assert "--overwrite" in capsys.readouterr().err


def test_main_linear_requires_head_out(tmp_path):
    with pytest.raises(SystemExit) as e:
        main(["--method", "linear", "--emb", str(tmp_path / "e.npz"), "--source", "uspto",
              "--pred-out", str(tmp_path / "p.jsonl")])
    assert e.value.code == 2
