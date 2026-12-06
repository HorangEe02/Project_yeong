import ezdxf
import numpy as np
import pytest
import torch
from torch_geometric.data import Batch, Data

from cadset.manifest import ManifestError, ManifestIndex, ManifestRow
from cadset.taxonomy import SYNTH_FAMILIES, category_for
from evalkit import structure as st
from tests.eval_fixtures import make_synth_index


@pytest.fixture(scope="module")
def synth(tmp_path_factory):
    return make_synth_index(tmp_path_factory.mktemp("st"), [("shaft", "train"), ("flange", "test"), ("valve_body", "val")])


def _graph(n: int, seed: int = 0) -> Data:
    g = torch.Generator().manual_seed(seed)
    src = torch.arange(n) if n > 1 else torch.zeros(0, dtype=torch.long)
    ei = torch.stack([src, (src + 1) % n]) if n > 1 else torch.zeros(2, 0, dtype=torch.long)
    return Data(x=torch.rand(n, 14, generator=g), edge_index=ei, edge_attr=torch.rand(ei.shape[1], 3, generator=g))


def _row(dxf_path: str) -> ManifestRow:
    return ManifestRow("images/synth/shaft/a.png", "synth", "a", "", "own", "shaft", "shafts", "train", "a", dxf_path)


def test_builder_drops_sheet_entities(synth):
    dxf = synth.root / synth.rows[0].dxf_path
    kept = st.make_builder().parse_dxf(dxf)
    full = st.load_app_gnn().DXFGraphBuilder().parse_dxf(dxf)
    assert kept and all(e.layer != "SHEET" for e in kept)
    assert len(kept) < len(full)


def test_load_graphs_follows_rows(synth):
    rows = sorted(synth.rows, key=lambda r: r.path)
    graphs = st.load_graphs(synth, rows)
    assert len(graphs) == 3
    for g in graphs:
        assert g.x.shape[1] == 14 and g.x.shape[0] >= 2
        assert g.edge_attr.shape == (g.edge_index.shape[1], st.EDGE_DIM)
    assert torch.equal(st.load_graphs(synth, rows[::-1])[0].x, graphs[-1].x)


def _load_one(tmp_path, dxf_path: str):
    row = _row(dxf_path)
    return st.load_graphs(ManifestIndex(tmp_path, [row]), [row])  # 매니페스트에 있는 행이다. 거부 이유는 DXF 쪽이어야 한다


def test_load_graphs_rejects_row_without_dxf(tmp_path):
    with pytest.raises(ValueError, match=r"a\.png: no dxf_path"):
        _load_one(tmp_path, "")


def test_load_graphs_rejects_sheet_only_dxf(tmp_path):
    doc = ezdxf.new()
    doc.modelspace().add_line((0, 0), (1, 1), dxfattribs={"layer": "SHEET"})
    doc.saveas(tmp_path / "only.dxf")
    with pytest.raises(ValueError, match=r"a\.png: ValueError: no entities outside"):
        _load_one(tmp_path, "only.dxf")


def test_load_graphs_rejects_unreadable_dxf(tmp_path):
    (tmp_path / "bad.dxf").write_bytes(b"not a dxf")
    with pytest.raises(ValueError, match=r"a\.png: OSError"):  # ezdxf 0.18.1은 DXF가 아닌 파일에 OSError를 낸다
        _load_one(tmp_path, "bad.dxf")


def test_load_graphs_rejects_row_outside_manifest(tmp_path):
    with pytest.raises(ManifestError, match="not in manifest"):
        st.load_graphs(ManifestIndex(tmp_path, []), [_row("any.dxf")])


def test_make_encoder_kinds():
    assert type(st.make_encoder("gin")) is st.load_app_gnn().GINEncoder
    assert st.make_encoder("gin").projection[-1].out_features == 256
    assert isinstance(st.make_encoder("gine"), st.GINEEncoder)
    with pytest.raises(ValueError, match="gat"):
        st.make_encoder("gat")


@pytest.mark.parametrize("arch", st.ARCHS)
def test_encoder_shape_norm_single_node(arch):
    torch.manual_seed(0)
    model = st.make_encoder(arch, hidden=16, out_dim=8, num_layers=2).eval()
    out = st.encode(model, arch, Batch.from_data_list([_graph(1), _graph(5, 1)]))
    assert out.shape == (2, 8) and torch.isfinite(out).all()
    assert torch.allclose(out.norm(dim=1), torch.ones(2), atol=1e-5)


def test_gine_depends_on_edge_attr_gin_does_not():
    b1 = Batch.from_data_list([_graph(5)])
    b2 = b1.clone()
    b2.edge_attr = b2.edge_attr + 1.0
    for arch, same in (("gin", True), ("gine", False)):
        torch.manual_seed(0)
        model = st.make_encoder(arch, hidden=16, out_dim=8, num_layers=2).eval()
        assert torch.allclose(st.encode(model, arch, b1), st.encode(model, arch, b2), atol=1e-6) is same


def test_gine_edge_linear_shapes():
    sd = st.make_encoder("gine", hidden=16, out_dim=8, num_layers=2).state_dict()
    assert sd["convs.0.lin.weight"].shape == (14, 3) and sd["convs.1.lin.weight"].shape == (16, 3)
    gin = st.make_encoder("gin", hidden=16, out_dim=8, num_layers=2).state_dict()
    assert {k for k in sd if ".lin." not in k} == set(gin)  # 엣지 선형층만 다르다


def test_gine_edge_linear_gets_gradient():
    torch.manual_seed(0)
    model = st.make_encoder("gine", hidden=16, out_dim=8, num_layers=2).train()
    st.encode(model, "gine", Batch.from_data_list([_graph(5), _graph(4, 1)])).sum().backward()
    assert model.convs[0].lin.weight.grad.abs().sum() > 0


@pytest.mark.parametrize("arch", st.ARCHS)
def test_embed_graphs_eval_mode_and_order(arch):
    torch.manual_seed(0)
    model = st.make_encoder(arch, hidden=16, out_dim=8, num_layers=2).train()
    graphs = [_graph(n, i) for i, n in enumerate((1, 3, 5, 2))]
    one, many = st.embed_graphs(model, arch, graphs, batch_size=1), st.embed_graphs(model, arch, graphs, batch_size=64)
    assert one.shape == (4, 8) and one.dtype == np.float32
    assert np.allclose(one, many, atol=1e-5)
    assert not model.training


def test_holdouts_cover_two_family_categories():
    assert st.HOLDOUTS["none"] == frozenset()
    assert not st.HOLDOUTS["a"] & st.HOLDOUTS["b"]
    assert st.HOLDOUTS["a"] | st.HOLDOUTS["b"] == {
        "adapter", "flange", "bracket", "bracket_mount", "shaft", "shaft_assembly", "valve", "valve_body"}


def test_holdout_folds_make_family_category_one_to_one():
    # 보류 벌에서는 남은 유형 하나가 카테고리 하나라, 카테고리 라벨로 다시 학습해도 유형 라벨 학습과 같아진다
    for k in ("a", "b"):
        kept = [f for f in SYNTH_FAMILIES if f not in st.HOLDOUTS[k]]
        assert len(kept) == 9 and len({category_for("synth", f) for f in kept}) == 9
