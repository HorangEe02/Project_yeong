from cadset.paths import data_root


def test_data_root_uses_env(monkeypatch, tmp_path):
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path))
    assert data_root() == tmp_path


def test_data_root_default(monkeypatch):
    monkeypatch.delenv("CAD_DATA_ROOT", raising=False)
    assert data_root().parts[-2:] == ("01_CAD", "datasets")


def test_data_root_empty_env_counts_as_unset(monkeypatch):
    monkeypatch.setenv("CAD_DATA_ROOT", "")
    assert data_root().parts[-2:] == ("01_CAD", "datasets")
