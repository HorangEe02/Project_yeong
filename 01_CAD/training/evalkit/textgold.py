"""텍스트 채널 평가: 손으로 쓴 질의(한국어·영어)로 특허 제목·초록 검색을 잰다."""
import argparse
import datetime
import hashlib
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from cadset.manifest import ManifestIndex
from cadset.taxonomy import IPC_SUBCLASSES, category_for
from evalkit.baselines.e5_text import E5_MODEL, RERANK_MODEL, E5Embedder, MsMarcoReranker
from evalkit.metrics import bootstrap_ci, ndcg_at_k, precision_at_k, reciprocal_rank_at_k
from evalkit.runs import _NAME, RUNS_DIR, RunRecord, save_run, subset_digest, use_utf8_stdout

GOLD_PATH = Path(__file__).parent / "data" / "ground_truth_v6.json"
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


@dataclass(frozen=True)
class GoldQuery:
    query: str
    lang: str  # "ko" | "en"
    relevant_categories: tuple[str, ...]


@dataclass(frozen=True)
class TextDoc:
    doc_id: str  # "uspto:{특허 번호}"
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
        if any(w in low for c in cats for w in (c, *CATEGORY_NAME_WORDS[c])):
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
                  name: str, model: str, config: dict, notes: str, date: str,
                  digest: str) -> RunRecord:
    if not corpus:
        raise ValueError("corpus is empty")
    doc_cat = np.array([d.category for d in corpus])
    kept = [(n, g) for n, g in enumerate(gold) if np.isin(doc_cat, g.relevant_categories).any()]
    if not kept:
        raise ValueError("no query has a relevant document in the corpus")
    q_ids = [f"{g.lang}:{n:03d}" for n, g in kept]
    cos = (_unit(embed_queries([g.query for _, g in kept]), "query", q_ids)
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

    langs = np.array([g.lang for _, g in kept])
    summary: dict[str, list[float]] = {}
    for suffix, mask in (("", np.ones(len(kept), bool)), ("_ko", langs == "ko"), ("_en", langs == "en")):
        if mask.any():
            for metric, values in per.items():
                summary[metric + suffix] = list(bootstrap_ci(np.array(values)[mask]))
    return RunRecord(
        name=name, task="text", source="uspto", model=model,
        config={**config, "n_queries": len(gold), "skipped_queries": len(gold) - len(kept), "n_docs": len(corpus),
                "rerank": rerank is not None},
        subset_digest=digest, ids=ids, per_item=per, summary=summary, notes=notes, date=date,
    )


def text_digest(index: ManifestIndex, gold_path: Path = GOLD_PATH) -> str:
    rows = subset_digest(index.select(source="uspto", labeled=True))
    gold = hashlib.sha256(gold_path.read_bytes()).hexdigest()
    # 같은 특허 번호에 초록만 바뀌어도 다른 측정이다
    docs = json.dumps([[d.doc_id, d.text] for d in build_corpus(index)], ensure_ascii=False)
    corpus = hashlib.sha256(docs.encode("utf-8")).hexdigest()
    return hashlib.sha256(f"{rows}\n{gold}\n{corpus}".encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="텍스트 채널 평가(특허 제목·초록)")
    ap.add_argument("--name", required=True)
    ap.add_argument("--rerank", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--notes", default="")
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = ap.parse_args(argv)
    # 모델을 내려받고 말뭉치를 임베딩한 뒤에야 저장에서 막히지 않도록 미리 본다
    record = args.runs_dir / f"{args.name}.json"
    if not _NAME.fullmatch(args.name) or args.name.startswith("."):
        print(f"bad run name: {args.name!r}", file=sys.stderr)
        return 2
    if record.exists() and not args.overwrite:
        print(f"run record exists: {record} (--overwrite to replace)", file=sys.stderr)
        return 2
    index = ManifestIndex.load()
    corpus = build_corpus(index)
    if not corpus:
        # 모델을 만들기 전에 끝낸다: 보류 상태에서는 아무것도 내려받지 않는다
        print("보류: uspto 행이 없다. 특허를 모은 뒤 다시 돌린다")
        return 2
    gold = load_gold()
    emb = E5Embedder()
    run = evaluate_text(
        gold, corpus, emb.embed_queries, emb.embed_passages, rerank=MsMarcoReranker() if args.rerank else None,
        name=args.name, model=E5_MODEL + (" + " + RERANK_MODEL if args.rerank else ""),
        config={"gold": GOLD_PATH.name}, notes=args.notes, date=datetime.date.today().isoformat(),
        digest=text_digest(index),
    )
    save_run(run, args.runs_dir, overwrite=args.overwrite)
    (p, _, _), (nd, _, _), (rr, _, _) = (run.summary[m] for m in ("p_at_5", "ndcg_at_10", "rr_at_10"))
    print(f"{run.name}: uspto 텍스트 P@5 {p:.3f} nDCG@10 {nd:.3f} MRR@10 {rr:.3f} "
          f"(n={len(run.ids)}, 건너뜀 {run.config['skipped_queries']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
