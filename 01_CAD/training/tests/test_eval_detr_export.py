import hashlib
import json

import numpy as np
import onnxruntime
import pytest
import torch

from cadset.synth.generate import REGION_CLASSES
from evalkit.candidates.detr_export import Deploy, export, main
from evalkit.candidates.detr_finetune import decode
from tests.eval_fixtures import tiny_dfine, tiny_dfine_for_export

RUN_KEYS = ("model_id", "revision", "trained_on", "subset_digest")


@pytest.fixture(scope="module")
def exported(tmp_path_factory):
    root = tmp_path_factory.mktemp("export")
    tiny_dfine_for_export().save_pretrained(root / "best")
    return root, export(root / "best", root / "out")


def session(root):
    return onnxruntime.InferenceSession(str(root / "out" / "detector.onnx"), providers=["CPUExecutionProvider"])


def test_deploy_matches_decode():
    model = tiny_dfine().eval()
    x = torch.rand(2, 3, 640, 640, generator=torch.Generator().manual_seed(0))
    sizes = torch.tensor([[2000, 1414], [1414, 2000]])
    with torch.no_grad():
        out = model(pixel_values=x)
        want = decode(out.logits, out.pred_boxes, sizes)
        got = Deploy(model)(x, sizes)
    assert len(got) == 3
    for g, w in zip(got, want):
        assert g.dtype == w.dtype and torch.equal(g, w)


def test_export_writes_onnx_and_sidecar(exported):
    root, res = exported
    onnx_path, sidecar = root / "out" / "detector.onnx", root / "out" / "detector.json"
    assert res["onnx"] == str(onnx_path) and res["sidecar"] == str(sidecar)
    meta = json.loads(sidecar.read_text(encoding="utf-8"))
    digest = hashlib.sha256(onnx_path.read_bytes()).hexdigest()
    assert meta["classes"] == list(REGION_CLASSES) and meta["input_size"] == [640, 640]
    assert meta["onnx_sha256"] == res["onnx_sha256"] == digest
    assert meta["format"] == 1 and meta["resize"] == "stretch" and meta["mean"] is None and meta["std"] is None
    assert meta["num_queries"] == 20 and meta["opset"] == 17
    assert meta["inputs"] == ["images", "orig_target_sizes"] and meta["outputs"] == ["labels", "boxes", "scores"]


def test_export_copies_run_metadata(exported, tmp_path):
    root, _ = exported
    meta = json.loads((root / "out" / "detector.json").read_text(encoding="utf-8"))
    assert all(meta[k] is None for k in RUN_KEYS)

    tiny_dfine_for_export().save_pretrained(tmp_path / "best")
    run = {"model_id": "org/model", "revision": "abc123", "source": "synth_layout", "subset_digest": "d1g3st",
           "best_epoch": 3}
    (tmp_path / "run.json").write_text(json.dumps(run), encoding="utf-8")
    export(tmp_path / "best", tmp_path / "out")
    meta = json.loads((tmp_path / "out" / "detector.json").read_text(encoding="utf-8"))
    assert [meta[k] for k in RUN_KEYS] == ["org/model", "abc123", "synth_layout", "d1g3st"]


def test_exported_graph_io_names(exported):
    sess = session(exported[0])
    assert [i.name for i in sess.get_inputs()] == ["images", "orig_target_sizes"]
    outs = sess.get_outputs()
    assert [o.name for o in outs] == ["labels", "boxes", "scores"]
    assert all(o.shape[1] == 20 and not isinstance(o.shape[0], int) for o in outs)
    assert outs[1].shape[2] == 4
    for n in (1, 3):
        x = np.random.default_rng(n).random((n, 3, 640, 640), dtype=np.float32)
        sizes = np.tile(np.array([[2000, 1414]], dtype=np.int64), (n, 1))
        labels, boxes, scores = sess.run(None, {"images": x, "orig_target_sizes": sizes})
        assert labels.shape == (n, 20) and labels.dtype == np.int64
        assert boxes.shape == (n, 20, 4) and boxes.dtype == np.float32
        assert scores.shape == (n, 20) and scores.dtype == np.float32


def test_export_reports_parity(exported):
    res = exported[1]
    assert 0 <= res["max_score_diff"] <= 1e-3 and 0 <= res["max_box_diff"] <= 0.5


def test_export_parity_failure_removes_files(exported, tmp_path, monkeypatch):
    real = onnxruntime.InferenceSession

    class Shifted(real):
        def run(self, names, feed, *args, **kwargs):
            labels, boxes, scores = super().run(names, feed, *args, **kwargs)
            return [labels, boxes, scores * 0.5]

    monkeypatch.setattr(onnxruntime, "InferenceSession", Shifted)
    with pytest.raises(RuntimeError):
        export(exported[0] / "best", tmp_path / "out")
    assert not (tmp_path / "out" / "detector.onnx").exists()
    assert not (tmp_path / "out" / "detector.json").exists()


def test_export_refuses_existing_out(exported, tmp_path):
    (tmp_path / "keep.txt").write_text("x", encoding="utf-8")
    assert main(["--model-dir", str(exported[0] / "best"), "--out", str(tmp_path)]) == 1
    assert [p.name for p in tmp_path.iterdir()] == ["keep.txt"]
