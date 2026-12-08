import json
import sys
from collections import Counter

import numpy as np
import pytest
from PIL import Image

from evalkit import scan_runs
from evalkit.runs import load_run
from evalkit.scan_runs import choose_recipe, main, score_tokens, time_plan, verdict
from evalkit.scanbench import gt_tokens
from tests.eval_fixtures import make_synth_index

from core.scan_cleanup import model_input, pad_box  # noqa: E402

GOOD = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2048 2048"><text x="9" y="9">SYN-ADA-00000</text>'
        '<path d="M0 0L10 10" stroke="#000"/></svg>')

_FAKE_WORKER = """
import json, sys
from pathlib import Path
from PIL import Image
SVG, EXIT_CODE = {svg!r}, {code}
a = sys.argv[1:]
if "--image" in a:
    out = Path(a[a.index("--out") + 1])
    out.mkdir(parents=True, exist_ok=True)
    (out / "vector.raw.svg").write_text(SVG, encoding="utf-8")
    (out / "result.json").write_text(json.dumps({{"ok": EXIT_CODE == 0, "closed": EXIT_CODE == 0,
                                                 "error": None if EXIT_CODE == 0 else "no closed svg"}}))
    sys.exit(EXIT_CODE)
if "--render" in a:
    size = int(a[a.index("--size") + 1])
    Image.new("RGB", (size, size), "white").save(a[a.index("--out") + 1])
"""


def setup(tmp_path, monkeypatch, split="test", svg=GOOD, exit_code=0):
    root = tmp_path / "root"
    index = make_synth_index(root, [("adapter", split)], px_long_side=2000)
    monkeypatch.setenv("CAD_DATA_ROOT", str(root))
    answer = " ".join(gt_tokens(root / index.rows[0].dxf_path).elements())
    monkeypatch.setattr(scan_runs, "_ocr_text", lambda path: answer)
    fake = tmp_path / "fake_worker.py"
    fake.write_text(_FAKE_WORKER.format(svg=svg, code=exit_code), encoding="utf-8")
    out, runs = tmp_path / "out", tmp_path / "runs"
    common = ["--per-family", "1", "--levels", "mild", "--worker-cmd", json.dumps([sys.executable, str(fake)]),
              "--out", str(out), "--runs-dir", str(runs)]
    if split == "val":
        common += ["--split", "val"]
    return out, runs, common


def test_time_plan():
    assert time_plan(10, 60) == 3            # 117 × 80초 = 2.6시간
    assert time_plan(30, 120) == 2           # 3장 5.9시간, 2장 3.9시간
    assert time_plan(40, 200) is None        # 2장도 6.1시간


def test_choose_recipe():
    assert choose_recipe(0.800, 0.809) == "gray" and choose_recipe(0.80, 0.82) == "binary" and choose_recipe(0.82, 0.80) == "gray"


def test_score_tokens():
    assert score_tokens(Counter({"100": 2, "R3": 1}), Counter({"100": 1, "26": 1})) == {"m1": pytest.approx(1 / 3), "m2": 0.5}
    assert score_tokens(Counter({"100": 1}), Counter()) == {"m1": 0.0, "m2": 0.0}


def base():      # 모든 규칙을 넘는 수치
    lv = lambda p, c, v, m2, lr, lp: {"photo": {"m1": p}, "clean": {"m1": c},
                                      "vector": {"m1": v, "m2": m2, "line_recall": lr, "line_precision": lp}}
    return {"mild": lv(0.90, 0.95, 0.94, 0.01, 0.95, 0.97), "medium": lv(0.70, 0.90, 0.89, 0.02, 0.90, 0.95),
            "strong": lv(0.30, 0.60, 0.20, 0.30, 0.40, 0.50)}


def test_verdict_all_pass_and_strong_is_report_only():
    v = verdict(base())
    assert v["C1"]["pass"] and v["V1"]["pass"] and v["V2"]["pass"] and v["V3"]["pass"] and v["vector_selectable"] is True


def test_verdict_c1_needs_every_level():
    m = base(); m["strong"]["clean"]["m1"] = 0.29
    v = verdict(m); assert v["C1"]["pass"] is False and v["C1"]["levels"] == {"mild": True, "medium": True, "strong": False}


@pytest.mark.parametrize("path,value,rule", [
    (("medium", "vector", "m2"), 0.021, "V1"), (("mild", "vector", "m1"), 0.929, "V2"),
    (("medium", "vector", "line_precision"), 0.949, "V3"), (("mild", "vector", "line_recall"), 0.899, "V3")])
def test_verdict_boundaries(path, value, rule):
    m = base(); m[path[0]][path[1]][path[2]] = value
    v = verdict(m); assert v[rule]["pass"] is False and v["vector_selectable"] is False


def test_verdict_without_vector():
    m = base(); [m[lv].pop("vector") for lv in m]
    v = verdict(m); assert v["C1"]["pass"] is True and v["V1"] is None and v["vector_selectable"] is False


def test_pipeline_end_to_end_with_fakes(tmp_path, monkeypatch):
    out, runs, common = setup(tmp_path, monkeypatch)
    for step in ("build", "clean", "ocr", "vectorize", "score", "look"):
        assert main(["--step", step, "--recipe", "gray", *common]) == 0
    assert {p.stem for p in runs.glob("*.json")} == {"photo__scanbench-mild", "clean-gray__scanbench-mild", "unlimited-svg__scanbench-mild"}
    photo = load_run(runs / "photo__scanbench-mild.json")
    assert photo.summary["m1"][0] == 1.0 and photo.source == "scanbench-mild" and photo.task == "scan" and photo.ids == ["adapter_00000"]
    vec = load_run(runs / "unlimited-svg__scanbench-mild.json")
    assert 0 < vec.summary["m1"][0] < 1 and vec.summary["m2"][0] == 0.0 and vec.config["failed"] == 0 and vec.per_item["ok"] == [1.0]
    assert (out / "look" / "mild" / "adapter_00000.jpg").exists()


def test_recipe_is_chosen_on_the_val_set(tmp_path, monkeypatch):
    out, runs, common = setup(tmp_path, monkeypatch, split="val")
    for step in ("build", "clean", "ocr", "recipe"):
        assert main(["--step", step, *common]) == 0
    assert json.loads((out / "recipe.json").read_text(encoding="utf-8"))["recipe"] == "gray"      # 가짜 OCR이라 두 조합이 같다
    assert main(["--step", "score", "--recipe", "gray", *common]) != 0 and not list(runs.glob("*.json"))   # val 세트로는 기록을 쓰지 않는다


def test_recipe_step_refuses_the_test_set(tmp_path, monkeypatch):
    out, runs, common = setup(tmp_path, monkeypatch)
    for step in ("build", "clean", "ocr"):
        assert main(["--step", step, *common]) == 0
    assert main(["--step", "recipe", *common]) != 0 and not (out / "recipe.json").exists()


def test_build_refuses_a_different_set(tmp_path, monkeypatch):
    out, runs, common = setup(tmp_path, monkeypatch)
    assert main(["--step", "build", *common]) == 0 and main(["--step", "build", *common]) == 0     # 같은 인자면 건너뛴다
    assert main(["--step", "build", *["none" if a == "mild" else a for a in common]]) != 0


def test_failed_vector_scores_zero(tmp_path, monkeypatch):
    out, runs, common = setup(tmp_path, monkeypatch, svg='<svg viewBox="0 0 2048 2048"><path d="M0 0"', exit_code=2)
    for step in ("build", "clean", "ocr", "vectorize", "score"):
        assert main(["--step", step, "--recipe", "gray", *common]) == 0
    vec = load_run(runs / "unlimited-svg__scanbench-mild.json")
    assert vec.config["failed"] == 1 and vec.per_item["ok"] == [0.0]
    assert vec.summary["m1"][0] == 0.0 and vec.summary["line_recall"][0] == 0.0 and vec.summary["m2"][0] == 1.0


def test_vector_without_text_falls_back_to_ocr(tmp_path, monkeypatch):
    out, runs, common = setup(tmp_path, monkeypatch,
                              svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2048 2048"><path d="M0 0L10 10" stroke="#000"/></svg>')
    for step in ("build", "clean", "ocr", "vectorize", "score"):
        assert main(["--step", step, "--recipe", "gray", *common]) == 0
    assert (out / "ocr" / "vector" / "mild" / "adapter_00000.json").exists()
    assert load_run(runs / "unlimited-svg__scanbench-mild.json").summary["m1"][0] == 1.0     # 가짜 OCR이 정답 글을 돌려준다


def test_choose_recipe_boundary_is_not_a_float_artifact():
    assert choose_recipe(0.81, 0.82) == "binary" and choose_recipe(0.71, 0.72) == "binary" and choose_recipe(0.81, 0.819) == "gray"


def test_verdict_v2_boundary_is_not_a_float_artifact():
    m = base(); m["mild"]["clean"]["m1"] = 0.20; m["mild"]["vector"]["m1"] = 0.18
    assert verdict(m)["V2"]["levels"]["mild"] is True


def test_vector_lines_ignore_the_padding_band():
    w, h = 2000, 1414
    lines = np.zeros((h, w), bool); lines[699:702, 100:1900] = True
    clean = np.full((h, w), 255, np.uint8); clean[699:702, 100:1900] = 0
    white = np.asarray(model_input(clean))
    banded = white.copy()
    x0, y0, w2, h2 = pad_box(w, h)
    outside = np.ones(white.shape, bool); outside[y0:y0 + h2, x0:x0 + w2] = False
    banded[outside] = 0                                            # 모델이 띠를 짙은 사각형으로 다시 그린 경우
    true = [[0, 0], [w, 0], [w, h], [0, h]]
    auto = [[4, 4], [w - 4, 4], [w - 4, h - 4], [4, h - 4]]        # 찾은 모서리가 진짜 종이보다 안쪽
    ref = scan_runs._gt_line_scores(white, lines, lines, auto, true, pad_from=(w, h))
    assert ref[1] > 0.9 and scan_runs._gt_line_scores(banded, lines, lines, auto, true, pad_from=(w, h)) == ref


def test_vector_is_tied_to_the_clean_recipe_it_came_from(tmp_path, monkeypatch):
    out, runs, common = setup(tmp_path, monkeypatch)
    for step in ("build", "clean", "ocr"):
        assert main(["--step", step, *common]) == 0                # 두 조합 모두
    assert main(["--step", "vectorize", "--recipe", "gray", *common]) == 0
    assert main(["--step", "score", "--recipe", "binary", *common]) != 0 and not list(runs.glob("*.json"))
    assert main(["--step", "look", "--recipe", "binary", *common]) != 0
    Image.new("L", (300, 200), 255).save(out / "clean" / "gray" / "mild" / "adapter_00000.png")      # 정리본이 달라졌다
    assert main(["--step", "score", "--recipe", "gray", *common]) != 0
    assert main(["--step", "vectorize", "--recipe", "gray", *common]) != 0
    assert main(["--step", "vectorize", "--recipe", "gray", "--overwrite", *common]) == 0
    assert main(["--step", "score", "--recipe", "gray", *common]) != 0       # 정리본의 OCR도 옛 그림을 읽은 것이다
    assert main(["--step", "ocr", "--overwrite", *common]) == 0
    assert main(["--step", "score", "--recipe", "gray", *common]) == 0


def test_ocr_is_tied_to_the_image_it_read(tmp_path, monkeypatch):
    out, runs, common = setup(tmp_path, monkeypatch)
    for step in ("build", "clean", "ocr", "vectorize"):
        assert main(["--step", step, "--recipe", "gray", *common]) == 0
    photo = scan_runs._photo_path(out, "mild", "adapter_00000")
    Image.new("RGB", (300, 200), "white").save(photo)                                    # 사진이 달라졌다
    assert main(["--step", "score", "--recipe", "gray", *common]) != 0 and not list(runs.glob("*.json"))
    assert main(["--step", "ocr", "--recipe", "gray", "--overwrite", *common]) == 0
    ocr = scan_runs._ocr_json(out, "clean-gray", "mild", "adapter_00000")
    old = json.loads(ocr.read_text(encoding="utf-8")); old.pop("image_sha256")
    ocr.write_text(json.dumps(old), encoding="utf-8")                                    # 필드가 없는 옛 파일
    assert main(["--step", "score", "--recipe", "gray", *common]) != 0 and not list(runs.glob("*.json"))
    assert main(["--step", "ocr", "--recipe", "gray", "--overwrite", *common]) == 0
    assert main(["--step", "score", "--recipe", "gray", *common]) == 0


def test_verdict_step_checks_the_vector_recipe(tmp_path, monkeypatch):
    out, runs, common = setup(tmp_path, monkeypatch)
    common = ["mild,medium,strong" if a == "mild" else a for a in common]
    for step in ("build", "clean", "ocr", "vectorize", "score"):
        assert main(["--step", step, "--recipe", "gray", *common]) == 0
    assert main(["--step", "verdict", "--recipe", "gray", *common]) == 0
    path = runs / "unlimited-svg__scanbench-medium.json"
    rec = json.loads(path.read_text(encoding="utf-8")); rec["config"]["recipe"] = "binary"
    path.write_text(json.dumps(rec), encoding="utf-8")
    assert main(["--step", "verdict", "--recipe", "gray", *common]) != 0
