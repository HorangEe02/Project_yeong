import json

import numpy as np
import pytest
import torch
from PIL import Image

from cadset.synth.generate import REGION_CLASSES
from evalkit.candidates import detr_finetune as dt
from evalkit.candidates.detr_finetune import MODEL_IDS, RegionDataset, collate, decode, evaluate_map, load_model, main, train
from evalkit.onnx_detect import preprocess_image
from evalkit.regions import RegionIndex
from evalkit.runs import subset_digest
from tests.eval_fixtures import make_layout_index, tiny_dfine

SRC = "synth_layout"
TRAIN_PRESETS = ("br_grid", "bl_grid", "tr_grid", "bottom_strip")
VAL_PRESETS = ("br_compact", "a2_br_grid")
FAST = {"batch_size": 2, "workers": 0, "device": "cpu", "warmup_steps": 2}


@pytest.fixture(scope="module")
def layout(tmp_path_factory):
    specs = [(SRC, p, "train") for p in TRAIN_PRESETS] + [(SRC, p, "val") for p in VAL_PRESETS]
    index = make_layout_index(tmp_path_factory.mktemp("layout"), specs)
    return index, RegionIndex.load(index.root)


def rows(index, split):
    return [r for r in index.rows if r.split == split]


def dataset(layout, split="train", train_mode=False):
    index, regions = layout
    return RegionDataset(index, rows(index, split), regions, train=train_mode)


def expected_cxcywh(regions, path):
    w, h = regions.size(path)
    return [[(x + bw / 2) / w, (y + bh / 2) / h, bw / w, bh / h] for _, (x, y, bw, bh) in regions.boxes(path)]


def scripted_map(monkeypatch, values):
    it = iter(values)
    monkeypatch.setattr(dt, "evaluate_map", lambda *a, **k: {"map": (v := next(it)), "map50": v})


def test_dataset_item_shapes_and_range(layout):
    for train_mode in (False, True):
        item = dataset(layout, train_mode=train_mode)[0]
        px, lab = item["pixel_values"], item["labels"]
        assert px.shape == (3, 640, 640) and px.dtype == torch.float32 and 0 <= px.min() and px.max() <= 1
        k = len(lab["class_labels"])
        assert k >= 1 and lab["boxes"].shape == (k, 4) and lab["boxes"].dtype == torch.float32
        assert lab["class_labels"].dtype == torch.int64
        assert item["size"] == layout[1].size(item["path"])


def test_dataset_boxes_are_normalized_cxcywh(layout):
    ds = dataset(layout)
    for i in range(len(ds)):
        item = ds[i]
        assert np.allclose(item["labels"]["boxes"].numpy(), expected_cxcywh(layout[1], item["path"]), atol=1e-6)


def test_dataset_class_order_is_region_classes(layout):
    ds = dataset(layout)
    for i in range(len(ds)):
        item = ds[i]
        names = [n for n, _ in layout[1].boxes(item["path"])]
        assert item["labels"]["class_labels"].tolist() == [REGION_CLASSES.index(n) for n in names]


def test_dataset_uses_shared_preprocess(layout):
    ds = dataset(layout)
    for i in range(len(ds)):
        item = ds[i]
        with Image.open(layout[0].root / item["path"]) as im:
            assert np.array_equal(item["pixel_values"].numpy(), preprocess_image(im))


def test_dataset_eval_is_deterministic_and_train_augments(layout):
    ev = dataset(layout)
    assert torch.equal(ev[0]["pixel_values"], ev[0]["pixel_values"])
    tr = dataset(layout, train_mode=True)

    def at(epoch):
        tr.epoch = epoch
        return [(tr[i]["pixel_values"], tr[i]["labels"]["boxes"]) for i in range(len(tr))]

    def same(a, b):
        return all(torch.equal(p, q) and torch.equal(x, y) for (p, x), (q, y) in zip(a, b))

    e0 = at(0)
    assert same(e0, at(0))
    assert not same(e0, at(1))


def test_dataset_train_boxes_stay_valid(layout):
    tr = dataset(layout, train_mode=True)
    for e in range(50):
        tr.epoch = e
        b = tr[e % len(tr)]["labels"]["boxes"]
        cx, cy, w, h = b.unbind(-1)
        assert len(b) >= 1 and bool((w > 0).all() and (h > 0).all())
        eps = 1e-6
        assert bool(((cx - w / 2) >= -eps).all() and ((cx + w / 2) <= 1 + eps).all())
        assert bool(((cy - h / 2) >= -eps).all() and ((cy + h / 2) <= 1 + eps).all())


def test_dataset_falls_back_when_augmentation_drops_all_boxes(layout):
    tr = dataset(layout, train_mode=True)
    tr.augment = lambda s: {**s, "boxes": s["boxes"][:0], "labels": s["labels"][:0]}
    got, ref = tr[0], dataset(layout)[0]
    assert len(got["labels"]["boxes"]) >= 1
    assert torch.equal(got["pixel_values"], ref["pixel_values"])
    assert torch.equal(got["labels"]["boxes"], ref["labels"]["boxes"])
    assert torch.equal(got["labels"]["class_labels"], ref["labels"]["class_labels"])


def test_decode_matches_manual():
    logits = torch.tensor([[[2.0, -1.0, 0.0], [-3.0, 1.0, -2.0]]])
    boxes = torch.tensor([[[0.5, 0.5, 0.2, 0.4], [0.25, 0.75, 0.1, 0.1]]])
    labels, xyxy, scores = decode(logits, boxes, torch.tensor([[100, 50]]))
    assert labels.tolist() == [[0, 1]] and labels.dtype == torch.int64
    assert np.allclose(xyxy.numpy(), [[[40, 15, 60, 35], [20, 35, 30, 40]]])
    assert np.allclose(scores.numpy(), torch.sigmoid(torch.tensor([[2.0, 1.0]])).numpy())


def test_decode_same_query_can_appear_twice():
    logits = torch.tensor([[[3.0, 2.0, -5.0], [-5.0, -5.0, -5.0]]])
    boxes = torch.tensor([[[0.5, 0.5, 0.2, 0.2], [0.1, 0.1, 0.1, 0.1]]])
    labels, xyxy, _ = decode(logits, boxes, torch.tensor([[10, 10]]))
    assert labels.tolist() == [[0, 1]]
    assert np.allclose(xyxy.numpy(), [[[4, 4, 6, 6], [4, 4, 6, 6]]])


def test_decode_uses_width_height_order():
    _, xyxy, _ = decode(torch.zeros(1, 1, 1), torch.tensor([[[0.5, 0.5, 0.5, 0.5]]]), torch.tensor([[200, 100]]))
    assert np.allclose(xyxy.numpy(), [[[50, 25, 150, 75]]])


def test_tiny_dfine_output_depends_on_input():
    model = tiny_dfine().eval()
    x = torch.rand(2, 3, 640, 640, generator=torch.Generator().manual_seed(0))
    with torch.inference_mode():
        logits = model(pixel_values=x).logits
    assert logits.shape == (2, 20, 3) and bool(torch.isfinite(logits).all())
    assert float(logits.std(dim=1).min()) > 1e-3
    assert float((logits[0] - logits[1]).abs().max()) > 1e-3


def test_evaluate_map_runs_in_eval_mode(layout, monkeypatch):
    index, regions = layout
    seen = []
    real = dt.detection_map

    def spy(*a, **k):
        seen.append((a[3], k))
        return real(*a, **k)

    monkeypatch.setattr(dt, "detection_map", spy)
    model = tiny_dfine().train()
    loader = torch.utils.data.DataLoader(dataset(layout, "val"), batch_size=2, collate_fn=collate)
    out = evaluate_map(model, loader, index, SRC, regions, "val", "cpu")
    assert "map" in out and not model.training
    preds, kwargs = seen[0]
    assert kwargs == {"split": "val"}
    per_image = {}
    for p in preds:
        per_image[p.file_name] = per_image.get(p.file_name, 0) + 1
    assert per_image and max(per_image.values()) <= 20


def test_train_two_epochs_writes_best_and_log(layout, tmp_path):
    index, regions = layout
    out = tmp_path / "out"
    res = train(index, SRC, regions, model=tiny_dfine(), out_dir=out, meta={"model_id": "m", "revision": "r"},
                epochs=2, limit=4, **FAST)
    assert (out / "best" / "config.json").is_file()
    log = [json.loads(line) for line in (out / "log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["epoch"] for r in log] == [0, 1]
    assert all(set(r) == {"epoch", "train_loss", "val_map", "val_map50", "seconds"} for r in log)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    used = sorted(rows(index, "train"), key=lambda r: r.path)[:4]
    assert run["subset_digest"] == subset_digest(used)
    assert (run["model_id"], run["revision"], run["source"]) == ("m", "r", SRC)
    assert run["best_epoch"] == res["best_epoch"] and run["best_map"] == res["best_map"]
    assert res["epochs_run"] == 2 and res["out_dir"] == str(out)


def test_train_keeps_best_epoch(layout, tmp_path, monkeypatch):
    scripted_map(monkeypatch, [0.3, 0.5, 0.4])
    res = train(*layout[:1], SRC, layout[1], model=tiny_dfine(), out_dir=tmp_path, epochs=3, limit=2, **FAST)
    assert res["best_epoch"] == 1 and res["best_map"] == 0.5


def test_train_patience_stops_early(layout, tmp_path, monkeypatch):
    scripted_map(monkeypatch, [0.5, 0.4, 0.4, 0.4])
    res = train(*layout[:1], SRC, layout[1], model=tiny_dfine(), out_dir=tmp_path, epochs=4, patience=2, limit=2,
                **FAST)
    assert res["epochs_run"] == 3


def test_train_non_finite_loss_is_error(layout, tmp_path):
    model = tiny_dfine()
    forward = model.forward

    def nan_forward(*a, **k):
        out = forward(*a, **k)
        out.loss = out.loss * float("nan")
        return out

    model.forward = nan_forward
    with pytest.raises(RuntimeError):
        train(*layout[:1], SRC, layout[1], model=model, out_dir=tmp_path, epochs=1, limit=2, **FAST)


def test_backbone_gets_lower_lr(layout, tmp_path, monkeypatch):
    seen = []

    class Stop(Exception):
        pass

    class Spy(torch.optim.AdamW):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            seen.append(self)
            raise Stop

    monkeypatch.setattr(torch.optim, "AdamW", Spy)
    model = tiny_dfine()
    with pytest.raises(Stop):
        train(*layout[:1], SRC, layout[1], model=model, out_dir=tmp_path, lr=1e-3, backbone_lr=1e-6, **FAST)
    groups = seen[0].param_groups
    assert len(groups) == 2
    named = [(n, p) for n, p in model.named_parameters() if p.requires_grad]
    backbone = {id(p) for n, p in named if "backbone" in n}
    by_lr = {g["lr"]: [id(p) for p in g["params"]] for g in groups}
    assert set(by_lr) == {1e-3, 1e-6}
    assert backbone and set(by_lr[1e-6]) == backbone
    ids = by_lr[1e-3] + by_lr[1e-6]
    assert len(ids) == len(set(ids)) and set(ids) == {id(p) for _, p in named}


def test_load_model_sets_labels(monkeypatch):
    import transformers

    calls = []

    class Fake:
        @staticmethod
        def from_pretrained(model_id, **kw):
            calls.append((model_id, kw))
            return "model"

    monkeypatch.setattr(transformers, "AutoModelForObjectDetection", Fake)
    assert load_model("org/m", REGION_CLASSES, revision="abc") == "model"
    model_id, kw = calls[0]
    assert model_id == "org/m" and kw["revision"] == "abc" and kw["num_labels"] == 3
    assert kw["id2label"] == {0: "title_block", 1: "dimension_area", 2: "parts_table"}
    assert kw["label2id"] == {"title_block": 0, "dimension_area": 1, "parts_table": 2}
    assert kw["ignore_mismatched_sizes"] is True


def test_main_refuses_existing_out(tmp_path, monkeypatch, capsys):
    out = tmp_path / "out"
    out.mkdir()
    (out / "x").write_text("x")
    monkeypatch.setattr(dt, "load_model", lambda *a, **k: pytest.fail("모델을 읽으면 안 됨"))
    assert main(["--source", SRC, "--model", "dfine-s", "--out", str(out)]) == 1
    assert "--overwrite" in capsys.readouterr().err


def test_main_unknown_model_is_usage_error(tmp_path):
    with pytest.raises(SystemExit) as e:
        main(["--source", SRC, "--model", "nope", "--out", str(tmp_path / "out")])
    assert e.value.code == 2


def test_main_access_error_says_what_to_do(layout, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAD_DATA_ROOT", str(layout[0].root))

    def fail(*a, **k):
        raise OSError("401 Client Error")

    monkeypatch.setattr(dt, "load_model", fail)
    assert main(["--source", SRC, "--model", "dfine-s", "--out", str(tmp_path / "out")]) == 1
    err = capsys.readouterr().err
    assert MODEL_IDS["dfine-s"] in err and "승인" in err


def test_main_seeds_model_init(layout, tmp_path, monkeypatch):
    monkeypatch.setenv("CAD_DATA_ROOT", str(layout[0].root))
    seen = []

    def fake_load(model_id, classes, revision=None):
        seen.append(torch.rand(1).item())
        raise OSError("stop")  # 학습까지 가지 않는다

    monkeypatch.setattr(dt, "load_model", fake_load)
    for seed in ("3", "3", "4"):
        dt.main(["--source", "synth_layout", "--model", "dfine-s", "--out", str(tmp_path / "o"), "--seed", seed])
    assert seen[0] == seen[1]
    assert seen[0] != seen[2]
