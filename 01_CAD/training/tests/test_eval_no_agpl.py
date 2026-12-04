import importlib.metadata
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIB = "ultralytics"
SELF = "tests/test_eval_no_agpl.py"
# v5.6 평가 스크립트. 이 브랜치보다 먼저 있었고 Plan 7에서 정리한다
ALLOWED = "scripts/evaluate_models.py"
BASELINE_IMPORT = re.compile(r"^\s*(from|import)\s+(baseline|predict_yolo)\b", re.MULTILINE)


def offenders(root: Path) -> list[str]:
    """root 기준 상대 경로: AGPL 라이브러리 이름이 나오는 .py·requirements 파일, baseline 폴더를 가져오는 cadset·evalkit 파일."""
    files = [p for p in root.rglob("*.py") if "__pycache__" not in p.parts] + list(root.glob("requirements*.txt"))
    out = []
    for p in files:
        rel = p.relative_to(root).as_posix()
        if rel.startswith("baseline/") or rel in (SELF, ALLOWED):
            continue
        text = p.read_text(encoding="utf-8")
        if LIB in text or (rel.split("/")[0] in ("cadset", "evalkit") and BASELINE_IMPORT.search(text)):
            out.append(rel)
    return sorted(out)


def test_ultralytics_not_installed_here():
    assert importlib.util.find_spec(LIB) is None


@pytest.mark.parametrize("dist", [LIB, LIB + "-thop"])
def test_agpl_distributions_not_installed_here(dist):
    # 모듈 이름 thop은 MIT 패키지도 쓰므로 배포 이름으로 확인한다
    with pytest.raises(importlib.metadata.PackageNotFoundError):
        importlib.metadata.distribution(dist)


def test_training_tree_is_clean():
    assert (ROOT / "cadset").is_dir() and (ROOT / "evalkit").is_dir()
    assert offenders(ROOT) == []


def test_scan_flags_planted_files(tmp_path):
    for rel, text in (("x.py", f"import {LIB}\n"), ("requirements-x.txt", f"{LIB}>=8\n"),
                      ("baseline/p.py", f"from {LIB} import YOLO\n"),
                      ("evalkit/a.py", "from baseline.predict_yolo import x\n"),
                      ("evalkit/b.py", "from evalkit.baselines.e5_text import E5Embedder\n"),
                      ("scripts/c.py", "from baseline.predict_yolo import x\n")):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    assert offenders(tmp_path) == ["evalkit/a.py", "requirements-x.txt", "x.py"]


def test_baseline_import_pattern():
    assert BASELINE_IMPORT.search("from baseline.predict_yolo import x")
    assert BASELINE_IMPORT.search("x = 1\n    import predict_yolo\n")
    assert not BASELINE_IMPORT.search("from evalkit.baselines.e5_text import E5Embedder")
    assert not BASELINE_IMPORT.search("import baselines")
