"""텍스트 채널 평가: 손으로 쓴 질의(한국어·영어)로 특허 제목·초록 검색을 잰다."""
import argparse
import datetime
import hashlib
import importlib.util
import json
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from cadset.manifest import ManifestIndex
from cadset.taxonomy import IPC_SUBCLASSES, category_for
from evalkit.metrics import bootstrap_ci, ndcg_at_k, paired_bootstrap_diff, precision_at_k, reciprocal_rank_at_k
from evalkit.runs import (_NAME, RUNS_DIR, RunRecord, compare_runs, load_run, save_run, subset_digest,
                          use_utf8_stdout)
from evalkit.text_models import EMBEDDERS, MAX_TOKENS, RERANKERS, describe, make_embedder, make_reranker

GOLD_PATH = Path(__file__).parent / "data" / "ground_truth_v6.json"
TEXT_SOURCES: tuple[str, ...] = ("uspto", "hupd")
APP_KO_EN = Path(__file__).resolve().parents[2] / "app" / "core" / "ko_en_dict.py"
TEXT_CATEGORIES: frozenset[str] = frozenset(category_for("uspto", c) for c in IPC_SUBCLASSES)
CATEGORY_NAME_WORDS: dict[str, tuple[str, ...]] = {
    "wheels": ("wheel", "휠", "바퀴"),
    "tires": ("tire", "tyre", "타이어"),
    "vehicle_coupling": ("coupling", "hitch", "히치", "견인"),
    "suspension": ("suspension", "서스펜션", "현가"),
    "powertrain": ("powertrain", "drivetrain", "파워트레인", "구동계"),
    "vehicle_accessories": ("accessory", "accessories", "액세서리", "부속"),
    "brakes": ("brake", "브레이크", "제동"),
    "fasteners": ("fastener", "bolt", "screw", "체결", "볼트", "나사"),
    "bearings": ("bearing", "베어링"),
    "clutches_couplings": ("clutch", "coupling", "클러치", "커플링"),
    "gears": ("gear", "기어", "톱니"),
    "pistons": ("piston", "피스톤"),
    "valves": ("valve", "밸브"),
    "pipes": ("pipe", "hose", "파이프", "배관", "호스"),
}
RERANK_CANDIDATES = 30
RERANK_WEIGHT = 0.7
_HANGUL = re.compile("[가-힣ㄱ-ㅎㅏ-ㅣ]")


def _has_name_word(low: str, cats) -> bool:
    return any(w in low for c in cats for w in (c, *CATEGORY_NAME_WORDS[c]))


@dataclass(frozen=True)
class GoldQuery:
    query: str
    lang: str  # "ko" | "en"
    relevant_categories: tuple[str, ...]


@dataclass(frozen=True)
class TextDoc:
    doc_id: str  # "uspto:{특허 번호}" 또는 "hupd:{출원 번호}"
    category: str
    text: str  # 제목 + "\n" + 초록


def load_gold(path: Path = GOLD_PATH) -> list[GoldQuery]:
    data = json.loads(path.read_text(encoding="utf-8"))
    problems: dict[str, list[str]] = {k: [] for k in (
        "version", "bad field", "unknown category", "short or wrong language", "name word", "duplicate", "too few")}
    if data.get("version") != "3.0":
        problems["version"].append(repr(data.get("version")))
    gold: list[GoldQuery] = []
    seen: set[str] = set()
    for n, q in enumerate(data.get("queries", [])):
        text, lang, cats = q.get("query"), q.get("lang"), q.get("relevant_categories")
        where = f"#{n} {text!r}"
        if (q.get("type") != "text" or q.get("relevant_file_patterns") != [] or lang not in ("ko", "en")
                or not isinstance(text, str) or not isinstance(cats, list) or not cats):
            problems["bad field"].append(where)
            continue
        if any(c not in TEXT_CATEGORIES for c in cats):
            problems["unknown category"].append(where)
            continue
        hangul = bool(_HANGUL.search(text))
        if (lang == "ko" and (not hangul or len(text.strip()) < 8)) or (lang == "en" and (hangul or len(text.split()) < 4)):
            problems["short or wrong language"].append(where)
        low = text.lower()
        if _has_name_word(low, cats):
            problems["name word"].append(where)
        key = " ".join(low.split())
        if key in seen:
            problems["duplicate"].append(where)
        seen.add(key)
        gold.append(GoldQuery(text, lang, tuple(cats)))
    for lang in ("ko", "en"):
        qs = [g for g in gold if g.lang == lang]
        counts = Counter(c for g in qs for c in g.relevant_categories)
        if len(qs) < 40:
            problems["too few"].append(f"{lang}: {len(qs)} queries")
        thin = sorted(c for c in TEXT_CATEGORIES if counts[c] < 3)
        if thin:
            problems["too few"].append(f"{lang}: under 3 queries for {thin}")
    found = {k: v for k, v in problems.items() if v}
    if found:
        raise ValueError(f"{path.name}: invalid gold: " + "; ".join(
            f"{k} {len(v)} (e.g. {v[:5]})" for k, v in found.items()))
    return gold


def build_corpus(index: ManifestIndex) -> list[TextDoc]:
    rows = index.select(source="uspto", labeled=True)
    if not rows:
        return []
    cats: dict[str, set[str]] = {}
    for r in rows:
        cats.setdefault(r.group, set()).add(r.category)
    mixed = sorted(g for g, c in cats.items() if len(c) > 1)
    if mixed:
        raise ValueError(f"{len(mixed)} patents have rows of different categories, first: {mixed[:5]}")
    path = index.root / "meta" / "uspto.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    meta = {m["patent_no"]: m for m in map(json.loads, filter(str.strip, lines))}
    missing = sorted(cats.keys() - meta.keys())
    if missing:
        raise ValueError(f"{len(missing)} patents have no line in meta/uspto.jsonl, first: {missing[:5]}")
    docs = [TextDoc(f"uspto:{g}", next(iter(c)), meta[g]["title"] + "\n" + meta[g]["abstract"])
            for g, c in cats.items()]
    return sorted(docs, key=lambda d: d.doc_id)


def load_meta_corpus(root: Path, source: str) -> list[TextDoc]:
    path = root / "meta" / f"{source}.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    docs: list[TextDoc] = []
    unknown: list[str] = []
    for r in rows:
        try:
            docs.append(TextDoc(r["doc_id"], category_for("uspto", r["ipc"][:4]), r["title"] + "\n" + r["abstract"]))
        except KeyError:
            unknown.append(f"{r['doc_id']} ({r['ipc'][:4]})")
    if unknown:
        raise ValueError(f"{len(unknown)} documents have an unknown IPC subclass in {path.name}, first: {unknown[:5]}")
    counts = Counter(d.doc_id for d in docs)
    dup = sorted(i for i, n in counts.items() if n > 1)
    if dup:
        raise ValueError(f"{len(dup)} duplicate doc_id in {path.name}, first: {dup[:5]}")
    return sorted(docs, key=lambda d: d.doc_id)


def corpus_for(source: str, index: ManifestIndex) -> list[TextDoc]:
    if source not in TEXT_SOURCES:
        raise ValueError(f"unknown text source {source!r}, expected one of {list(TEXT_SOURCES)}")
    return build_corpus(index) if source == "uspto" else load_meta_corpus(index.root, source)


def load_app_expander() -> Callable[[str], str]:
    from loguru import logger

    logger.disable("app_ko_en_dict")
    spec = importlib.util.spec_from_file_location("app_ko_en_dict", APP_KO_EN)
    module = importlib.util.module_from_spec(spec)
    # 앱 폴더에 __pycache__를 남기지 않는다
    old, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = old
    return module.expand_query


def name_word_hits(gold: list[GoldQuery], expand: Callable[[str], str]) -> int:
    """확장한 뒤에야 자기 카테고리의 이름 단어가 생긴 질의의 수."""
    return sum(not _has_name_word(g.query.lower(), g.relevant_categories)
               and _has_name_word(expand(g.query).lower(), g.relevant_categories) for g in gold)


def _unit(m: np.ndarray, kind: str, ids: list[str]) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    bad = [i for i, ok in zip(ids, np.isfinite(m).all(axis=1)) if not ok]
    if bad:
        raise ValueError(f"{len(bad)} {kind} embeddings are not finite, first: {bad[:5]}")
    norm = np.linalg.norm(m, axis=1, keepdims=True)
    if (norm == 0).any():
        raise ValueError("zero vector in embeddings")
    return m / norm


def evaluate_text(gold: list[GoldQuery], corpus: list[TextDoc],
                  embed_queries: Callable[[list[str]], np.ndarray],
                  embed_passages: Callable[[list[str]], np.ndarray], *,
                  rerank: Callable[[str, list[str]], np.ndarray] | None = None,
                  expand: Callable[[str], str] | None = None, source: str = "uspto",
                  name: str, model: str, config: dict, notes: str, date: str,
                  digest: str) -> RunRecord:
    if not corpus:
        raise ValueError("corpus is empty")
    doc_cat = np.array([d.category for d in corpus])
    kept = [(n, g) for n, g in enumerate(gold) if np.isin(doc_cat, g.relevant_categories).any()]
    if not kept:
        raise ValueError("no query has a relevant document in the corpus")
    q_ids = [f"{g.lang}:{n:03d}" for n, g in kept]
    cos = (_unit(embed_queries([expand(g.query) if expand else g.query for _, g in kept]), "query", q_ids)
           @ _unit(embed_passages([d.text for d in corpus]), "document", [d.doc_id for d in corpus]).T)

    ids: list[str] = []
    per: dict[str, list[float]] = {"p_at_5": [], "ndcg_at_10": [], "rr_at_10": []}
    for (n, g), qid, s in zip(kept, q_ids, cos):
        order = np.argsort(-s, kind="stable")
        if rerank is not None:
            top = order[:RERANK_CANDIDATES]
            r = np.asarray(rerank(g.query, [corpus[i].text for i in top]), dtype=np.float64)
            if not np.isfinite(r).all():
                raise ValueError(f"{int((~np.isfinite(r)).sum())} rerank scores are not finite for query {qid}")
            blended = RERANK_WEIGHT * r + (1 - RERANK_WEIGHT) * s[top].astype(np.float64)
            order = np.concatenate([top[np.argsort(-blended, kind="stable")], order[RERANK_CANDIDATES:]])
        is_rel = np.isin(doc_cat, g.relevant_categories)
        rel = is_rel[order].astype(float)
        ids.append(qid)
        per["p_at_5"].append(precision_at_k(rel, 5))
        per["ndcg_at_10"].append(ndcg_at_k(rel, int(is_rel.sum()), 10))
        per["rr_at_10"].append(reciprocal_rank_at_k(rel, 10))

    by_cat: dict[str, dict[str, list[float]]] = {}
    for (_, g), v in zip(kept, per["ndcg_at_10"]):
        for c in g.relevant_categories:
            by_cat.setdefault(c, {}).setdefault(g.lang, []).append(v)
    by_category = {c: {lang: float(np.mean(vs)) for lang, vs in sorted(by_cat[c].items())} for c in sorted(by_cat)}

    langs = np.array([g.lang for _, g in kept])
    summary: dict[str, list[float]] = {}
    for suffix, mask in (("", np.ones(len(kept), bool)), ("_ko", langs == "ko"), ("_en", langs == "en")):
        if mask.any():
            for metric, values in per.items():
                summary[metric + suffix] = list(bootstrap_ci(np.array(values)[mask]))
    return RunRecord(
        name=name, task="text", source=source, model=model,
        config={**config, "n_queries": len(gold), "skipped_queries": len(gold) - len(kept), "n_docs": len(corpus),
                "rerank": rerank is not None, "expand": expand is not None, "by_category": by_category},
        subset_digest=digest, ids=ids, per_item=per, summary=summary, notes=notes, date=date,
    )


def text_digest(index: ManifestIndex, gold_path: Path = GOLD_PATH, source: str = "uspto") -> str:
    rows = subset_digest(index.select(source="uspto", labeled=True)) if source == "uspto" else ""
    gold = hashlib.sha256(gold_path.read_bytes()).hexdigest()
    # 같은 번호에 초록이나 카테고리만 바뀌어도 다른 측정이다
    docs = json.dumps([[d.doc_id, d.category, d.text] for d in corpus_for(source, index)], ensure_ascii=False)
    corpus = hashlib.sha256(docs.encode("utf-8")).hexdigest()
    return hashlib.sha256(f"{rows}\n{gold}\n{corpus}".encode("utf-8")).hexdigest()


def compare_text(a: RunRecord, b: RunRecord, metric: str = "ndcg_at_10") -> dict[str, list[float]]:
    out = {"all": list(compare_runs(a, b, metric))}
    for lang in ("ko", "en"):
        pick = [n for n, i in enumerate(a.ids) if i.startswith(lang + ":")]
        if pick:
            out[lang] = list(paired_bootstrap_diff(np.array(a.per_item[metric])[pick], np.array(b.per_item[metric])[pick]))
    return out


def verdict(cmp: dict[str, list[float]], margin: float = 0.02) -> dict[str, bool]:
    lows = [v[1] for k, v in cmp.items() if k in ("ko", "en")]
    non_inferior = all(lo > -margin for lo in lows)
    return {"non_inferior": non_inferior, "superior": non_inferior and any(lo > 0 for lo in lows)}


def _print_compare(runs_dir: Path, name_a: str, name_b: str, metric: str, margin: float) -> int:
    paths = [runs_dir / f"{n}.json" for n in (name_a, name_b)]
    for n, p in zip((name_a, name_b), paths):
        if not p.is_file():
            print(f"no run record named {n!r} in {runs_dir}", file=sys.stderr)
            return 2
    a, b = (load_run(p) for p in paths)
    try:
        cmp = compare_text(a, b, metric)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"{a.name} - {b.name} {metric}")
    for key in ("all", "ko", "en"):
        if key in cmp:
            d, lo, hi = cmp[key]
            print(f"{key}: {d:+.4f} [{lo:+.4f}, {hi:+.4f}]")
    v = verdict(cmp, margin)
    print(f"비열등(여유 {margin:.4f}): " + ("통과" if v["non_inferior"] else "통과 못 함"))
    print("우위: " + ("통과" if v["superior"] else "통과 못 함"))
    return 0


def _timed(seconds: dict[str, float], key: str, fn: Callable) -> Callable:
    def wrapped(*args):
        start = time.perf_counter()
        try:
            return fn(*args)
        finally:
            seconds[key] += time.perf_counter() - start
    return wrapped


def _sigmoid_twice(rerank: Callable[[str, list[str]], np.ndarray]) -> Callable[[str, list[str]], np.ndarray]:
    return lambda query, docs: 1 / (1 + np.exp(-np.asarray(rerank(query, docs), dtype=np.float64)))


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="텍스트 채널 평가(특허 제목·초록). 기록 모드(--name)와 비교 모드(--compare)")
    ap.add_argument("--name")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"), help="기록 이름 둘의 차이(A - B)와 언어별 판정")
    ap.add_argument("--source", choices=TEXT_SOURCES, help="기록 모드. 기본 uspto")
    ap.add_argument("--embedder", choices=sorted(EMBEDDERS), help="기록 모드. 기본 e5-small")
    ap.add_argument("--reranker", choices=sorted(RERANKERS), help="기록 모드")
    ap.add_argument("--expand-ko", action="store_true", help="기록 모드. 질의를 앱 사전으로 영어 용어를 더해 임베딩한다")
    ap.add_argument("--double-sigmoid", action="store_true", help="기록 모드. 리랭커 점수에 시그모이드를 한 번 더 건다(참고용)")
    ap.add_argument("--notes")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--metric", help="비교 모드. 기본 ndcg_at_10")
    ap.add_argument("--margin", type=float, help="비교 모드. 기본 0.02")
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = ap.parse_args(argv)
    if (args.name is None) == (args.compare is None):
        ap.error("--name과 --compare 중 하나만 고른다")
    record_only = [args.source, args.embedder, args.reranker, args.notes, args.expand_ko or None,
                   args.double_sigmoid or None, args.overwrite or None]
    compare_only = [args.metric, args.margin]
    if args.compare:
        if any(v is not None for v in record_only):
            ap.error("--compare에는 기록 모드 인자(--source, --embedder, --reranker, --expand-ko, --double-sigmoid, "
                     "--notes, --overwrite)를 쓸 수 없다")
        return _print_compare(args.runs_dir, *args.compare, args.metric or "ndcg_at_10",
                              0.02 if args.margin is None else args.margin)
    if any(v is not None for v in compare_only):
        ap.error("--name에는 비교 모드 인자(--metric, --margin)를 쓸 수 없다")
    if args.double_sigmoid and not args.reranker:
        ap.error("--double-sigmoid는 --reranker가 있어야 한다")
    source, embedder, notes = args.source or "uspto", args.embedder or "e5-small", args.notes or ""
    # 모델을 내려받고 말뭉치를 임베딩한 뒤에야 저장에서 막히지 않도록 미리 본다
    record = args.runs_dir / f"{args.name}.json"
    if not _NAME.fullmatch(args.name) or args.name.startswith("."):
        print(f"bad run name: {args.name!r}", file=sys.stderr)
        return 2
    if record.exists() and not args.overwrite:
        print(f"run record exists: {record} (--overwrite to replace)", file=sys.stderr)
        return 2
    index = ManifestIndex.load()
    corpus = corpus_for(source, index)
    if not corpus:
        # 모델을 만들기 전에 끝낸다: 보류 상태에서는 아무것도 내려받지 않는다
        print("보류: uspto 행이 없다. 특허를 모은 뒤 다시 돌린다" if source == "uspto" else
              f"보류: meta/{source}.jsonl이 없다. python -m cadset.sources.hupd --fetch --extract 뒤에 다시 돌린다")
        return 2
    gold = load_gold()
    emb = make_embedder(embedder)
    rerank = make_reranker(args.reranker) if args.reranker else None
    if rerank is not None and args.double_sigmoid:
        rerank = _sigmoid_twice(rerank)
    expand = load_app_expander() if args.expand_ko else None
    seconds = {"passages": 0.0, "queries": 0.0, "rerank": 0.0}
    config = {"gold": GOLD_PATH.name, "embedder": embedder, "reranker": args.reranker,
              "double_sigmoid": args.double_sigmoid, "max_tokens": MAX_TOKENS, "embedder_info": emb.info,
              "docs_by_category": dict(sorted(Counter(d.category for d in corpus).items()))}
    if expand is not None:
        config["expand_sha256"] = hashlib.sha256(APP_KO_EN.read_bytes()).hexdigest()
        config["expand_name_word_hits"] = name_word_hits(gold, expand)
        config["expand_changed"] = {lang: sum(expand(g.query) != g.query for g in gold if g.lang == lang)
                                    for lang in ("ko", "en")}
    run = evaluate_text(
        gold, corpus, _timed(seconds, "queries", emb.embed_queries), _timed(seconds, "passages", emb.embed_passages),
        rerank=_timed(seconds, "rerank", rerank) if rerank is not None else None, expand=expand, source=source,
        name=args.name, model=describe(embedder) + (" + " + describe(args.reranker) if args.reranker else ""),
        config=config, notes=notes, date=datetime.date.today().isoformat(), digest=text_digest(index, source=source),
    )
    run.config["seconds"] = {k: round(v, 3) for k, v in seconds.items()}
    save_run(run, args.runs_dir, overwrite=args.overwrite)
    (p, _, _), (nd, _, _), (rr, _, _) = (run.summary[m] for m in ("p_at_5", "ndcg_at_10", "rr_at_10"))
    by_lang = {lang: f"{run.summary['ndcg_at_10_' + lang][0]:.3f}" if "ndcg_at_10_" + lang in run.summary else "-"
               for lang in ("ko", "en")}
    print(f"{run.name}: {source} 텍스트 nDCG@10 {nd:.3f} (한 {by_lang['ko']} · 영 {by_lang['en']}) P@5 {p:.3f} "
          f"MRR@10 {rr:.3f} (n={len(run.ids)}, 건너뜀 {run.config['skipped_queries']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
