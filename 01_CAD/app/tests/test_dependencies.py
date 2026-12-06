"""파이프라인을 만드는 곳(make_pipeline)과 싱글톤(get_pipeline)."""

from unittest.mock import patch

from config.settings import settings
from core import dependencies


def test_make_pipeline_applies_overrides():
    with patch("core.pipeline.DrawingPipeline") as mock_cls:
        dependencies.make_pipeline()
        base = mock_cls.call_args.kwargs
        dependencies.make_pipeline(ocr_fast_mode=True, gnn_device="cpu")
        got = mock_cls.call_args.kwargs

    assert base["ocr_fast_mode"] is settings.ocr_fast_mode is False
    assert base["vector_store_dir"] == str(settings.chroma_persist_dir)
    assert base["sqlite_db_path"] == settings.sqlite_db_path
    assert base["gnn_sha256"] == settings.gnn_sha256
    assert got == {**base, "ocr_fast_mode": True, "gnn_device": "cpu"}

    dependencies.reset_pipeline()
    try:
        with patch("core.dependencies.make_pipeline", return_value=object()) as mock_make:
            first = dependencies.get_pipeline()
            second = dependencies.get_pipeline()
        mock_make.assert_called_once_with()
        assert first is second
    finally:
        dependencies.reset_pipeline()
