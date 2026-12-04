import json
import math
from collections import Counter

import numpy as np
import pytest

from evalkit import textgold
from evalkit.textgold import (CATEGORY_NAME_WORDS, GOLD_PATH, RERANK_CANDIDATES, TEXT_CATEGORIES, GoldQuery,
                              TextDoc, build_corpus, evaluate_text, load_gold, text_digest)
from tests.eval_fixtures import make_index


def _gold_with(tmp_path, *extra: dict):
    """진짜 정답셋에 질의를 덧붙인 사본. 개수 규칙은 그대로 통과하고 덧붙인 질의만 걸린다."""
    data = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    data["queries"] += [{"type": "text", "relevant_file_patterns": [], **q} for q in extra]
    path = tmp_path / "gold.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def _vec(c: float) -> list[float]:
    """질의 [1, 0]과 코사인이 c인 단위 벡터."""
    return [c, math.sqrt(1 - c * c)]


def _embedders(vectors: dict[str, list[float]], seen: dict | None = None):
    def embed(kind):
        def f(texts):
            if seen is not None:
                seen.setdefault(kind, []).append(list(texts))
            return np.array([vectors[t] for t in texts], dtype=np.float32)
        return f
    return embed("q"), embed("p")


def _run(gold, corpus, vectors, **kw):
    eq, ep = _embedders(vectors)
    return evaluate_text(gold, corpus, eq, ep, name="t", model="fake", config={"k": 1}, notes="", date="2026-12-05",
                         digest="d", **kw)


def test_real_gold_file_is_valid():
    gold = load_gold()
    for lang in ("ko", "en"):
        qs = [g for g in gold if g.lang == lang]
        assert len(qs) >= 40
        counts = Counter(c for g in qs for c in g.relevant_categories)
        assert {c: counts[c] for c in TEXT_CATEGORIES if counts[c] < 3} == {}
    assert len(TEXT_CATEGORIES) == 14 and set(CATEGORY_NAME_WORDS) == TEXT_CATEGORIES
    raw = GOLD_PATH.read_text(encoding="utf-8")
    assert "\\u" not in raw and json.loads(raw)["_comment"]


@pytest.mark.parametrize("q", [
    {"query": "round part that lets a shaft spin with a bearing race", "lang": "en", "relevant_categories": ["bearings"]},
    {"query": "회전축을 받쳐 마찰을 줄이는 베어링 구조", "lang": "ko", "relevant_categories": ["bearings"]},
    {"query": "toothed member meshing inside a valve housing", "lang": "en",
     "relevant_categories": ["gears", "valves"]},
    {"query": "parts sold as vehicle_accessories for cars", "lang": "en", "relevant_categories": ["vehicle_accessories"]},
])
def test_gold_rejects_category_name_word(tmp_path, q):
    with pytest.raises(ValueError, match="name word 1"):
        load_gold(_gold_with(tmp_path, q))


@pytest.mark.parametrize("q", [
    {"query": "a disc that turns on an axle", "lang": "ko", "relevant_categories": ["wheels"]},
    {"query": "축 고정 부품", "lang": "ko", "relevant_categories": ["bearings"]},
    {"query": "spinning shaft support", "lang": "en", "relevant_categories": ["bearings"]},
    {"query": "shaft support that spins 회전", "lang": "en", "relevant_categories": ["bearings"]},
])
def test_gold_rejects_short_or_wrong_language(tmp_path, q):
    with pytest.raises(ValueError, match="short or wrong language 1"):
        load_gold(_gold_with(tmp_path, q))


def test_gold_rejects_unknown_category_and_duplicates(tmp_path):
    shafts = {"query": "long round rod carrying torque between machines", "lang": "en",
              "relevant_categories": ["shafts"]}
    with pytest.raises(ValueError, match="unknown category 1"):
        load_gold(_gold_with(tmp_path, shafts))
    first = json.loads(GOLD_PATH.read_text(encoding="utf-8"))["queries"][0]
    with pytest.raises(ValueError, match="duplicate 1"):
        load_gold(_gold_with(tmp_path, {**first, "query": "  " + first["query"].upper() + " "}))


def test_gold_reports_all_problems_together(tmp_path):
    path = _gold_with(
        tmp_path,
        {"query": "rolling element bearing for a shaft", "lang": "en", "relevant_categories": ["bearings"]},
        {"query": "bolt that holds two plates together", "lang": "en", "relevant_categories": ["fasteners"]},
        {"query": "three word query", "lang": "en", "relevant_categories": ["gears"]},
        {"query": "long round rod carrying torque between machines", "lang": "en",
         "relevant_categories": ["shafts"]},
        {"query": "two plates held flat against each other firmly", "lang": "en",
         "relevant_categories": ["fasteners"], "type": "image"},
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    data["queries"].append(data["queries"][0])
    data["version"] = "2.0"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError) as e:
        load_gold(path)
    msg = str(e.value)
    for part in ("version", "name word 2", "short or wrong language 1", "unknown category 1", "duplicate 1",
                 "bad field 1"):
        assert part in msg


def test_build_corpus_one_doc_per_patent(tmp_path):
    idx = make_index(tmp_path, [("uspto", "F16C", "train", "US1")] * 3 + [("uspto", "F16K", "test", "US0")])
    docs = build_corpus(idx)
    assert docs == [TextDoc("uspto:US0", "valves", "title 3\nabstract 3"),
                    TextDoc("uspto:US1", "bearings", "title 0\nabstract 0")]


def test_build_corpus_mixed_category_patent_is_error(tmp_path):
    idx = make_index(tmp_path, [("uspto", "F16C", "train", "US1"), ("uspto", "F16K", "train", "US1")])
    with pytest.raises(ValueError, match="1 patents have rows of different categories"):
        build_corpus(idx)


def test_build_corpus_has_no_category_text_added(tmp_path):
    idx = make_index(tmp_path, [("uspto", "B60R", "train"), ("uspto", "F16L", "val")])
    meta = [json.loads(line) for line in (idx.root / "meta" / "uspto.jsonl").read_text(encoding="utf-8").splitlines()]
    docs = build_corpus(idx)
    assert [d.text for d in docs] == [m["title"] + "\n" + m["abstract"] for m in meta]
    for d in docs:
        assert d.category not in d.text and "B60R" not in d.text and "F16L" not in d.text


def test_build_corpus_empty_without_uspto(tmp_path):
    assert build_corpus(make_index(tmp_path, [("kaggle_airbag", "", "train"), ("archive_tm", "", "test")])) == []


def test_build_corpus_missing_meta_is_error(tmp_path):
    idx = make_index(tmp_path, [("uspto", "F16C", "train"), ("uspto", "F16K", "train"), ("uspto", "F16H", "test")])
    meta = idx.root / "meta" / "uspto.jsonl"
    meta.write_text(meta.read_text(encoding="utf-8").splitlines(keepends=True)[0], encoding="utf-8")
    with pytest.raises(ValueError, match=r"2 patents have no line .*uspto_0001"):
        build_corpus(idx)
    meta.unlink()
    with pytest.raises(ValueError, match="3 patents have no line"):
        build_corpus(idx)


def test_evaluate_text_known_ranking():
    # 코사인: d1 .9 > d2 .8 > d3 .7 > d4 .6 > d0 = d5 .5 (동점은 문서 순서라 d0이 먼저)
    cos = {"d0": 0.5, "d1": 0.9, "d2": 0.8, "d3": 0.7, "d4": 0.6, "d5": 0.5}
    cats = {"d0": "bearings", "d1": "valves", "d2": "bearings", "d3": "valves", "d4": "bearings", "d5": "gears"}
    corpus = [TextDoc(f"uspto:{k}", cats[k], k) for k in sorted(cos)]
    vectors = {k: _vec(c) for k, c in cos.items()} | {"q": [1.0, 0.0]}
    run = _run([GoldQuery("q", "en", ("bearings",))], corpus, vectors)
    # 순위의 관련 여부: d1 0, d2 1, d3 0, d4 1, d0 1, d5 0
    assert run.per_item["p_at_5"] == [pytest.approx(3 / 5)]
    idcg = 1 + 1 / math.log2(3) + 1 / math.log2(4)
    assert run.per_item["ndcg_at_10"] == [pytest.approx((1 / math.log2(3) + 1 / math.log2(5) + 1 / math.log2(6)) / idcg)]
    assert run.per_item["rr_at_10"] == [pytest.approx(1 / 2)]
    assert run.ids == ["en:000"] and run.task == "text" and run.source == "uspto" and run.subset_digest == "d"
    assert run.config == {"k": 1, "n_queries": 1, "skipped_queries": 0, "n_docs": 6, "rerank": False}
    assert set(run.summary) == {"p_at_5", "ndcg_at_10", "rr_at_10", "p_at_5_en", "ndcg_at_10_en", "rr_at_10_en"}
    assert run.summary["p_at_5"] == pytest.approx([0.6, 0.6, 0.6])


def test_evaluate_text_per_language_summary():
    corpus = [TextDoc("uspto:a", "gears", "a"), TextDoc("uspto:b", "valves", "b")]
    vectors = {"a": [1.0, 0.0], "b": [0.0, 1.0], "톱니가 맞물리는 동력 전달 부품": [1.0, 0.0],
               "flow control part": [1.0, 0.0], "part that shuts off flow": [0.0, 1.0]}
    gold = [GoldQuery("톱니가 맞물리는 동력 전달 부품", "ko", ("gears",)),
            GoldQuery("flow control part", "en", ("valves",)),
            GoldQuery("part that shuts off flow", "en", ("valves",))]
    run = _run(gold, corpus, vectors)
    assert run.ids == ["ko:000", "en:001", "en:002"]
    assert run.per_item["p_at_5"] == [pytest.approx(0.2)] * 3
    assert run.per_item["rr_at_10"] == [1.0, 0.5, 1.0]
    assert run.summary["rr_at_10_ko"] == pytest.approx([1.0, 1.0, 1.0])
    assert run.summary["rr_at_10_en"][0] == pytest.approx(0.75)
    assert run.summary["rr_at_10"][0] == pytest.approx(2.5 / 3)
    assert "p_at_5_ko" in run.summary and "p_at_5_en" in run.summary
    only_en = _run(gold[1:], corpus, vectors)
    assert not any(k.endswith("_ko") for k in only_en.summary) and "p_at_5_en" in only_en.summary


def test_rerank_reorders_only_top_candidates():
    # 문서 i의 코사인은 1 - 0.01i. d29와 d30만 관련(valves)이고 재순위기는 둘을 1로 본다
    n = RERANK_CANDIDATES + 1
    corpus = [TextDoc(f"uspto:{i:02d}", "valves" if i >= 29 else "gears", f"d{i}") for i in range(n)]
    vectors = {f"d{i}": _vec(1 - 0.01 * i) for i in range(n)} | {"q": [1.0, 0.0]}
    seen = []

    def rerank(query, docs):
        seen.append((query, list(docs)))
        return np.array([1.0 if d in ("d29", "d30") else 0.0 for d in docs])

    gold = [GoldQuery("q", "en", ("valves",))]
    assert _run(gold, corpus, vectors).per_item["rr_at_10"] == [0.0]
    run = _run(gold, corpus, vectors, rerank=rerank)
    assert seen == [("q", [f"d{i}" for i in range(RERANK_CANDIDATES)])]
    # d29만 1위로 오르고 d30은 31위에 남는다: P@5 = 1/5 (d30도 올랐다면 2/5)
    assert run.per_item["p_at_5"] == [pytest.approx(0.2)]
    assert run.per_item["rr_at_10"] == [1.0]
    assert run.config["rerank"] is True


@pytest.mark.parametrize("rerank_b, rr", [(0.8, 1.0), (0.7, 0.5)])
def test_rerank_blend_weights(rerank_b, rr):
    # A: 코사인 .9, rerank .6 -> .7*.6 + .3*.9 = .69
    # B: 코사인 .5, rerank .8 -> .56 + .15 = .71 (B가 앞선다). rerank .7이면 .49 + .15 = .64 (A가 앞선다)
    corpus = [TextDoc("uspto:a", "gears", "A"), TextDoc("uspto:b", "valves", "B")]
    vectors = {"A": _vec(0.9), "B": _vec(0.5), "q": [1.0, 0.0]}
    run = _run([GoldQuery("q", "en", ("valves",))], corpus, vectors,
               rerank=lambda q, docs: np.array([{"A": 0.6, "B": rerank_b}[d] for d in docs]))
    assert run.per_item["rr_at_10"] == [rr]


def test_query_without_documents_is_skipped():
    corpus = [TextDoc("uspto:a", "gears", "a"), TextDoc("uspto:b", "valves", "b")]
    vectors = {"a": [1.0, 0.0], "b": [0.0, 1.0], "q0": [1.0, 0.0], "q1": [1.0, 0.0], "q2": [0.0, 1.0]}
    gold = [GoldQuery("q0", "en", ("gears",)), GoldQuery("q1", "en", ("pipes",)),
            GoldQuery("q2", "en", ("valves", "pipes"))]
    seen = {}
    eq, ep = _embedders(vectors, seen)
    run = evaluate_text(gold, corpus, eq, ep, name="t", model="fake", config={}, notes="", date="2026-12-05",
                        digest="d")
    assert run.ids == ["en:000", "en:002"]
    assert seen["q"] == [["q0", "q2"]]
    assert run.config["skipped_queries"] == 1 and run.config["n_queries"] == 3
    with pytest.raises(ValueError, match="no query"):
        evaluate_text(gold[1:2], corpus, eq, ep, name="t", model="fake", config={}, notes="", date="2026-12-05",
                      digest="d")


def test_empty_corpus_is_error_and_main_returns_2(tmp_path, monkeypatch, capsys):
    with pytest.raises(ValueError, match="corpus is empty"):
        _run([GoldQuery("q", "en", ("gears",))], [], {"q": [1.0, 0.0]})

    def boom(*a, **k):
        raise AssertionError("model constructed")

    monkeypatch.setattr(textgold, "E5Embedder", boom)
    monkeypatch.setattr(textgold, "MsMarcoReranker", boom)
    make_index(tmp_path / "data", [("kaggle_airbag", "", "train")])
    monkeypatch.setenv("CAD_DATA_ROOT", str(tmp_path / "data"))
    runs = tmp_path / "runs"
    assert textgold.main(["--name", "e5-small__uspto", "--rerank", "--runs-dir", str(runs)]) == 2
    assert capsys.readouterr().out.startswith("보류: uspto 행이 없다")
    assert not runs.exists()


def test_main_writes_run_with_fake_models(tmp_path, monkeypatch, capsys):
    idx = make_index(tmp_path / "data", [("uspto", c, "train") for c in sorted(textgold.IPC_SUBCLASSES)])
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))

    class Fake:
        def embed_queries(self, texts):
            return np.ones((len(texts), 2), dtype=np.float32)

        def embed_passages(self, texts):
            return np.ones((len(texts), 2), dtype=np.float32)

        def __call__(self, query, docs):
            return np.zeros(len(docs))

    monkeypatch.setattr(textgold, "E5Embedder", Fake)
    monkeypatch.setattr(textgold, "MsMarcoReranker", Fake)
    runs = tmp_path / "runs"
    assert textgold.main(["--name", "x__uspto", "--rerank", "--runs-dir", str(runs), "--notes", "n"]) == 0
    rec = json.loads((runs / "x__uspto.json").read_text(encoding="utf-8"))
    assert rec["model"] == textgold.E5_MODEL + " + " + textgold.RERANK_MODEL
    assert rec["subset_digest"] == text_digest(idx) and rec["notes"] == "n"
    assert rec["config"]["n_docs"] == 14 and rec["config"]["rerank"] is True
    assert len(rec["ids"]) == len(load_gold())
    assert capsys.readouterr().out.startswith("x__uspto: ")


def test_text_digest_changes_with_gold_or_rows(tmp_path):
    specs = [("uspto", "F16C", "train"), ("uspto", "F16K", "test")]
    a = make_index(tmp_path / "a", specs)
    b = make_index(tmp_path / "b", specs)
    c = make_index(tmp_path / "c", [specs[0], ("uspto", "F16K", "val")])
    gold = tmp_path / "gold.json"
    gold.write_bytes(GOLD_PATH.read_bytes())
    base = text_digest(a, gold)
    assert text_digest(b, gold) == base == text_digest(a)
    assert text_digest(c, gold) != base
    gold.write_bytes(GOLD_PATH.read_bytes().replace(b'"3.0"', b'"3.1"'))
    assert text_digest(a, gold) != base


@pytest.mark.parametrize("bad", [math.nan, math.inf])
def test_non_finite_embeddings_are_error(bad):
    corpus = [TextDoc("uspto:a", "gears", "a"), TextDoc("uspto:b", "valves", "b"), TextDoc("uspto:c", "gears", "c")]
    gold = [GoldQuery("q0", "en", ("gears",)), GoldQuery("q1", "en", ("valves",)), GoldQuery("q2", "en", ("gears",))]
    vectors = {"a": [1.0, 0.0], "b": [0.0, 1.0], "c": [1.0, 0.0], "q0": [1.0, 0.0], "q1": [0.0, 1.0], "q2": [1.0, 0.0]}
    with pytest.raises(ValueError, match=r"1 query embeddings are not finite.*en:001"):
        _run(gold, corpus, vectors | {"q1": [bad, 0.0]})
    with pytest.raises(ValueError, match=r"2 document embeddings are not finite.*uspto:a.*uspto:c"):
        _run(gold, corpus, vectors | {"a": [0.0, bad], "c": [bad, bad]})


@pytest.mark.parametrize("bad", [math.nan, math.inf])
def test_non_finite_rerank_scores_are_error(bad):
    corpus = [TextDoc("uspto:a", "gears", "A"), TextDoc("uspto:b", "valves", "B")]
    vectors = {"A": _vec(0.9), "B": _vec(0.5), "q": [1.0, 0.0]}
    with pytest.raises(ValueError, match=r"1 rerank scores are not finite for query en:000"):
        _run([GoldQuery("q", "en", ("valves",))], corpus, vectors, rerank=lambda q, docs: np.array([0.5, bad]))


@pytest.mark.parametrize("name, existing, msg", [("Bad Name", False, "bad run name"),
                                                 ("x__uspto", True, "exists")])
def test_main_checks_name_before_building_models(tmp_path, monkeypatch, capsys, name, existing, msg):
    idx = make_index(tmp_path / "data", [("uspto", c, "train") for c in sorted(textgold.IPC_SUBCLASSES)])
    monkeypatch.setenv("CAD_DATA_ROOT", str(idx.root))

    def boom(*a, **k):
        raise AssertionError("model constructed")

    monkeypatch.setattr(textgold, "E5Embedder", boom)
    monkeypatch.setattr(textgold, "MsMarcoReranker", boom)
    runs = tmp_path / "runs"
    if existing:
        runs.mkdir()
        (runs / f"{name}.json").write_text("old", encoding="utf-8")
    assert textgold.main(["--name", name, "--rerank", "--runs-dir", str(runs)]) == 2
    assert msg in capsys.readouterr().err
    if existing:
        assert (runs / f"{name}.json").read_text(encoding="utf-8") == "old"


def test_text_digest_covers_corpus_text(tmp_path):
    idx = make_index(tmp_path, [("uspto", "F16C", "train"), ("uspto", "F16K", "test")])
    base = text_digest(idx)
    assert text_digest(idx) == base
    meta = idx.root / "meta" / "uspto.jsonl"
    meta.write_text(meta.read_text(encoding="utf-8").replace("abstract 1", "abstract one"), encoding="utf-8")
    assert text_digest(idx) != base
