import sys
import types

import numpy as np
import pytest
import torch
from PIL import Image

from evalkit.baselines import openclip_image
from evalkit.regions import MASK_CLASSES, RegionIndex
from evalkit.retrieval import load_embeddings
from tests.eval_fixtures import assert_box_whitened, make_index, make_synth_index


@pytest.fixture
def fake_clip(monkeypatch):
    """가짜 open_clip: 변환이 받은 이미지를 seen에 모으고, 모델은 채널 평균을 임베딩으로 돌려준다."""
    seen: list[Image.Image] = []
    calls: dict = {}

    def preprocess(img):
        seen.append(img)
        return torch.from_numpy(np.asarray(img.resize((8, 8)), dtype=np.float32)).permute(2, 0, 1)

    class Model:
        def eval(self):
            return self

        def to(self, device):
            calls["device"] = device
            return self

        def encode_image(self, batch):
            calls.setdefault("batches", []).append(len(batch))
            return batch.mean(dim=(2, 3)) + 1.0  # (B, 3)

    def create(name, pretrained):
        calls["name"], calls["pretrained"] = name, pretrained
        return Model(), None, preprocess

    mod = types.ModuleType("open_clip")
    mod.create_model_and_transforms = create
    monkeypatch.setitem(sys.modules, "open_clip", mod)
    return types.SimpleNamespace(seen=seen, calls=calls)


def test_embed_rows_order_shape_and_norm(tmp_path, fake_clip):
    idx = make_index(tmp_path, [("uspto", "F16B", "train")] * 3)
    rows = [idx.rows[2], idx.rows[0], idx.rows[1]]
    e = openclip_image.embed_rows(idx, rows, None, device="cpu")
    assert e.paths == [r.path for r in rows]
    assert e.emb.shape == (3, 3) and e.emb.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(e.emb, axis=1), 1.0, atol=1e-6)
    want = np.array([[i + 1.0, 51.0, 51.0] for i in (2, 0, 1)])
    np.testing.assert_allclose(e.emb, want / np.linalg.norm(want, axis=1, keepdims=True), atol=1e-6)
    assert fake_clip.calls["name"] == "ViT-L-14" and fake_clip.calls["pretrained"] == "datacomp_xl_s13b_b90k"
    assert fake_clip.calls["device"] == "cpu"
    # 해상도는 변환이 실제로 낸 크기(가짜 변환은 8×8)다. 선형 헤드가 이 세 키를 요구한다.
    assert e.meta == {"encoder": "open_clip/ViT-L-14", "resolution": "8", "revision": "datacomp_xl_s13b_b90k"}


def test_embed_rows_passes_masked_images(tmp_path, fake_clip):
    idx = make_synth_index(tmp_path, [("shaft_assembly", "train")])  # 조립 유형은 늘 부품표가 있다
    regions = RegionIndex.load(idx.root)
    row = idx.rows[0]
    openclip_image.embed_rows(idx, [row], regions, device="cpu")
    boxes = regions.boxes(row.path, MASK_CLASSES)
    assert sorted(n for n, _ in boxes) == ["parts_table", "title_block"]
    with Image.open(idx.abspath(row)) as orig:
        for _, box in boxes:
            assert_box_whitened(orig, fake_clip.seen[0], box)


def test_batches_cover_all_rows(tmp_path, fake_clip):
    idx = make_index(tmp_path, [("uspto", "F16B", "train")] * 5)
    e = openclip_image.embed_rows(idx, idx.rows, None, batch_size=2, device="cpu")
    assert len(e.paths) == 5 and e.emb.shape[0] == 5
    assert fake_clip.calls["batches"] == [2, 2, 1]


def test_main_writes_npz(tmp_path, monkeypatch, fake_clip, capsys):
    idx = make_synth_index(tmp_path / "data", [("shaft", "train"), ("shaft", "test")])
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))
    out = tmp_path / "emb" / "x.npz"
    assert openclip_image.main(["--source", "synth", "--out", str(out)]) == 0
    e = load_embeddings(out)
    assert e.paths == sorted(r.path for r in idx.rows)
    assert e.emb.shape == (2, 3)
    assert "2" in capsys.readouterr().out


def test_main_without_labeled_rows(tmp_path, monkeypatch, fake_clip, capsys):
    idx = make_index(tmp_path / "data", [("archive_tm", "", "train")])
    assert not idx.select(source="archive_tm", labeled=True)
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))
    out = tmp_path / "emb" / "x.npz"
    assert openclip_image.main(["--source", "archive_tm", "--out", str(out)]) == 1
    assert not out.exists()
    assert capsys.readouterr().err.strip()


def test_main_refuses_existing_out(tmp_path, monkeypatch, fake_clip, capsys):
    idx = make_synth_index(tmp_path / "data", [("shaft", "train"), ("shaft", "test")])
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))
    out = tmp_path / "x.npz"
    out.write_bytes(b"old")
    assert openclip_image.main(["--source", "synth", "--out", str(out)]) == 1
    assert out.read_bytes() == b"old" and fake_clip.calls == {}
    assert "--overwrite" in capsys.readouterr().err
    assert openclip_image.main(["--source", "synth", "--out", str(out), "--overwrite"]) == 0
    assert load_embeddings(out).emb.shape == (2, 3)
