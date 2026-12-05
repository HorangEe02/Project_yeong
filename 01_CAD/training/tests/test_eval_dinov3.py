import sys
import types

import numpy as np
import pytest
import torch
from PIL import Image

from evalkit.candidates import dinov3_image
from evalkit.candidates.dinov3_image import MODEL_IDS
from evalkit.regions import MASK_CLASSES, RegionIndex
from evalkit.retrieval import META_KEYS, load_embeddings
from tests.eval_fixtures import assert_box_whitened, make_index, make_synth_index


class FakeProcessor:
    """받은 이미지와 size를 기록하고, 이미지를 받은 size로 줄인 값을 pixel_values로 준다."""

    def __init__(self):
        self.seen: list[Image.Image] = []
        self.sizes: list[dict] = []

    def __call__(self, images, size, return_tensors):
        assert return_tensors == "pt"
        self.seen.extend(images)
        self.sizes.append(size)
        wh = (size["width"], size["height"])
        px = [torch.from_numpy(np.asarray(im.resize(wh), dtype=np.float32)).permute(2, 0, 1) for im in images]
        return {"pixel_values": torch.stack(px)}


class FakeModel:
    """pooler_output이 채널 평균 + 1인 모델. 받은 배치 크기를 기록한다."""

    def __init__(self):
        self.batches: list[int] = []
        self.config = types.SimpleNamespace(_commit_hash="abc123")

    def __call__(self, pixel_values):
        self.batches.append(len(pixel_values))
        return types.SimpleNamespace(pooler_output=pixel_values.mean(dim=(2, 3)) + 1.0)


def run(idx, rows, regions=None, **kw):
    proc, model = FakeProcessor(), FakeModel()
    kw.setdefault("resolution", 224)
    e = dinov3_image.embed_rows(idx, rows, regions, processor=proc, model=model, device="cpu", **kw)
    return e, proc, model


def test_embed_rows_order_shape_and_norm(tmp_path):
    idx = make_index(tmp_path, [("uspto", "F16B", "train")] * 3)
    rows = [idx.rows[2], idx.rows[0], idx.rows[1]]
    e, _, _ = run(idx, rows)
    assert e.paths == [r.path for r in rows]
    assert e.emb.shape == (3, 3) and e.emb.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(e.emb, axis=1), 1.0, atol=1e-6)
    want = np.array([[i + 1.0, 51.0, 51.0] for i in (2, 0, 1)])
    np.testing.assert_allclose(e.emb, want / np.linalg.norm(want, axis=1, keepdims=True), atol=1e-6)
    assert e.meta == {}


def test_embed_rows_passes_resolution(tmp_path):
    idx = make_index(tmp_path, [("uspto", "F16B", "train")])
    _, proc, _ = run(idx, idx.rows, resolution=448)
    assert proc.sizes == [{"height": 448, "width": 448}]


def test_embed_rows_rejects_wrong_input_size(tmp_path):
    idx = make_index(tmp_path, [("uspto", "F16B", "train")])

    class WrongProcessor:
        def __call__(self, images, size, return_tensors):
            return {"pixel_values": torch.zeros(len(images), 3, 8, 8)}

    model = FakeModel()
    with pytest.raises(ValueError, match=r"224.*8|8.*224"):
        dinov3_image.embed_rows(idx, idx.rows, None, processor=WrongProcessor(), model=model, device="cpu",
                                resolution=224)
    assert model.batches == []


def test_embed_rows_batches(tmp_path):
    idx = make_index(tmp_path, [("uspto", "F16B", "train")] * 5)
    e, _, model = run(idx, idx.rows, batch_size=2)
    assert e.emb.shape[0] == 5 and model.batches == [2, 2, 1]


def test_embed_rows_masks_synth_regions(tmp_path):
    idx = make_synth_index(tmp_path, [("shaft_assembly", "train")])  # 조립 유형은 늘 부품표가 있다
    regions = RegionIndex.load(idx.root)
    row = idx.rows[0]
    _, proc, _ = run(idx, [row], regions)
    boxes = regions.boxes(row.path, MASK_CLASSES)
    assert sorted(n for n, _ in boxes) == ["parts_table", "title_block"]
    with Image.open(idx.abspath(row)) as orig:
        for _, box in boxes:
            assert_box_whitened(orig, proc.seen[0], box)


def test_gray_file_reaches_processor_as_rgb(tmp_path):
    idx = make_index(tmp_path, [("uspto", "F16B", "train")])
    Image.new("L", (300, 100), 128).save(idx.abspath(idx.rows[0]))
    _, proc, _ = run(idx, idx.rows)
    assert proc.seen[0].mode == "RGB"


def test_real_processor_gives_square_input(tmp_path):
    from transformers import DINOv3ViTImageProcessorFast

    idx = make_index(tmp_path, [("uspto", "F16B", "train")])
    Image.new("L", (300, 100), 128).save(idx.abspath(idx.rows[0]))
    shapes = []

    def model(pixel_values):
        shapes.append(tuple(pixel_values.shape))
        return types.SimpleNamespace(pooler_output=torch.ones(len(pixel_values), 4))

    dinov3_image.embed_rows(idx, idx.rows, None, processor=DINOv3ViTImageProcessorFast(), model=model,
                            device="cpu", resolution=448)
    assert shapes == [(1, 3, 448, 448)]


def test_embed_rows_with_real_tiny_model(tmp_path):
    from transformers import DINOv3ViTConfig, DINOv3ViTImageProcessorFast, DINOv3ViTModel

    idx = make_index(tmp_path, [("uspto", "F16B", "train")] * 2)
    model = DINOv3ViTModel(DINOv3ViTConfig(hidden_size=32, num_hidden_layers=1, num_attention_heads=2,
                                           intermediate_size=64)).eval()
    e = dinov3_image.embed_rows(idx, idx.rows, None, processor=DINOv3ViTImageProcessorFast(), model=model,
                                device="cpu", resolution=224)
    assert e.emb.shape == (2, 32) and np.isfinite(e.emb).all()
    np.testing.assert_allclose(np.linalg.norm(e.emb, axis=1), 1.0, atol=1e-5)


def test_load_model_uses_auto_classes(monkeypatch):
    calls = {}

    class Model:
        def eval(self):
            calls["eval"] = True
            return self

        def to(self, device):
            calls["to"] = device
            return self

    mod = types.ModuleType("transformers")
    mod.AutoImageProcessor = types.SimpleNamespace(from_pretrained=lambda mid: calls.setdefault("proc", mid))
    mod.AutoModel = types.SimpleNamespace(from_pretrained=lambda mid: calls.setdefault("model", mid) and Model())
    monkeypatch.setitem(sys.modules, "transformers", mod)
    processor, model, device = dinov3_image.load_model("org/name", device="cpu")
    assert calls["proc"] == "org/name" and calls["model"] == "org/name"
    assert calls["eval"] and calls["to"] == "cpu" and device == "cpu"
    assert processor == "org/name" and isinstance(model, Model)


@pytest.fixture
def fake_load(monkeypatch):
    class Calls(list):
        procs: list  # main이 받은 가짜 processor

    calls = Calls()
    calls.procs = []

    def load(model_id, device=None):
        calls.append(model_id)
        calls.procs.append(FakeProcessor())
        return calls.procs[-1], FakeModel(), "cpu"

    monkeypatch.setattr(dinov3_image, "load_model", load)
    return calls


def test_main_writes_npz_with_meta(tmp_path, monkeypatch, fake_load, capsys):
    idx = make_index(tmp_path / "data", [("uspto", "F16B", "train"), ("uspto", "F16B", "test"),
                                         ("archive_tm", "", "train")])
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))
    out = tmp_path / "emb" / "x.npz"
    assert dinov3_image.main(["--source", "uspto", "--size", "b", "--resolution", "224", "--out", str(out)]) == 0
    e = load_embeddings(out)
    want = sorted(r.path for r in idx.select(source="uspto", labeled=True))
    assert len(want) == 2 and e.paths == want
    assert e.meta == {"encoder": MODEL_IDS["b"], "resolution": "224", "revision": "abc123"}
    assert fake_load == [MODEL_IDS["b"]]
    assert fake_load.procs[0].sizes == [{"height": 224, "width": 224}]
    assert capsys.readouterr().out.startswith("2행")
    assert set(e.meta) == set(META_KEYS)


def test_main_refuses_existing_out_before_loading(tmp_path, monkeypatch, fake_load, capsys):
    idx = make_index(tmp_path / "data", [("uspto", "F16B", "train")])
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))
    out = tmp_path / "x.npz"
    out.write_bytes(b"old")
    assert dinov3_image.main(["--source", "uspto", "--size", "b", "--resolution", "224", "--out", str(out)]) == 1
    assert out.read_bytes() == b"old" and fake_load == []
    assert "--overwrite" in capsys.readouterr().err


def test_main_access_error_says_what_to_do(tmp_path, monkeypatch, capsys):
    idx = make_index(tmp_path / "data", [("uspto", "F16B", "train")])
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))

    def load(model_id, device=None):
        raise OSError("gated\nsecond line")

    monkeypatch.setattr(dinov3_image, "load_model", load)
    out = tmp_path / "x.npz"
    assert dinov3_image.main(["--source", "uspto", "--size", "l", "--resolution", "448", "--out", str(out)]) == 2
    err = capsys.readouterr().err
    mid = MODEL_IDS["l"]
    assert mid in err and "huggingface.co/" + mid in err and "auth login" in err and "gated" in err
    assert "second line" not in err
    assert not out.exists()


def test_main_rejects_unknown_resolution():
    with pytest.raises(SystemExit) as exc:
        dinov3_image.main(["--source", "uspto", "--size", "b", "--resolution", "300", "--out", "x.npz"])
    assert exc.value.code == 2


def test_main_empty_source_returns_1(tmp_path, monkeypatch, fake_load, capsys):
    idx = make_index(tmp_path / "data", [("archive_tm", "", "train")])
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))
    out = tmp_path / "x.npz"
    assert dinov3_image.main(["--source", "archive_tm", "--size", "b", "--resolution", "224", "--out", str(out)]) == 1
    assert not out.exists() and fake_load == [] and capsys.readouterr().err.strip()
