import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_ultralytics_not_installed_here():
    assert importlib.util.find_spec("ultralytics") is None


def test_no_ultralytics_in_package_sources():
    files = [p for d in ("cadset", "evalkit") for p in (ROOT / d).rglob("*.py")]
    assert files
    assert [str(p) for p in files if "ultralytics" in p.read_text(encoding="utf-8")] == []
