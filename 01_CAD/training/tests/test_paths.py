from pathlib import Path

import pytest

from cadset.paths import COCO_REL, data_root, regions_rel


def test_data_root_uses_env(monkeypatch, tmp_path):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path))
    assert data_root() == tmp_path


def test_data_root_default(monkeypatch):
    monkeypatch.delenv("CAD_DATA_ROOT", raising=False)
    assert data_root().parts[-2:] == ("01_CAD", "datasets")


def test_data_root_empty_env_counts_as_unset(monkeypatch):
    monkeypatch.setenv("CAD_DATA_ROOT", "")
    assert data_root().parts[-2:] == ("01_CAD", "datasets")


def test_regions_rel():
    assert regions_rel("synth") == COCO_REL
    assert regions_rel("synth_layout") == Path("labels/synth_layout_regions.coco.json")
    with pytest.raises(KeyError):
        regions_rel("uspto")
