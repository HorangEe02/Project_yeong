"""구조 채널(DXF -> 그래프 -> GNN 임베딩) 도구. 앱 core/gnn.py는 읽어서 불러 쓸 뿐 고치지 않는다."""
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
import torch
from torch import nn
from torch_geometric.data import Batch
from torch_geometric.nn import GINEConv

from cadset.manifest import ManifestIndex, ManifestRow

APP_GNN = Path(__file__).resolve().parents[2] / "app" / "core" / "gnn.py"
EXCLUDE_LAYERS = frozenset({"SHEET"})
EDGE_DIM = 3
ARCHS = ("gin", "gine")
HOLDOUTS = {
    "none": frozenset(),
    "a": frozenset({"adapter", "bracket_mount", "shaft_assembly", "valve_body"}),
    "b": frozenset({"flange", "bracket", "shaft", "valve"}),
}


def load_app_gnn() -> ModuleType:
    if "app_core_gnn" in sys.modules:
        return sys.modules["app_core_gnn"]
    spec = importlib.util.spec_from_file_location("app_core_gnn", APP_GNN)
    module = importlib.util.module_from_spec(spec)
    sys.modules["app_core_gnn"] = module
    # 앱 폴더에 __pycache__를 남기지 않는다
    old, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules["app_core_gnn"]
        raise
    finally:
        sys.dont_write_bytecode = old
    return module


_gnn = load_app_gnn()


class _Sheetless(_gnn.DXFGraphBuilder):
    def parse_dxf(self, dxf_path):
        kept = [e for e in super().parse_dxf(dxf_path) if e.layer not in EXCLUDE_LAYERS]
        if not kept:  # 앱 빌더는 이때 더미 노드 하나를 돌려준다
            raise ValueError(f"no entities outside {sorted(EXCLUDE_LAYERS)}: {dxf_path}")
        return kept


def make_builder(k_neighbors: int = 8):
    return _Sheetless(k_neighbors=k_neighbors)


def load_graphs(index: ManifestIndex, rows: list[ManifestRow], builder=None) -> list:
    builder = builder or make_builder()
    graphs = []
    for row in rows:
        index.require(row.path)
        if not row.dxf_path:
            raise ValueError(f"{row.path}: no dxf_path")
        try:
            graphs.append(builder.build_graph(index.root / row.dxf_path))
        except Exception as e:
            raise ValueError(f"{row.path}: {type(e).__name__}: {e}") from e
    return graphs


class GINEEncoder(_gnn.GINEncoder):
    """앱 GINEncoder의 층 구성·순방향을 그대로 쓰고 conv만 엣지 특징을 쓰는 GINEConv로 바꾼다."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.convs = nn.ModuleList(GINEConv(c.nn, edge_dim=EDGE_DIM) for c in self.convs)

    def forward(self, x, edge_index, edge_attr, batch=None):
        if batch is None:
            batch = torch.zeros(x.size(0), dtype=torch.long, device=x.device)
        for i in range(self.num_layers):
            x = torch.relu(self.bns[i](self.convs[i](x, edge_index, edge_attr)))
            if i < self.num_layers - 1:
                x = torch.nn.functional.dropout(x, p=self.dropout, training=self.training)
        out = self.projection(torch.cat([self._global_mean_pool(x, batch), self._global_max_pool(x, batch)], dim=-1))
        return torch.nn.functional.normalize(out, p=2, dim=-1)


def make_encoder(arch: str, *, hidden: int = 128, out_dim: int = 256, num_layers: int = 4,
                 dropout: float = 0.1) -> nn.Module:
    if arch not in ARCHS:
        raise ValueError(f"unknown arch {arch!r}, expected one of {list(ARCHS)}")
    cls = _gnn.GINEncoder if arch == "gin" else GINEEncoder
    return cls(hidden_channels=hidden, out_channels=out_dim, num_layers=num_layers, dropout=dropout)


def encode(model, arch: str, batch) -> torch.Tensor:
    if arch == "gine":
        return model(batch.x, batch.edge_index, batch.edge_attr, batch.batch)
    return model(batch.x, batch.edge_index, batch.batch)


def embed_graphs(model, arch: str, graphs: list, batch_size: int = 256) -> np.ndarray:
    model.eval()
    with torch.no_grad():
        chunks = [encode(model, arch, Batch.from_data_list(graphs[i:i + batch_size])).numpy()
                  for i in range(0, len(graphs), batch_size)]
    return np.concatenate(chunks).astype(np.float32)
