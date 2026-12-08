"""빛바랜 사진 도면 측정 실행기와 채택 판정.

    python -m evalkit.scan_runs --step {build,clean,ocr,recipe,vectorize,score,verdict,look} --out DIR ...

단계마다 <out> 아래에 결과 파일을 쓰고, 이미 있는 결과는 건너뛰어 끊겨도 이어서 돈다(--overwrite로 다시 쓴다).
규칙과 문턱은 계획의 "측정과 채택 규칙" 그대로이고 여기서 고치지 않는다. 앱 모듈은 01_CAD/app을 sys.path에 넣어 읽는다.
"""
import argparse
import datetime
import functools
import hashlib
import json
import os
import sys
import time
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from cadset.manifest import ManifestIndex, ManifestRow
from cadset.paths import data_root
from evalkit.metrics import bootstrap_ci
from evalkit.runs import RUNS_DIR, RunRecord, compare_runs, load_run, save_run, subset_digest, use_utf8_stdout
from evalkit.scanbench import LEVELS, gt_line_render, gt_tokens, line_scores, make_photo, select_sheets, to_gt_frame

from core.scan_cleanup import RECIPES, clean_photo, load_photo, model_input, pad_box  # noqa: E402
from core.scan_verify import binarize, diff_image, line_overlap, number_tokens, svg_texts  # noqa: E402
from core.svg_sanitize import sanitize_svg  # noqa: E402
from core.vectorizer_client import render_svg, run_vectorizer  # noqa: E402

PROTOCOL = "scanbench-v1"
JUDGED_LEVELS = ("mild", "medium", "strong")
MODEL_SIZE = 2048  # model_input과 워커가 그리는 그림의 정사각 변
LOOK_LONG_SIDE = 2400
FALLBACK_VECTORIZER = "baidu/Unlimited-SVG@unknown"
_APP = Path(__file__).resolve().parents[2] / "app"
_VECTOR_METRICS = ("m1", "m2", "ok", "line_recall", "line_precision", "raw_line_recall", "raw_line_precision",
                   "vs_clean_recall", "vs_clean_precision")


class ScanRunError(Exception):
    """사용법·상태 오류(단계 순서, 없는 입력, 다른 세트 …). main이 메시지를 찍고 1을 돌려준다."""


# ---------------------------------------------------------------- 순수 함수: 규칙 표 그대로

def time_plan(ocr_s: float, vec_s: float, families: int = 13, budget_s: float = 4 * 3600) -> int | None:
    """사진 수 × (2 × OCR + 벡터화)가 예산 안에 드는 가장 큰 유형당 장 수(3, 2 차례). 둘 다 넘으면 None."""
    for per_family in (3, 2):
        if families * per_family * len(JUDGED_LEVELS) * (2 * ocr_s + vec_s) <= budget_s:
            return per_family
    return None


def choose_recipe(m1_gray: float, m1_binary: float) -> str:
    return "binary" if round(m1_binary - m1_gray, 9) >= 0.01 else "gray"  # 9자리 반올림: 0.82 - 0.81이 0.00999…로 나오지 않게


def score_tokens(gt: Counter, got: Counter) -> dict[str, float]:
    """M1(정답 토큰 재현율)과 M2(지어낸 비율). 값이 없으면 0.0."""
    total_gt, total_got = sum(gt.values()), sum(got.values())
    hit = sum((gt & got).values())
    return {"m1": hit / total_gt if total_gt else 0.0, "m2": (total_got - hit) / total_got if total_got else 0.0}


def verdict(m: dict) -> dict:
    """m[level][cond][metric]. C1은 세 단계 모두, V1~V3은 약·중만 본다(강은 적기만 한다)."""
    c1 = {lv: m[lv]["clean"]["m1"] >= m[lv]["photo"]["m1"] for lv in JUDGED_LEVELS}
    result = {"C1": {"pass": all(c1.values()), "levels": c1}}
    if not all("vector" in m[lv] for lv in ("mild", "medium")):
        return {**result, "V1": None, "V2": None, "V3": None, "vector_selectable": False}
    rules = {
        "V1": lambda c, v: v["m2"] <= 0.02,
        "V2": lambda c, v: round(v["m1"] - c["m1"], 9) >= -0.02,
        "V3": lambda c, v: v["line_precision"] >= 0.95 and v["line_recall"] >= 0.90,
    }
    for name, holds in rules.items():
        levels = {lv: holds(m[lv]["clean"], m[lv]["vector"]) for lv in ("mild", "medium")}
        result[name] = {"pass": all(levels.values()), "levels": levels}
    result["vector_selectable"] = all(result[name]["pass"] for name in rules)
    return result


# ---------------------------------------------------------------- 경로와 파일

def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _need(path: Path, step: str) -> Path:
    if not path.exists():
        raise ScanRunError(f"{path} 이(가) 없다. {step} 단계를 먼저 돌린다")
    return path


def _read_json(path: Path, step: str):
    return json.loads(_need(path, step).read_text(encoding="utf-8"))


def _photo_path(out: Path, level: str, i: str) -> Path:
    return out / "photos" / level / f"{i}.jpg"


def _clean_png(out: Path, recipe: str, level: str, i: str) -> Path:
    return out / "clean" / recipe / level / f"{i}.png"


def _clean_json(out: Path, recipe: str, level: str, i: str) -> Path:
    return _clean_png(out, recipe, level, i).with_suffix(".json")


def _ocr_json(out: Path, cond: str, level: str, i: str) -> Path:
    return out / "ocr" / cond / level / f"{i}.json"


def _vector_dir(out: Path, level: str, i: str) -> Path:
    return out / "vector" / level / i


def _gray(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("L"))


def _square(path: Path) -> np.ndarray:
    """model_input 틀(2048 정사각)의 회색 그림. 크기가 다르면 pad_box가 맞지 않으므로 거절한다."""
    img = _gray(_need(path, "vectorize"))
    if img.shape != (MODEL_SIZE, MODEL_SIZE):
        raise ScanRunError(f"{path}: {MODEL_SIZE}x{MODEL_SIZE}가 아니다 {img.shape[::-1]}")
    return img


def _inside(img: np.ndarray, clean_wh: tuple[int, int]) -> np.ndarray:
    """model_input 틀에서 채운 띠를 뺀, 그림이 놓인 안쪽."""
    x0, y0, w2, h2 = pad_box(*clean_wh, img.shape[0])
    return img[y0:y0 + h2, x0:x0 + w2]


def _num(x) -> float:
    return 0.0 if x is None else float(x)


# ---------------------------------------------------------------- 세트

def _out(args) -> Path:
    return args.out if args.out is not None else data_root() / "derived" / "scanbench"


def _load_set(out: Path) -> tuple[dict, list[ManifestRow]]:
    spec = _read_json(out / "set.json", "build")
    return spec, [ManifestRow(**s) for s in spec["sheets"]]


def _levels(args, spec: dict) -> list[str]:
    wanted = args.levels or spec["levels"]
    extra = [lv for lv in wanted if lv not in spec["levels"]]
    if extra:
        raise ScanRunError(f"세트에 없는 단계: {extra} (세트는 {spec['levels']})")
    return wanted


def _work_rows(args, rows: list[ManifestRow]) -> list[ManifestRow]:
    return rows[:args.limit] if args.limit else rows


def _recipes(args) -> list[str]:
    return [args.recipe] if args.recipe else list(RECIPES)


def _one_recipe(args) -> str:
    if not args.recipe:
        raise ScanRunError(f"--step {args.step}에는 --recipe가 필요하다")
    return args.recipe


def _truth(out: Path, root: Path, row: ManifestRow) -> tuple[Counter, np.ndarray, np.ndarray]:
    """(정답 토큰, 정답 전체 잉크, 글자 뺀 정답 잉크). 잉크는 정답 틀 크기의 불리언 그림."""
    tokens = Counter(_read_json(out / "gt" / f"{row.source_id}.json", "build")["tokens"])
    full = _gray(root / row.path) < 128
    lines = _gray(out / "gt" / f"{row.source_id}_lines.png") < 128
    return tokens, full, lines


def _step_build(args) -> None:
    out = _out(args)
    levels = args.levels or list(JUDGED_LEVELS)
    bad = [lv for lv in levels if lv not in LEVELS]
    if bad:
        raise ScanRunError(f"알 수 없는 단계: {bad}")
    want = {"split": args.split, "per_family": args.per_family, "levels": levels, "seed": 0}
    set_path = out / "set.json"
    if set_path.exists() and not args.overwrite:
        have = json.loads(set_path.read_text(encoding="utf-8"))
        if {k: have.get(k) for k in want} != want:
            raise ScanRunError(f"{set_path}의 세트가 이번 인자와 다르다: 있는 것 {({k: have.get(k) for k in want})}, "
                               f"이번 것 {want}. 다시 만들려면 --overwrite")
        print(f"build: {set_path} 이(가) 이미 있어 건너뛴다")
        return
    root = data_root()
    pool = ManifestIndex.load(root).select(source="synth", split=args.split)
    # select_sheets는 test 행만 고르므로 고를 분할의 행을 test로 바꿔 부르고, 고른 행은 원래 행으로 되돌린다
    original = {r.path: r for r in pool}
    rows = [original[r.path] for r in select_sheets([replace(r, split="test") for r in pool], args.per_family)]
    if not rows:
        raise ScanRunError(f"{args.split} 분할에 고를 synth 행이 없다")
    corners: dict[str, dict] = {lv: {} for lv in levels}
    for row in rows:
        i, dxf = row.source_id, root / row.dxf_path
        with Image.open(root / row.path) as sheet:
            for lv in levels:
                photo, corners[lv][i] = make_photo(sheet, lv, i, seed=0)
                dest = _photo_path(out, lv, i)
                dest.parent.mkdir(parents=True, exist_ok=True)
                photo.save(dest, "JPEG", quality=95, subsampling=0)  # 이미 JPEG을 거친 그림이라 다시 저장해도 거의 그대로다
            lines = out / "gt" / f"{i}_lines.png"
            lines.parent.mkdir(parents=True, exist_ok=True)
            gt_line_render(dxf, lines, max(sheet.size))
            with Image.open(lines) as g:
                if g.size != sheet.size:
                    raise ScanRunError(f"{i}: 글자 뺀 정답 {g.size}이(가) 도면 그림 {sheet.size}과 다르다")
        _write_json(out / "gt" / f"{i}.json", {"tokens": dict(gt_tokens(dxf))})
        print(f"build: {i}", flush=True)
    _write_json(set_path, {"protocol": PROTOCOL, **want, "level_table": {lv: LEVELS[lv] for lv in levels},
                           "sheets": [asdict(r) for r in rows], "corners": corners})


# ---------------------------------------------------------------- clean, ocr, recipe

def _step_clean(args) -> None:
    out = _out(args)
    spec, rows = _load_set(out)
    for recipe in _recipes(args):
        for lv in _levels(args, spec):
            for row in _work_rows(args, rows):
                i = row.source_id
                done = _clean_json(out, recipe, lv, i)
                if done.exists() and not args.overwrite:
                    continue
                t0 = time.perf_counter()
                res = clean_photo(load_photo(_need(_photo_path(out, lv, i), "build")), recipe=recipe)
                seconds = time.perf_counter() - t0
                png = _clean_png(out, recipe, lv, i)
                png.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(res.image).save(png)
                _write_json(done, {"corners": res.corners, "paper_found": res.paper_found, "quality": res.quality,
                                   "seconds": round(seconds, 3)})
                print(f"clean {recipe} {lv}/{i}", flush=True)


@functools.lru_cache(maxsize=1)
def _engine():
    from core.ocr import DrawingOCR  # 무거우므로 OCR을 정말 돌릴 때만 불러온다
    return DrawingOCR(fast_mode=True)


def _ocr_text(path: Path) -> str:
    return _engine().extract(path).full_text


def _ocr_into(out: Path, cond: str, level: str, i: str, src: Path, redo: bool) -> None:
    dest = _ocr_json(out, cond, level, i)
    if dest.exists() and not redo:
        return
    t0 = time.perf_counter()
    text = _ocr_text(src)
    _write_json(dest, {"full_text": text, "image_sha256": _sha256(src), "seconds": round(time.perf_counter() - t0, 3)})
    print(f"ocr {cond} {level}/{i}", flush=True)


def _got_tokens(out: Path, cond: str, level: str, i: str, image: Path) -> Counter:
    """OCR이 지금 그 자리의 image를 읽은 것일 때만 토큰을 돌려준다(그림만 다시 만들고 OCR을 빼먹으면 멈춘다)."""
    path = _ocr_json(out, cond, level, i)
    got = _read_json(path, "ocr")
    if got.get("image_sha256") != _sha256(image):
        redo = "vectorize --overwrite" if cond == "vector" else "ocr --overwrite"
        raise ScanRunError(f"{path}: OCR 결과가 지금의 {image.name}을(를) 읽은 것이 아니다. 다시 돌린다: --step {redo}")
    return number_tokens(got["full_text"])


def _step_ocr(args) -> None:
    out = _out(args)
    spec, rows = _load_set(out)
    sources = {"photo": lambda lv, i: _photo_path(out, lv, i)}
    sources.update({f"clean-{r}": (lambda lv, i, r=r: _clean_png(out, r, lv, i)) for r in _recipes(args)})
    for cond, src in sources.items():
        for lv in _levels(args, spec):
            for row in _work_rows(args, rows):
                i = row.source_id
                _ocr_into(out, cond, lv, i, _need(src(lv, i), "build" if cond == "photo" else "clean"), args.overwrite)


def _step_recipe(args) -> None:
    out = _out(args)
    spec, rows = _load_set(out)
    if spec["split"] != "val":
        raise ScanRunError(f"recipe 단계는 val 세트에서만 돈다(이 세트는 {spec['split']}). 정리 조합은 판정 세트로 고르지 않는다")
    levels = [lv for lv in _levels(args, spec) if lv != "none"]
    if not levels:
        raise ScanRunError("none을 뺀 단계가 없어 조합을 고를 수 없다")
    path = out / "recipe.json"
    if path.exists() and not args.overwrite:
        print(f"recipe: {path} 이(가) 이미 있어 건너뛴다")
        return
    gt = {r.source_id: Counter(_read_json(out / "gt" / f"{r.source_id}.json", "build")["tokens"]) for r in rows}
    m1 = {r: float(np.mean([score_tokens(gt[row.source_id], _got_tokens(
        out, f"clean-{r}", lv, row.source_id, _need(_clean_png(out, r, lv, row.source_id), "clean")))["m1"]
                            for lv in levels for row in rows])) for r in RECIPES}
    recipe = choose_recipe(m1["gray"], m1["binary"])
    _write_json(path, {"recipe": recipe, "m1_gray": m1["gray"], "m1_binary": m1["binary"], "n": len(levels) * len(rows)})
    print(f"recipe: {recipe} (gray {m1['gray']:.4f}, binary {m1['binary']:.4f})")


# ---------------------------------------------------------------- vectorize

def _render(cmd: list[str], svg: Path, png: Path) -> bool:
    return render_svg(cmd, svg, png, size=MODEL_SIZE)


def _finished(vdir: Path) -> dict | None:
    """마무리된 장의 result.json, 아니면 None."""
    try:
        result = json.loads((vdir / "result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):  # 없거나, 워커가 쓰다 끊긴 result.json
        return None
    return result if result.get("finished") is True else None


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _check_source(result: dict, recipe: str, clean_png: Path, where: str) -> None:
    """벡터본이 이번 --recipe의 지금 정리본으로 만든 것이 아니면 멈춘다(다른 틀로 점수를 내지 않게)."""
    if result.get("recipe") != recipe or result.get("clean_sha256") != _sha256(clean_png):
        raise ScanRunError(f"{where}: 벡터본이 지금 --recipe {recipe}의 정리본으로 만든 것이 아니다(만든 조합: {result.get('recipe')}). "
                           f"다시 돌린다: --step vectorize --recipe {recipe} --overwrite")


def _vectorize_one(cmd: list[str], clean_png: Path, vdir: Path, vector_ocr: Path, recipe: str) -> dict:
    """한 장을 벡터화해 vdir에 두고 result.json을 마무리한다. 이 장의 어떤 실패도 ok False와 이유로 남기고 돌려준다."""
    vdir.mkdir(parents=True, exist_ok=True)
    for stale in (vdir / "vector.svg", vdir / "vector.png", vdir / "vector.raw.png", vector_ocr):
        stale.unlink(missing_ok=True)  # 지난 시도의 결과가 이번 것으로 읽히지 않게
    result: dict = {}
    try:
        with Image.open(clean_png) as im:
            model_input(np.asarray(im.convert("L"))).save(vdir / "model_input.png")
        result = run_vectorizer(cmd, vdir / "model_input.png", vdir)
        if result.get("ok") is True:
            svg = sanitize_svg((vdir / "vector.raw.svg").read_text(encoding="utf-8"))
            (vdir / "vector.svg").write_text(svg, encoding="utf-8")
            if not _render(cmd, vdir / "vector.svg", vdir / "vector.png"):
                raise ValueError("거른 SVG를 PNG로 그리지 못했다")
            try:
                _render(cmd, vdir / "vector.raw.svg", vdir / "vector.raw.png")
            except (ValueError, OSError):
                pass  # 거르기 전 것만 못 그린 것은 실패가 아니다. raw_line_*는 0.0이 된다
    except (ValueError, OSError) as e:  # SvgRejected와 경로 변환 오류는 ValueError
        result = {**result, "ok": False, "error": f"{type(e).__name__}: {e}"}
    # 마무리 표시(워커만 끝나고 끊긴 장을 다시 돌리게 한다)와, 어느 정리본으로 만들었는지(score·look이 같은 틀인지 확인한다)
    result = {**result, "finished": True, "recipe": recipe, "clean_sha256": _sha256(clean_png)}
    _write_json(vdir / "result.json", result)
    return result


def _worker_cmd(args) -> list[str]:
    try:
        cmd = json.loads(args.worker_cmd or "")
    except ValueError:
        cmd = None
    if not (isinstance(cmd, list) and cmd and all(isinstance(c, str) for c in cmd)):
        raise ScanRunError("--worker-cmd에 비어 있지 않은 JSON 문자열 목록이 필요하다")
    return cmd


def _step_vectorize(args) -> None:
    out = _out(args)
    spec, rows = _load_set(out)
    recipe, cmd = _one_recipe(args), _worker_cmd(args)
    for lv in _levels(args, spec):
        for row in _work_rows(args, rows):
            i, vdir = row.source_id, _vector_dir(out, lv, row.source_id)
            clean_png = _need(_clean_png(out, recipe, lv, i), "clean")
            done = _finished(vdir)
            if done and not args.overwrite:
                _check_source(done, recipe, clean_png, f"{lv}/{i}")
                continue
            result = _vectorize_one(cmd, clean_png, vdir, _ocr_json(out, "vector", lv, i), recipe)
            print(f"vectorize {lv}/{i}: {'ok' if result.get('ok') is True else 'FAIL ' + str(result.get('error'))}", flush=True)


# ---------------------------------------------------------------- score

def _gt_line_scores(img: np.ndarray, full: np.ndarray, lines: np.ndarray, auto, true, pad_from=None) -> tuple[float, float]:
    gt_size = (full.shape[1], full.shape[0])
    if pad_from:  # 모델 입력의 채운 띠는 잉크가 아니다. 모서리가 안쪽이면 띠가 정답 틀로 들어오므로 바깥을 흰색으로 둔다
        x0, y0, w2, h2 = pad_box(*pad_from, img.shape[0])
        inner = img[y0:y0 + h2, x0:x0 + w2]
        img = np.full_like(img, 255)
        img[y0:y0 + h2, x0:x0 + w2] = inner
    return line_scores(full, lines, binarize(to_gt_frame(img, auto, true, gt_size, pad_from)))


def _score_clean(out: Path, spec: dict, recipe: str, level: str, i: str, truth) -> dict[str, float]:
    tokens, full, lines = truth
    meta = _read_json(_clean_json(out, recipe, level, i), "clean")
    auto, true = meta["corners"], spec["corners"][level][i]
    recall, precision = _gt_line_scores(_gray(_need(_clean_png(out, recipe, level, i), "clean")), full, lines, auto, true)
    return {**score_tokens(tokens, _got_tokens(out, f"clean-{recipe}", level, i, _clean_png(out, recipe, level, i))),
            "line_recall": recall, "line_precision": precision,
            "corner_err": max(float(np.hypot(a[0] - t[0], a[1] - t[1])) for a, t in zip(auto, true)),
            "blur": float(meta["quality"]["blur"])}


def _score_vector(out: Path, spec: dict, recipe: str, level: str, i: str, truth) -> dict[str, float]:
    vdir = _vector_dir(out, level, i)
    if _read_json(vdir / "result.json", "vectorize").get("ok") is not True:
        return dict.fromkeys(_VECTOR_METRICS, 0.0)  # 실패한 장: M1과 선 수치는 0, ok는 0.0
    tokens, full, lines = truth
    texts = svg_texts(_need(vdir / "vector.svg", "vectorize").read_text(encoding="utf-8"))
    if texts:
        got = number_tokens(" ".join(texts))
    else:  # SVG에 <text>가 없을 때만 그린 그림을 OCR한다
        _ocr_into(out, "vector", level, i, _need(vdir / "vector.png", "vectorize"), redo=False)
        got = _got_tokens(out, "vector", level, i, vdir / "vector.png")
    meta = _read_json(_clean_json(out, recipe, level, i), "clean")
    auto, true = meta["corners"], spec["corners"][level][i]
    with Image.open(_clean_png(out, recipe, level, i)) as im:
        clean_wh = im.size
    vec = _square(vdir / "vector.png")
    recall, precision = _gt_line_scores(vec, full, lines, auto, true, pad_from=clean_wh)
    raw_png = vdir / "vector.raw.png"
    raw_recall, raw_precision = (_gt_line_scores(_square(raw_png), full, lines, auto, true, pad_from=clean_wh)
                                 if raw_png.exists() else (0.0, 0.0))
    # 앱이 쓸 대조: 채운 띠가 잉크로 세이지 않게 그림이 놓인 안쪽만 견준다
    vc_recall, vc_precision = line_overlap(binarize(_inside(_square(vdir / "model_input.png"), clean_wh)),
                                           binarize(_inside(vec, clean_wh)))
    return {**score_tokens(tokens, got), "ok": 1.0, "line_recall": recall, "line_precision": precision,
            "raw_line_recall": raw_recall, "raw_line_precision": raw_precision,
            "vs_clean_recall": _num(vc_recall), "vs_clean_precision": _num(vc_precision)}


def _summary(per_item: dict[str, list[float]], m2_kept: list[bool] | None = None) -> dict[str, list[float]]:
    summary = {k: list(bootstrap_ci(np.array(v))) for k, v in per_item.items()}
    if m2_kept is not None:  # 벡터본의 M2는 성공한 장만으로 낸다. 하나도 없으면 1
        kept = [v for v, keep in zip(per_item["m2"], m2_kept) if keep]
        summary["m2"] = list(bootstrap_ci(np.array(kept))) if kept else [1.0, 1.0, 1.0]
    return summary


def _save(args, spec: dict, rows: list[ManifestRow], level: str, model: str, items: list[dict[str, float]],
          extra: dict | None = None, m2_kept: list[bool] | None = None) -> None:
    per_item = {k: [float(it[k]) for it in items] for k in items[0]}
    run = RunRecord(
        name=f"{model}__scanbench-{level}", task="scan", source=f"scanbench-{level}", model=model,
        config={"protocol": PROTOCOL, "seed": spec["seed"], "per_family": spec["per_family"], "level": LEVELS[level],
                "ocr_fast_mode": True, **(extra or {})},
        subset_digest=subset_digest(rows), ids=[r.source_id for r in rows], per_item=per_item,
        summary=_summary(per_item, m2_kept), notes=args.notes, date=datetime.date.today().isoformat())
    if (args.runs_dir / f"{run.name}.json").exists() and not args.overwrite:
        print(f"score: {run.name} 기록이 이미 있어 건너뛴다 (다시 쓰려면 --overwrite)")
        return
    path = save_run(run, args.runs_dir, overwrite=args.overwrite)
    print(f"score: {path.name}", flush=True)


def _vectorizer_id(out: Path, level: str, rows: list[ManifestRow]) -> str:
    """성공한 첫 장의 result.json이 적은 모델과 개정. 어느 장도 적지 않았으면 개정을 unknown으로 둔다."""
    for row in rows:
        res = _read_json(_vector_dir(out, level, row.source_id) / "result.json", "vectorize")
        if res.get("ok") is True and res.get("model") and res.get("revision"):
            return f"{res['model']}@{res['revision']}"
    return FALLBACK_VECTORIZER


def _step_score(args) -> None:
    out = _out(args)
    spec, rows = _load_set(out)
    if spec["split"] != "test":
        raise ScanRunError(f"score 단계는 test 세트에서만 기록을 쓴다(이 세트는 {spec['split']})")
    recipe, root = _one_recipe(args), data_root()
    for lv in _levels(args, spec):
        finished = [_finished(_vector_dir(out, lv, r.source_id)) for r in rows]
        if any(finished) and not all(finished):
            raise ScanRunError(f"{lv}: 벡터화가 덜 끝났다({finished.count(None)}장 빠짐). vectorize 단계를 마저 돌린다")
        for row, done in zip(rows, finished):
            if done:
                _check_source(done, recipe, _need(_clean_png(out, recipe, lv, row.source_id), "clean"), f"{lv}/{row.source_id}")
        photo, clean, vector = [], [], []
        for row in rows:
            i, truth = row.source_id, _truth(out, root, row)
            photo.append(score_tokens(truth[0], _got_tokens(out, "photo", lv, i, _need(_photo_path(out, lv, i), "build"))))
            clean.append(_score_clean(out, spec, recipe, lv, i, truth))
            if all(finished):
                vector.append(_score_vector(out, spec, recipe, lv, i, truth))
        _save(args, spec, rows, lv, "photo", photo)
        _save(args, spec, rows, lv, f"clean-{recipe}", clean, extra={"recipe": recipe})
        if vector:
            ok = [it["ok"] == 1.0 for it in vector]
            _save(args, spec, rows, lv, "unlimited-svg", vector, m2_kept=ok,
                  extra={"recipe": recipe, "vectorizer": _vectorizer_id(out, lv, rows), "failed": ok.count(False)})


# ---------------------------------------------------------------- verdict, look

def _fmt(s: list[float]) -> str:
    return f"{s[0]:.3f} [{s[1]:.3f}, {s[2]:.3f}]"


def _step_verdict(args) -> None:
    def find(model: str, level: str) -> RunRecord | None:
        path = args.runs_dir / f"{model}__scanbench-{level}.json"
        return load_run(path) if path.is_file() else None

    recipe = args.recipe
    if not recipe:
        found = [r for r in RECIPES if all(find(f"clean-{r}", lv) for lv in JUDGED_LEVELS)]
        if len(found) != 1:
            raise ScanRunError(f"정리 조합을 하나로 정할 수 없다(기록이 있는 조합: {found}). --recipe를 준다")
        recipe = found[0]
    runs: dict[str, dict[str, RunRecord | None]] = {}
    for lv in JUDGED_LEVELS:
        runs[lv] = {"photo": find("photo", lv), "clean": find(f"clean-{recipe}", lv), "vector": find("unlimited-svg", lv)}
        if runs[lv]["vector"] and runs[lv]["vector"].config.get("recipe") != recipe:
            raise ScanRunError(f"{lv}: 벡터 기록은 조합 {runs[lv]['vector'].config.get('recipe')}로 만든 것이다(고른 조합 {recipe})")
        lacking = [c for c in ("photo", "clean") if runs[lv][c] is None]
        if lacking:
            raise ScanRunError(f"{lv} 단계에 {lacking} 기록이 없다. 판정에는 {JUDGED_LEVELS} 세 단계가 모두 필요하다")
    m = {lv: {"photo": {"m1": r["photo"].summary["m1"][0]}, "clean": {"m1": r["clean"].summary["m1"][0]},
              **({"vector": {k: r["vector"].summary[k][0] for k in ("m1", "m2", "line_recall", "line_precision")}}
                 if r["vector"] else {})} for lv, r in runs.items()}
    result = verdict(m)
    mark = lambda ok: "통과" if ok else "못 넘음"  # noqa: E731
    for lv, r in runs.items():
        line = f"[{lv}] 사진 M1 {_fmt(r['photo'].summary['m1'])} | 정리본({recipe}) M1 {_fmt(r['clean'].summary['m1'])}"
        if r["vector"]:
            s = r["vector"].summary
            line += (f" | 벡터본 M1 {_fmt(s['m1'])} M2 {_fmt(s['m2'])} 선 재현율 {_fmt(s['line_recall'])} "
                     f"선 정밀도 {_fmt(s['line_precision'])} (실패 {r['vector'].config['failed']}장)")
        print(line)
        try:
            d = compare_runs(r["clean"], r["photo"], "m1")
            line = f"    M1 차이 정리본 - 사진 {d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]"
            if r["vector"]:
                d = compare_runs(r["vector"], r["clean"], "m1")
                line += f" | 벡터본 - 정리본 {d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]"
        except ValueError as e:
            raise ScanRunError(f"{lv}: 기록을 견줄 수 없다: {e}") from e
        print(line)
    for name, label in (("C1", "정리본"), ("V1", "숫자"), ("V2", "글자"), ("V3", "선")):
        v = result[name]
        print(f"{name} {label}: " + ("벡터본 기록이 없다" if v is None else
                                    f"{mark(v['pass'])} ({', '.join(f'{lv} {mark(ok)}' for lv, ok in v['levels'].items())})"))
    print(f"벡터본을 대표 그림으로 고를 수 있다: {'예' if result['vector_selectable'] else '아니오'}")


def _hstack(panels: list[Image.Image], long_side: int) -> Image.Image:
    height = 1000
    tiles = [p.convert("RGB").resize((max(1, round(p.width * height / p.height)), height), Image.Resampling.LANCZOS) for p in panels]
    canvas = Image.new("RGB", (sum(t.width for t in tiles), height), (255, 255, 255))
    x = 0
    for t in tiles:
        canvas.paste(t, (x, 0))
        x += t.width
    s = long_side / max(canvas.size)
    return canvas.resize((round(canvas.width * s), round(canvas.height * s)), Image.Resampling.LANCZOS)


def _step_look(args) -> None:
    out = _out(args)
    spec, rows = _load_set(out)
    recipe = _one_recipe(args)
    for lv in _levels(args, spec):
        for row in _work_rows(args, rows):
            i, dest = row.source_id, out / "look" / lv / f"{row.source_id}.jpg"
            if dest.exists() and not args.overwrite:
                continue
            with Image.open(_need(_photo_path(out, lv, i), "build")) as photo, \
                    Image.open(_need(_clean_png(out, recipe, lv, i), "clean")) as clean:
                panels, clean_wh = [photo.copy(), clean.copy()], clean.size
            vdir = _vector_dir(out, lv, i)
            done = _finished(vdir)
            if done:
                _check_source(done, recipe, _clean_png(out, recipe, lv, i), f"{lv}/{i}")
            if done and done.get("ok") is True:
                ref, vec = (_inside(_square(vdir / n), clean_wh) for n in ("model_input.png", "vector.png"))
                diff = cv2.cvtColor(diff_image(binarize(ref), binarize(vec)), cv2.COLOR_BGR2RGB)
                panels += [Image.fromarray(vec), Image.fromarray(diff)]
            dest.parent.mkdir(parents=True, exist_ok=True)
            _hstack(panels, LOOK_LONG_SIDE).save(dest, "JPEG", quality=90)
            print(f"look {lv}/{i}", flush=True)


# ---------------------------------------------------------------- 명령줄

STEPS = {"build": _step_build, "clean": _step_clean, "ocr": _step_ocr, "recipe": _step_recipe,
         "vectorize": _step_vectorize, "score": _step_score, "verdict": _step_verdict, "look": _step_look}


def _check_app(app: Path) -> None:
    """앱 모듈은 evalkit.scanbench가 이미 저장소의 01_CAD/app에서 불러왔다. 다른 폴더를 가리키면 조용히 무시하지 않는다."""
    loaded = Path(sys.modules["core.scan_cleanup"].__file__).resolve().parents[1]
    if app.resolve() != loaded:
        raise ScanRunError(f"--app {app.resolve()}은(는) 이미 불러온 앱 폴더 {loaded}와 다르다")


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="빛바랜 사진 도면 측정 실행기와 채택 판정")
    ap.add_argument("--step", required=True, choices=list(STEPS))
    ap.add_argument("--split", choices=("test", "val"), default="test", help="build만 쓴다")
    ap.add_argument("--per-family", type=int, default=3, help="build만 쓴다")
    ap.add_argument("--levels", type=lambda s: [x.strip() for x in s.split(",") if x.strip()],
                    help="build는 만들 단계(기본 mild,medium,strong), 다른 단계는 그 가운데 돌릴 단계")
    ap.add_argument("--limit", type=int, help="clean·ocr·vectorize·look이 세트의 앞쪽 N장만 처리한다")
    ap.add_argument("--recipe", choices=RECIPES, help="vectorize·score·look에는 꼭, clean·ocr에는 안 주면 둘 다")
    ap.add_argument("--worker-cmd", help="워커 명령의 앞부분(JSON 문자열 목록). vectorize에 쓴다")
    ap.add_argument("--app", type=Path, default=_APP, help="01_CAD/app 폴더")
    ap.add_argument("--out", type=Path, help="기본 <데이터 루트>/derived/scanbench")
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    ap.add_argument("--notes", default="")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    try:
        _check_app(args.app)
        if args.per_family < 1 or (args.limit is not None and args.limit < 1):
            raise ScanRunError("--per-family와 --limit은 1 이상이어야 한다")
        STEPS[args.step](args)
    except ScanRunError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
