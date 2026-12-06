import json

import numpy as np
import pytest

from evalkit import structure_runs as sr
from evalkit.candidates.gnn_train import run_dir
from evalkit.metrics import bootstrap_ci
from evalkit.retrieval import Embeddings, evaluate_retrieval, save_embeddings
from evalkit.runs import compare_runs, load_run
from evalkit.structure import HOLDOUTS
from tests.eval_fixtures import make_index

D = "2026-12-05"
FAMS = ("adapter", "flange", "bracket", "bracket_mount", "gear")
SIB = {"adapter": "flange", "flange": "adapter", "bracket": "bracket_mount", "bracket_mount": "bracket"}
KW = dict(name="g-s0", model="m", notes="", date=D)


def _index(tmp_path):
    return make_index(tmp_path, [("synth", f, s) for f in FAMS for s in ("train",) * 5 + ("test",)])


def _emb(index, good, meta=None) -> Embeddings:
    """색인 행은 자기 유형의 축. 질의는 유형이 good에 들면 형제 유형의 축(만점), 아니면 gear 축(0점)."""
    rows, eye = sorted(index.rows, key=lambda r: r.path), np.eye(len(FAMS), dtype=np.float32)

    def vec(r):
        if r.split != "test":
            return eye[FAMS.index(r.raw_label)]
        return eye[FAMS.index(SIB[r.raw_label] if r.raw_label in good else "gear")]

    return Embeddings([r.path for r in rows], np.stack([vec(r) for r in rows]), meta or {})


def _folds(index):
    return {k: _emb(index, HOLDOUTS[k]) for k in ("a", "b")}


def test_heldout_takes_each_query_from_its_fold(tmp_path):
    idx = _index(tmp_path)
    embs = _folds(idx)
    run = sr.heldout_record(idx, "synth", embs, **KW)
    assert len(run.ids) == 4 and run.per_item["p_at_5"] == [1.0] * 4 and run.per_item["ap_at_10"] == [1.0] * 4
    swapped = sr.heldout_record(idx, "synth", {"a": embs["b"], "b": embs["a"]}, **KW)
    assert swapped.per_item["p_at_5"] == [0.0] * 4


def test_heldout_matches_plain_lfo_layout(tmp_path):
    idx = _index(tmp_path)
    embs = _folds(idx)
    run = sr.heldout_record(idx, "synth", embs, **KW)
    plain = evaluate_retrieval(idx, "synth", embs["a"], name="x", model="m", config={}, notes="", date=D,
                               leave_family_out=True)
    assert run.ids == plain.ids and run.subset_digest == plain.subset_digest
    assert run.config["protocol"] == "leave_family_out" and run.config["clusters"] == plain.config["clusters"]
    assert run.config["heldout"] == {"a": sorted(HOLDOUTS["a"]), "b": sorted(HOLDOUTS["b"])}
    assert run.config["chance_p_at_5"] == plain.config["chance_p_at_5"]
    assert compare_runs(run, plain, "p_at_5")[0] == pytest.approx(0.5)  # 이미지 쪽 유형 제외 기록과도 이렇게 견준다


def test_heldout_rejects_query_outside_folds(tmp_path):
    idx = _index(tmp_path)
    with pytest.raises(ValueError, match="bracket_mount"):
        sr.heldout_record(idx, "synth", _folds(idx), **KW,
                          holdouts={"a": frozenset({"adapter"}), "b": frozenset({"flange", "bracket"})})


def test_heldout_rejects_overlapping_folds(tmp_path):
    idx = _index(tmp_path)
    with pytest.raises(ValueError, match="adapter"):
        sr.heldout_record(idx, "synth", _folds(idx), **KW,
                          holdouts={"a": HOLDOUTS["a"], "b": HOLDOUTS["b"] | {"adapter"}})


def test_seed_mean_averages_and_keeps_per_seed(tmp_path):
    idx = _index(tmp_path)
    embs = _folds(idx)
    r0 = sr.heldout_record(idx, "synth", embs, **KW)
    r1 = sr.heldout_record(idx, "synth", {"a": embs["b"], "b": embs["a"]}, **KW)
    m = sr.seed_mean([r0, r1], seeds=[0, 1], name="g__synth-lfo", model="m", notes="n", extra={"arch": "gin"})
    assert m.per_item["p_at_5"] == [0.5] * 4 and m.summary["p_at_5"][0] == 0.5
    assert m.config["seeds"] == [0, 1] and m.config["arch"] == "gin" and m.config["protocol"] == "leave_family_out"
    assert m.config["per_seed"]["0"] == {"p_at_5": 1.0, "ap_at_10": 1.0} and m.config["per_seed"]["1"]["p_at_5"] == 0.0
    assert m.ids == r0.ids and m.subset_digest == r0.subset_digest and m.name == "g__synth-lfo" and m.notes == "n"


def test_seed_mean_standard_uses_query_bootstrap(tmp_path):
    idx = _index(tmp_path)
    runs = [evaluate_retrieval(idx, "synth", _emb(idx, good), name="x", model="m", config={}, notes="", date=D)
            for good in (frozenset(), frozenset(SIB))]
    m = sr.seed_mean(runs, seeds=[0, 1], name="g__synth", model="m", notes="", extra={})
    assert m.summary["p_at_5"] == list(bootstrap_ci(np.array(m.per_item["p_at_5"])))
    assert "protocol" not in m.config


def test_seed_mean_rejects_mismatched_runs(tmp_path):
    idx = _index(tmp_path)
    lfo = sr.heldout_record(idx, "synth", _folds(idx), **KW)
    std = evaluate_retrieval(idx, "synth", _emb(idx, frozenset()), name="x", model="m", config={}, notes="", date=D)
    with pytest.raises(ValueError):
        sr.seed_mean([lfo, std], seeds=[0, 1], name="g", model="m", notes="", extra={})


def _write_runs(idx, root, arch_dir, holdouts):
    """seed 1만 틀린 임베딩이다(표준은 전부 gear 축, 유형 보류는 다른 벌의 것). seconds는 1 + seed.
    seed를 구별하지 않고 읽는 구현은 값이 달라진다."""
    for h in holdouts:
        for s in sr.SEEDS:
            if h == "none":
                good = frozenset() if s == 1 else frozenset(SIB)
            else:
                good = HOLDOUTS[{"a": "b", "b": "a"}[h] if s == 1 else h]
            d = run_dir(root, arch_dir, h, s)
            save_embeddings(_emb(idx, good, {"holdout": h, "seed": str(s)}), d / "emb.npz")
            (d / "train_log.json").write_text(json.dumps({"seconds": 1.0 + s}), encoding="utf-8")


def test_build_records(tmp_path):
    idx = _index(tmp_path / "data")
    _write_runs(idx, tmp_path / "gnn", "gin", ("none", "a", "b"))
    std, lfo = sr.build_records(idx, tmp_path / "gnn", "gin", date=D)
    assert (std.name, lfo.name) == ("gin__synth", "gin__synth-lfo") and std.model == sr.MODELS["gin"]
    assert std.config["seeds"] == [0, 1, 2] and std.config["exclude_layers"] == ["SHEET"]
    # 표준 질의 다섯(adapter, bracket, bracket_mount, flange, gear 순). seed 1에서는 gear만 맞는다
    assert [std.config["per_seed"][s]["p_at_5"] for s in "012"] == pytest.approx([1.0, 0.2, 1.0])
    assert std.per_item["p_at_5"] == pytest.approx([2 / 3] * 4 + [1.0])
    assert [lfo.config["per_seed"][s]["p_at_5"] for s in "012"] == pytest.approx([1.0, 0.0, 1.0])
    assert lfo.per_item["p_at_5"] == pytest.approx([2 / 3] * 4)
    assert std.config["train_seconds"] == 6.0 and lfo.config["train_seconds"] == 12.0
    assert lfo.notes.endswith("질의의 유형은 학습에서도 뺌")


def test_build_records_untrained_uses_std_dirs(tmp_path):
    idx = _index(tmp_path / "data")
    _write_runs(idx, tmp_path / "gnn", "gin-untrained", ("none",))
    std, lfo = sr.build_records(idx, tmp_path / "gnn", "gin-untrained", date=D)
    assert lfo.name == "gin-untrained__synth-lfo" and lfo.notes.endswith("학습 없음") and len(lfo.ids) == 4
    assert lfo.config["train_seconds"] == 6.0  # 같은 폴더 셋을 두 벌이 함께 쓴다. 한 번만 센다


def test_build_records_rejects_mismatched_meta(tmp_path):
    idx = _index(tmp_path / "data")
    _write_runs(idx, tmp_path / "gnn", "gin", ("none", "a", "b"))
    wrong = _emb(idx, HOLDOUTS["a"], {"holdout": "b", "seed": "0"})  # 벌 b의 임베딩이 벌 a 폴더에 놓였다
    save_embeddings(wrong, run_dir(tmp_path / "gnn", "gin", "a", 0) / "emb.npz")
    with pytest.raises(ValueError, match="hoa-s0"):
        sr.build_records(idx, tmp_path / "gnn", "gin", date=D)


def test_build_records_names_missing_file(tmp_path):
    idx = _index(tmp_path / "data")
    _write_runs(idx, tmp_path / "gnn", "gin", ("none", "a"))
    with pytest.raises(FileNotFoundError, match="hob-s0"):
        sr.build_records(idx, tmp_path / "gnn", "gin", date=D)


def test_record_sib_uses_only_standard_folders(tmp_path):
    idx = _index(tmp_path / "data")
    _write_runs(idx, tmp_path / "gnn", "gin", ("none",))
    sib = sr._record(idx, tmp_path / "gnn", "gin", "sib", date=D)
    plain = evaluate_retrieval(idx, "synth", _emb(idx, frozenset(SIB)), name="x", model="m", config={}, notes="",
                               date=D, leave_family_out=True)
    assert sib.name == "gin__synth-sib" and sib.ids == plain.ids
    assert set(sib.config["per_seed"]) == {"0", "1", "2"} and sib.config["train_seconds"] == 6.0
    # 표준 폴더의 seed 1은 질의가 전부 gear 축이라 0점, 나머지는 형제 축이라 만점
    assert [sib.config["per_seed"][s]["p_at_5"] for s in "012"] == pytest.approx([1.0, 0.0, 1.0])
    assert sib.notes.endswith("(질의의 유형은 학습에 있음)")


def test_record_sib_equals_lfo_for_untrained(tmp_path):
    idx = _index(tmp_path / "data")
    _write_runs(idx, tmp_path / "gnn", "gin-untrained", ("none",))
    sib = sr._record(idx, tmp_path / "gnn", "gin-untrained", "sib", date=D)
    lfo = sr._record(idx, tmp_path / "gnn", "gin-untrained", "lfo", date=D)
    assert sib.name == "gin-untrained__synth-sib" and sib.notes != lfo.notes
    assert sib.ids == lfo.ids and sib.per_item == lfo.per_item and sib.summary == lfo.summary
    assert sib.config["per_seed"] == lfo.config["per_seed"]


def test_main_kinds_sib_writes_one_record(tmp_path, monkeypatch):
    idx = _index(tmp_path / "data")
    _write_runs(idx, tmp_path / "gnn", "gin", ("none",))
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))
    runs = tmp_path / "runs"
    assert sr.main(["--root", str(tmp_path / "gnn"), "--arch", "gin", "--runs-dir", str(runs), "--kinds", "sib"]) == 0
    assert sorted(p.name for p in runs.iterdir()) == ["gin__synth-sib.json"]


def test_cli_writes_two_records(tmp_path, monkeypatch, capsys):
    idx = _index(tmp_path / "data")
    _write_runs(idx, tmp_path / "gnn", "gin", ("none", "a", "b"))
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))
    args = ["--root", str(tmp_path / "gnn"), "--arch", "gin", "--runs-dir", str(tmp_path / "runs")]
    assert sr.main(args) == 0
    assert load_run(tmp_path / "runs" / "gin__synth-lfo.json").summary["p_at_5"][0] == pytest.approx(2 / 3)
    assert "seed별 P@5" in capsys.readouterr().out
    assert sr.main(args) == 1
    assert sr.main(args + ["--overwrite"]) == 0
