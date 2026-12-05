"""미리 뽑은 임베딩 위의 kNN 투표와 로지스틱 회귀 선형 헤드. 둘 다 evalkit.classification이 읽는 예측 파일을 낸다."""
import argparse
import hashlib
import json
import sys
import warnings
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from cadset.manifest import ManifestIndex
from evalkit.classification import pred_meta_path
from evalkit.retrieval import META_KEYS, Embeddings, labeled_units, load_embeddings
from evalkit.runs import subset_digest, use_utf8_stdout

C_GRID = (0.1, 1.0, 10.0, 100.0)
Preds = dict[str, list[tuple[str, float]]]  # path -> [(카테고리, 확률)] 최대 5개, 확률 내림차순


@dataclass(frozen=True)
class LinearHead:
    classes: list[str]  # 카테고리 이름, 사전순
    weight: np.ndarray  # (C, D) float32
    bias: np.ndarray  # (C,) float32
    meta: dict[str, str]  # META_KEYS + dim, c, val_top1, subset_digest. 값은 전부 문자열


def _test_split(rows, units):
    is_test = np.array([r.split == "test" for r in rows], dtype=bool)
    if not is_test.any():
        raise ValueError("no labeled test rows to predict")
    return [r for r, t in zip(rows, is_test) if t], units[is_test]


def knn_predict(index: ManifestIndex, source: str, emb: Embeddings, *, k: int = 10) -> Preds:
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")
    rows, units = labeled_units(index, source, emb)
    queries, q_units = _test_split(rows, units)
    is_pool = np.array([r.split in ("train", "val") for r in rows], dtype=bool)
    if not is_pool.any():
        raise ValueError("no labeled train/val rows to use as neighbours")
    pool_cat = [r.category for r, p in zip(rows, is_pool) if p]
    scores = q_units @ units[is_pool].T
    preds: Preds = {}
    for q, s in zip(queries, scores):
        near = np.argsort(-s, kind="stable")[:k]  # 동점은 path 순서(rows가 path 오름차순)
        cats = [pool_cat[i] for i in near]
        votes, first = Counter(cats), {}
        for rank, c in enumerate(cats):
            first.setdefault(c, rank)
        order = sorted(votes, key=lambda c: (-votes[c], first[c]))[:5]
        preds[q.path] = [(c, votes[c] / len(cats)) for c in order]
    return preds


def fit_linear_head(index: ManifestIndex, source: str, emb: Embeddings, *,
                    c_grid: tuple[float, ...] = C_GRID) -> LinearHead:
    if missing := [k for k in META_KEYS if k not in emb.meta]:
        raise ValueError(f"embeddings meta lacks {missing}; the head must record which embeddings it was fitted on")
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression

    rows, units = labeled_units(index, source, emb)
    split = np.array([r.split for r in rows])
    cats = np.array([r.category for r in rows])
    train, val = split == "train", split == "val"
    if not val.any():
        raise ValueError("no labeled val rows to choose C on")
    if len(set(cats[train])) < 2:
        raise ValueError("train rows need at least 2 categories")

    best = None  # (val Top-1, -C, model): 같으면 작은 C
    for c in c_grid:
        with warnings.catch_warnings():
            warnings.simplefilter("error", ConvergenceWarning)
            try:
                model = LogisticRegression(C=c, max_iter=2000).fit(units[train], cats[train])
            except ConvergenceWarning:
                raise ValueError(f"logistic regression did not converge at C={c}") from None
        top1 = float((model.predict(units[val]) == cats[val]).mean())
        if best is None or (top1, -c) > best[:2]:
            best = (top1, -c, model)
    top1, neg_c, model = best
    w, b = model.coef_, model.intercept_
    if len(model.classes_) == 2:  # coef_가 한 행: 뒤 클래스의 로짓이므로 앞 클래스를 0으로 둬도 softmax가 같다
        w, b = np.vstack([np.zeros_like(w), w]), np.concatenate([[0.0], b])
    meta = {k: emb.meta[k] for k in META_KEYS if k in emb.meta}
    meta |= {"dim": str(units.shape[1]), "c": str(float(-neg_c)), "val_top1": str(top1),
             "subset_digest": subset_digest(rows)}
    return LinearHead([str(c) for c in model.classes_], w.astype(np.float32), b.astype(np.float32), meta)


def head_predict(head: LinearHead, index: ManifestIndex, source: str, emb: Embeddings) -> Preds:
    if emb.emb.shape[1] != head.weight.shape[1]:
        raise ValueError(f"dimension mismatch: head {head.weight.shape[1]}, embeddings {emb.emb.shape[1]}")
    for k in META_KEYS:
        if head.meta.get(k) != emb.meta.get(k):
            raise ValueError(f"{k} mismatch: head {head.meta.get(k)!r}, embeddings {emb.meta.get(k)!r}")
    rows, units = labeled_units(index, source, emb)
    queries, q_units = _test_split(rows, units)
    z = q_units.astype(np.float64) @ head.weight.astype(np.float64).T + head.bias.astype(np.float64)
    p = np.exp(z - z.max(axis=1, keepdims=True))
    p /= p.sum(axis=1, keepdims=True)
    return {q.path: [(head.classes[j], float(row[j])) for j in np.argsort(-row, kind="stable")[:5]]
            for q, row in zip(queries, p)}


def save_head(head: LinearHead, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:  # 경로 문자열이면 np.savez가 .npz를 덧붙일 수 있다
        np.savez(f, classes=np.array(head.classes, dtype=str), weight=np.asarray(head.weight, dtype=np.float32),
                 bias=np.asarray(head.bias, dtype=np.float32), meta=json.dumps(head.meta, ensure_ascii=False))


def load_head(path: Path) -> LinearHead:
    with np.load(path, allow_pickle=False) as z:
        return LinearHead([str(c) for c in z["classes"]], z["weight"], z["bias"], json.loads(str(z["meta"])))


def write_predictions(preds: Preds, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for p in sorted(preds):
            f.write(json.dumps({"path": p, "top": [[c, q] for c, q in preds[p]]}, ensure_ascii=False) + "\n")


def _write_pred_meta(path: Path, emb_path: Path, e: Embeddings, method: str, **extra: str) -> None:
    meta = {"embeddings": emb_path.name, "method": method, **{k: e.meta[k] for k in META_KEYS if k in e.meta}, **extra}
    path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="임베딩 위 kNN·선형 헤드 분류")
    ap.add_argument("--method", choices=("knn", "linear"), required=True)
    ap.add_argument("--emb", type=Path, required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--pred-out", type=Path, required=True)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--head-out", type=Path)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    if args.method == "linear" and args.head_out is None:
        ap.error("--method linear needs --head-out")
    meta_out = pred_meta_path(args.pred_out)
    outs = [args.pred_out, meta_out] + ([args.head_out] if args.method == "linear" else [])
    for o in outs:
        if o.exists() and not args.overwrite:
            print(f"{o}: 이미 있음 (--overwrite로 덮어쓴다)", file=sys.stderr)
            return 1
    index, e = ManifestIndex.load(), load_embeddings(args.emb)
    if args.method == "knn":
        preds = knn_predict(index, args.source, e, k=args.k)
        write_predictions(preds, args.pred_out)
        _write_pred_meta(meta_out, args.emb, e, "knn", k=str(args.k))
        print(f"{len(preds)}행 -> {args.pred_out.name} (k={args.k})")
        return 0
    head = fit_linear_head(index, args.source, e)
    preds = head_predict(head, index, args.source, e)
    save_head(head, args.head_out)
    write_predictions(preds, args.pred_out)
    digest = hashlib.sha256(args.head_out.read_bytes()).hexdigest()
    _write_pred_meta(meta_out, args.emb, e, "linear", c=head.meta["c"], val_top1=head.meta["val_top1"],
                     head_sha256=digest)
    print(f"{len(preds)}행 -> {args.pred_out.name}\n"
          f"C {head.meta['c']} val Top-1 {float(head.meta['val_top1']):.3f} {args.head_out.name} sha256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
