import json
from dataclasses import asdict

import numpy as np
import pytest
import torch

from evalkit import structure
from evalkit.candidates import gnn_train as gt
from evalkit.retrieval import load_embeddings
from tests.eval_fixtures import make_synth_index

CFG = gt.TrainConfig(epochs=6, batch=8, hidden=16, out_dim=8, num_layers=2, hard_negative_start=2, hard_negative_refresh=2)


@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    specs = [(f, s) for f in ("adapter", "flange", "gear", "shaft") for s in ("train",) * 5 + ("val", "test")]
    index = make_synth_index(tmp_path_factory.mktemp("gnn"), specs)
    rows = sorted(index.select(source="synth", labeled=True), key=lambda r: r.path)
    return index, rows, structure.load_graphs(index, rows)


def _labels(rows):
    return [r.raw_label for r in rows]


def test_supcon_prefers_clustered_embeddings():
    emb = torch.tensor([[1.0, 0.0], [0.9, 0.1], [0.0, 1.0], [0.1, 0.9]])
    loss = gt.SupConLoss()
    assert loss(emb, torch.tensor([0, 0, 1, 1])) < loss(emb, torch.tensor([0, 1, 0, 1]))


def test_supcon_zero_without_positives():
    assert gt.SupConLoss()(torch.eye(3), torch.tensor([0, 1, 2])).item() == 0.0


def test_train_is_deterministic_per_seed(tiny):
    _, rows, graphs = tiny
    a, _ = gt.train_encoder(graphs, _labels(rows), "gin", 0, CFG)
    b, _ = gt.train_encoder(graphs, _labels(rows), "gin", 0, CFG)
    c, _ = gt.train_encoder(graphs, _labels(rows), "gin", 1, CFG)
    assert all(torch.equal(v, b.state_dict()[k]) for k, v in a.state_dict().items())
    assert any(not torch.equal(v, c.state_dict()[k]) for k, v in a.state_dict().items())


def test_train_log_and_mode(tiny):
    _, rows, graphs = tiny
    model, log = gt.train_encoder(graphs, _labels(rows), "gin", 0, CFG)
    assert [e["epoch"] for e in log] == list(range(6)) and not model.training
    assert all(np.isfinite(e["loss"]) and e["loss"] > 0 for e in log)
    # 옵티마이저가 한 번도 움직이지 않으면 1에폭 모델과 6에폭 모델이 둘 다 초기값이라 같아진다
    one, _ = gt.train_encoder(graphs, _labels(rows), "gin", 0, gt.TrainConfig(**{**asdict(CFG), "epochs": 1}))
    assert any(not torch.equal(v, one.state_dict()[k]) for k, v in model.state_dict().items() if k.endswith("weight"))


def test_train_leaves_graphs_untouched(tiny):
    _, rows, graphs = tiny
    gt.train_encoder(graphs[:14], _labels(rows)[:14], "gin", 0, CFG)  # 절반만 학습에 쓴다
    assert all("y" not in g for g in graphs)
    model = structure.make_encoder("gin", hidden=16, out_dim=8, num_layers=2)
    assert structure.embed_graphs(model, "gin", graphs).shape == (28, 8)  # 학습에 쓴 것과 안 쓴 것이 한 배치에 든다


def test_train_handles_dataset_smaller_than_two_batches(tiny):
    _, rows, graphs = tiny
    model, log = gt.train_encoder(graphs[:10], _labels(rows)[:10], "gin", 0, CFG)
    assert len(log) == 6


def test_train_gine_returns_gine(tiny):
    _, rows, graphs = tiny
    model, _ = gt.train_encoder(graphs, _labels(rows), "gine", 0, CFG)
    assert isinstance(model, structure.GINEEncoder)


def test_run_dir_names(tmp_path):
    assert gt.run_dir(tmp_path, "gin", "none", 0) == tmp_path / "gin" / "std-s0"
    assert gt.run_dir(tmp_path, "gine", "a", 2) == tmp_path / "gine" / "hoa-s2"


def test_run_one_holdout_excludes_families(tiny, tmp_path):
    index, rows, graphs = tiny
    out = gt.run_one(index, rows, graphs, "gin", "a", 0, tmp_path / "o", CFG)
    log = json.loads((out / "train_log.json").read_text(encoding="utf-8"))
    assert log["families_trained"] == ["flange", "gear", "shaft"] and log["n_train"] == 15
    assert log["config"] == asdict(CFG) and log["checkpoint_config"]["exclude_layers"] == ["SHEET"]
    assert log["checkpoint_config"]["layer_hash"] == "crc32" and log["checkpoint_config"]["holdout"] == "a"
    emb = load_embeddings(out / "emb.npz")
    assert emb.paths == [r.path for r in rows] and emb.emb.shape == (28, 8) and np.isfinite(emb.emb).all()
    assert (out / "gnn_encoder.pt").is_file() and len(log["checkpoint_sha256"]) == 64


def test_run_one_trains_on_train_split_only(tiny, tmp_path):
    index, rows, graphs = tiny
    out = gt.run_one(index, rows, graphs, "gin", "none", 0, tmp_path / "o", CFG)
    assert json.loads((out / "train_log.json").read_text(encoding="utf-8"))["n_train"] == 20


def test_run_one_untrained(tiny, tmp_path):
    index, rows, graphs = tiny
    e0 = load_embeddings(gt.run_one(index, rows, graphs, "gin", "none", 0, tmp_path / "s0", CFG, untrained=True) / "emb.npz")
    e1 = load_embeddings(gt.run_one(index, rows, graphs, "gin", "none", 1, tmp_path / "s1", CFG, untrained=True) / "emb.npz")
    assert json.loads((tmp_path / "s0" / "train_log.json").read_text(encoding="utf-8"))["epochs"] == []
    assert not np.allclose(e0.emb, e1.emb)


CKPT_KEYS = {"arch", "in_channels", "hidden_channels", "out_channels", "num_layers", "k_neighbors",
             "exclude_layers", "layer_hash", "seed", "holdout", "epochs"}


def test_run_one_category_label(tiny, tmp_path):
    index, rows, graphs = tiny
    out = gt.run_one(index, rows, graphs, "gin", "none", 0, tmp_path / "o", CFG, label="category")
    log = json.loads((out / "train_log.json").read_text(encoding="utf-8"))
    cats = sorted({r.category for r in rows if r.split == "train"})
    assert cats == ["flanges", "gears", "shafts"]
    assert log["checkpoint_config"]["label"] == "category" and log["label"] == "category"
    assert log["families_trained"] == cats and log["n_train"] == 20
    assert load_embeddings(out / "emb.npz").meta["label"] == "category"


def test_run_one_family_checkpoint_keys_unchanged(tiny, tmp_path):
    index, rows, graphs = tiny
    out = gt.run_one(index, rows, graphs, "gin", "none", 0, tmp_path / "o", CFG)
    log = json.loads((out / "train_log.json").read_text(encoding="utf-8"))
    assert set(log["checkpoint_config"]) == CKPT_KEYS and "label" not in log
    assert "label" not in load_embeddings(out / "emb.npz").meta


def test_main_category_label_writes_cat_dir(tiny, tmp_path, monkeypatch):
    index, _, _ = tiny
    monkeypatch.setenv("CAD_DATA_ROOT", str(index.root))
    assert gt.main(["--arch", "gin", "--label", "category", "--out", str(tmp_path), "--seeds", "0", "--epochs", "2"]) == 0
    assert (tmp_path / "gin-cat" / "std-s0" / "gnn_encoder.pt").is_file()
    assert not (tmp_path / "gin").exists()


def test_main_category_label_rejects_holdouts_and_untrained(tiny, tmp_path, monkeypatch):
    index, _, _ = tiny
    monkeypatch.setenv("CAD_DATA_ROOT", str(index.root))
    base = ["--arch", "gin", "--label", "category", "--out", str(tmp_path), "--seeds", "0", "--epochs", "1"]
    with pytest.raises(SystemExit):
        gt.main(base + ["--holdouts", "a"])
    with pytest.raises(SystemExit):
        gt.main(base + ["--untrained"])


def test_checkpoint_loads_in_app_embedder(tiny, tmp_path):
    # 앱은 기본 크기(hidden 128, 4층, 256차원)로만 읽는다. 읽기에 실패하면 무작위 초기값이 되어 임베딩이 달라진다.
    index, rows, graphs = tiny
    out = gt.run_one(index, rows, graphs, "gin", "none", 0, tmp_path / "o", gt.TrainConfig(epochs=1, batch=8))
    embedder = structure.load_app_gnn().GNNEmbedder(model_path=str(out / "gnn_encoder.pt"), device="cpu")
    embedder._init_model()
    got = structure.embed_graphs(embedder._model, "gin", graphs)
    assert np.allclose(got, load_embeddings(out / "emb.npz").emb, atol=1e-6)


def test_cli_refuses_existing_output(tiny, tmp_path, monkeypatch):
    index, _, _ = tiny
    monkeypatch.setenv("CAD_DATA_ROOT", str(index.root))
    args = ["--arch", "gin", "--out", str(tmp_path), "--seeds", "0", "--holdouts", "none", "--epochs", "1"]
    assert gt.main(args) == 0 and (tmp_path / "gin" / "std-s0" / "emb.npz").is_file()
    assert gt.main(args) == 1
    assert gt.main(args + ["--overwrite"]) == 0


def test_cli_untrained_rules(tiny, tmp_path, monkeypatch):
    index, _, _ = tiny
    monkeypatch.setenv("CAD_DATA_ROOT", str(index.root))
    assert gt.main(["--arch", "gin", "--untrained", "--out", str(tmp_path), "--seeds", "0"]) == 0
    assert (tmp_path / "gin-untrained" / "std-s0" / "emb.npz").is_file()
    with pytest.raises(SystemExit):
        gt.main(["--arch", "gine", "--untrained", "--out", str(tmp_path)])
