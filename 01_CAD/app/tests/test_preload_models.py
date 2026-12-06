import importlib.util
from pathlib import Path

from config.settings import Settings
from core.embeddings import TEXT_MODELS

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "preload_models.py"


def _preload():
    spec = importlib.util.spec_from_file_location("preload_models", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _default(name):
    return Settings.model_fields[name].default


def test_preload_names_match_app_settings():
    m = _preload()
    assert (m.CLIP_MODEL, m.CLIP_PRETRAINED) == (_default("clip_model"), _default("clip_pretrained"))
    assert m.TEXT_MODEL == _default("text_embedding_model")
    assert m.TEXT_REVISION == TEXT_MODELS[m.TEXT_MODEL].revision
    assert (m.RERANKER_MODEL, m.RERANKER_REVISION) == (_default("reranker_model"), _default("reranker_revision"))
    assert m.OCR_LANG == "korean"


def test_preload_trained_model_defaults_match_app_settings():
    m = _preload()
    assert {k: v[1] for k, v in m.TRAINED_MODELS.items()} == {
        "분류 헤드": _default("yolo_cls_model_path"),
        "탐지기(onnx)": _default("yolo_det_model_path"),
        "GNN 인코더": _default("gnn_model_path"),
    }
