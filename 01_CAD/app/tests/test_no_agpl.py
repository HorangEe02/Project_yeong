from pathlib import Path


def test_app_has_no_agpl_library_reference():
    name = "ultra" + "lytics"
    app_dir = Path(__file__).resolve().parents[1]
    files = [*app_dir.rglob("*.py"), app_dir / "requirements.txt"]
    hits = [str(p.relative_to(app_dir)) for p in files
            if name in p.read_text(encoding="utf-8", errors="ignore").lower()]
    assert hits == []
