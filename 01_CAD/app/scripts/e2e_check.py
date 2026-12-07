#!/usr/bin/env python3
"""v6 E2E 확인: 실제 파이프라인으로 상태·등록·검색·LLM 분석·응답 시간(R7)·삭제를 한 번씩 본다.

01_CAD/app에서 돌린다(설정의 경로가 ./models/…, ./data/vector_store). mock 없이 실제 저장소에
도면 한 장을 등록했다가 지운다. 단계마다 PASS/FAIL/SKIP을 찍고, 하나라도 FAIL이면 종료 코드 1.

사용법:
    HF_HUB_OFFLINE=1 PYTHONUTF8=1 ../.venv/Scripts/python scripts/e2e_check.py --data-root ../datasets --out e2e.json
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

from scripts.build_index import load_rows  # noqa: E402  (표준 라이브러리만 import한다)

API_VERSION = "6.0"
CATEGORIES = (
    "brackets", "clutches_couplings", "covers", "flanges", "gears",
    "housings", "pulleys", "shafts", "valves",
)
QUERIES = (
    "플랜지", "축", "기어", "브래킷", "밸브",
    "flange", "shaft", "gear", "bracket", "valve",
)
TOP_K = 5
R7_THRESHOLD_S = 2.0
LLM_TIMEOUT_S = 300.0
CATEGORY_NOTE = "합성 도면은 파일 이름과 표제란에 유형 이름이 있어 성능 근거가 아니다(결정 25)"


# ── 판정 (순수 함수) ──


def median_after_warmup(seconds: list[float]) -> float:
    """첫 질의는 예열로 버린 나머지의 중앙값"""
    return statistics.median(seconds[1:])


def judge_latency(on: list[dict], off: list[dict], threshold: float = R7_THRESHOLD_S) -> dict:
    """R7 판정. on/off는 같은 질의 순서의 {"query", "seconds", "results": [[id, score], ...]}.

    점수가 같은 질의가 하나라도 있으면 리랭커가 돌지 않은 것이라 FAIL이고 시간을 적지 않는다.
    켠 쪽 중앙값이 threshold를 넘으면 FAIL(R7 문턱 초과), 그 밖은 PASS.
    """
    assert [r["query"] for r in on] == [r["query"] for r in off]
    same = [a["query"] for a, b in zip(on, off) if a["results"] == b["results"]]
    if same:
        return {
            "status": "FAIL",
            "reason": "켠 것과 끈 것의 점수가 같은 질의가 있다(리랭커가 돌지 않았다)",
            "same_score_queries": same,
        }
    on_s = [r["seconds"] for r in on]
    off_s = [r["seconds"] for r in off]
    on_med = median_after_warmup(on_s)
    exceeded = on_med > threshold
    return {
        "status": "FAIL" if exceeded else "PASS",
        "reason": f"R7 문턱 초과: 켠 쪽 중앙값 {on_med:.3f}초 > {threshold}초" if exceeded else "",
        "on_median_s": on_med,
        "off_median_s": median_after_warmup(off_s),
        "threshold_s": threshold,
        "exceeded": exceeded,
        "on_seconds": on_s,
        "off_seconds": off_s,
        "queries": [r["query"] for r in on],
    }


# ── 단계 ──


def _upload(path: Path, content_type: str) -> dict:
    return {"file": (path.name, path.read_bytes(), content_type)}


def _text_runs(client) -> list[dict]:
    runs = []
    for q in QUERIES:
        t0 = time.perf_counter()
        resp = client.post("/api/v1/drawings/search/text", json={"query": q, "top_k": TOP_K})
        seconds = time.perf_counter() - t0
        body = resp.json() if resp.status_code == 200 else []
        runs.append({
            "query": q,
            "status_code": resp.status_code,
            "seconds": seconds,
            "results": [[r["drawing_id"], r["score"]] for r in body],
            "metadata": [r["metadata"] for r in body],
            "ids": [r["drawing_id"] for r in body],
        })
    return runs


def step_health(client, ctx) -> dict:
    resp = client.get("/api/v1/health")
    body = resp.json() if resp.status_code == 200 else {}
    ok = resp.status_code == 200 and body.get("version") == API_VERSION
    return {"status": "PASS" if ok else "FAIL", "status_code": resp.status_code, "body": body}


def step_register(client, ctx) -> dict:
    png = ctx["data_root"] / ctx["rows"]["register"]["path"]
    resp = client.post("/api/v1/drawings/register", files=_upload(png, "image/png"))
    detail = {"status_code": resp.status_code, "file": str(png)}
    if resp.status_code != 200:
        return {"status": "FAIL", **detail, "reason": resp.text[:500]}
    body = resp.json()
    ctx["drawing_id"] = body["drawing_id"]  # 조건을 못 맞춰도 등록은 됐으니 지운다
    problems = []
    if body["category"] not in CATEGORIES:
        problems.append(f"카테고리가 9개 밖: {body['category']!r}")
    if len(body["detected_regions"]) < 1:
        problems.append("탐지 영역 0개")
    if not body["ocr_text"].strip():
        problems.append("OCR 글이 비었다")
    return {
        "status": "FAIL" if problems else "PASS",
        **detail,
        "reason": "; ".join(problems),
        "drawing_id": body["drawing_id"],
        "category": body["category"],
        "expected_category": ctx["rows"]["register"]["category"],
        "detected_regions": len(body["detected_regions"]),
        "ocr_chars": len(body["ocr_text"]),
    }


def step_text_search(client, ctx) -> dict:
    runs = _text_runs(client)
    problems = []
    for r in runs:
        if r["status_code"] != 200 or not r["ids"]:
            problems.append(f"{r['query']}: {r['status_code']}, {len(r['ids'])}건")
        # 이 스크립트가 등록한 도면에는 출처 메타데이터가 없으므로 빼고 본다
        missing = [
            i for i, m in zip(r["ids"], r["metadata"])
            if i != ctx.get("drawing_id") and not ({"source", "license"} <= m.keys())
        ]
        if missing:
            problems.append(f"{r['query']}: source·license 없는 결과 {missing}")
    return {
        "status": "FAIL" if problems else "PASS",
        "reason": "; ".join(problems),
        "queries": [
            {"query": r["query"], "status_code": r["status_code"], "n": len(r["ids"]),
             "registered_in_results": ctx.get("drawing_id") in r["ids"]}
            for r in runs
        ],
    }


def step_image_search(client, ctx) -> dict:
    png = ctx["data_root"] / ctx["rows"]["image"]["path"]
    resp = client.post(f"/api/v1/drawings/search/image?top_k={TOP_K}", files=_upload(png, "image/png"))
    body = resp.json() if resp.status_code == 200 else []
    ok = resp.status_code == 200 and len(body) >= 1
    return {
        "status": "PASS" if ok else "FAIL",
        "status_code": resp.status_code,
        "file": str(png),
        "query_category": ctx["rows"]["image"]["category"],
        "n": len(body),
        "top5_categories": [r["category"] for r in body[:5]],
        "note": CATEGORY_NOTE,
    }


def step_dxf_search(client, ctx) -> dict:
    if ctx["pipeline"]._gnn_embedder is None:
        return {"status": "SKIP", "reason": "채널 끔: pipeline._gnn_embedder가 None이라 건너뛰었다"}
    dxf_rel = ctx["rows"]["dxf"]["dxf_path"]
    if not dxf_rel:
        return {"status": "FAIL", "reason": f"셋째 행에 dxf_path가 없다: {ctx['rows']['dxf']['path']}"}
    dxf = ctx["data_root"] / dxf_rel
    resp = client.post(f"/api/v1/drawings/search/dxf?top_k={TOP_K}", files=_upload(dxf, "application/dxf"))
    body = resp.json() if resp.status_code == 200 else []
    ok = resp.status_code == 200 and len(body) >= 1
    return {
        "status": "PASS" if ok else "FAIL",
        "status_code": resp.status_code,
        "file": str(dxf),
        "n": len(body),
        "top5_categories": [r["category"] for r in body[:5]],
    }


def step_llm(client, ctx) -> dict:
    model = ctx["pipeline"]._llm.model
    if not ctx.get("drawing_id"):
        return {"status": "FAIL", "reason": "등록 실패", "ollama_model": model}
    resp = client.post(f"/api/v1/drawings/{ctx['drawing_id']}/describe")
    text = resp.json().get("description", "") if resp.status_code == 200 else ""
    # DrawingLLM은 연결 실패·시간 초과를 예외가 아니라 "[오류] …" 글로 돌려준다
    ok = resp.status_code == 200 and text.strip() and not text.startswith("[오류]")
    return {
        "status": "PASS" if ok else "FAIL",
        "status_code": resp.status_code,
        "ollama_model": model,
        "chars": len(text),
        "head": text[:300],
    }


def step_latency(client, ctx) -> dict:
    pipeline = ctx["pipeline"]
    reranker = pipeline._reranker
    if reranker is None:
        return {"status": "FAIL", "reason": "pipeline._reranker가 None이다(리랭커가 꺼져 있다)"}
    on = _text_runs(client)
    try:
        pipeline._reranker = None
        off = _text_runs(client)
    finally:
        pipeline._reranker = reranker
    bad = [f"{r['query']}: {r['status_code']}" for r in on + off if r["status_code"] != 200]
    if bad:
        return {"status": "FAIL", "reason": f"200이 아닌 응답: {bad}"}
    return judge_latency(on, off)


def step_delete(client, ctx) -> dict:
    drawing_id = ctx.get("drawing_id")
    if not drawing_id:
        return {"status": "FAIL", "reason": "등록 실패"}
    resp = client.delete(f"/api/v1/drawings/{drawing_id}")
    pipeline = ctx["pipeline"]
    left = [name for name, ids in pipeline._vector_store.channel_ids().items() if drawing_id in ids]
    if drawing_id in {r.drawing_id for r in pipeline.get_all_records()}:
        left.append("records")
    ok = resp.status_code == 200 and not left
    if not left:
        ctx["drawing_id_left"] = None
    return {
        "status": "PASS" if ok else "FAIL",
        "status_code": resp.status_code,
        "drawing_id": drawing_id,
        "still_in": left,
    }


def _run(name: str, fn, client, ctx) -> dict:
    t0 = time.perf_counter()
    try:
        result = fn(client, ctx)
    except Exception as e:  # 한 단계가 터져도 뒤 단계를 돈다
        result = {"status": "FAIL", "reason": f"{type(e).__name__}: {e}"}
    result = {"name": name, "seconds": round(time.perf_counter() - t0, 3), **result}
    print(f"{result['status']:4}  {name}  {result.get('reason', '')}", flush=True)
    return result


def pick_rows(manifest_csv: Path) -> dict:
    rows = sorted(load_rows(manifest_csv, ["synth"], ["test"]), key=lambda r: r["path"])
    if len(rows) < 3:
        raise SystemExit(f"synth test 행이 3개보다 적다: {len(rows)}")
    return {"register": rows[0], "image": rows[1], "dxf": rows[2]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="v6 E2E 확인(실제 파이프라인, 도면 한 장을 등록했다가 지운다)")
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="보고서 JSON 경로")
    args = ap.parse_args(argv)

    if not Path.cwd().samefile(APP_DIR):
        print(f"01_CAD/app에서 돌린다(지금: {Path.cwd()})", file=sys.stderr)
        return 2
    data_root = args.data_root.resolve()
    manifest = data_root / "manifest.csv"
    rows = pick_rows(manifest)

    t_start = time.perf_counter()
    import app.api.main as api_main
    from fastapi.testclient import TestClient

    from core.dependencies import get_pipeline

    api_main.API_RATE_LIMIT_RPM = 1_000_000  # 미들웨어가 요청마다 이 전역을 읽는다
    api_main.API_READ_RATE_LIMIT_RPM = 1_000_000
    pipeline = get_pipeline()
    pipeline._llm.timeout = LLM_TIMEOUT_S
    pipeline._llm.MAX_RETRIES = 0  # 재시도까지 기다리면 Ollama가 멈췄을 때 15분을 넘긴다
    client = TestClient(api_main.app)
    ctx = {"data_root": data_root, "rows": rows, "pipeline": pipeline, "drawing_id": None}

    steps = []
    try:
        for name, fn in (
            ("1 상태", step_health),
            ("2 등록", step_register),
            ("3 텍스트 검색", step_text_search),
            ("4 이미지 검색", step_image_search),
            ("5 DXF 검색", step_dxf_search),
            ("6 LLM 분석", step_llm),
            ("7 응답 시간", step_latency),
        ):
            steps.append(_run(name, fn, client, ctx))
    finally:
        ctx["drawing_id_left"] = ctx["drawing_id"]
        steps.append(_run("8 삭제", step_delete, client, ctx))
        if ctx["drawing_id_left"]:
            print(f"지우지 못한 drawing_id: {ctx['drawing_id_left']}", flush=True)

    report = {
        "steps": steps,
        "ollama_model": pipeline._llm.model,
        "manifest": str(manifest),
        "rows": {k: r["path"] for k, r in rows.items()},
        "dxf_query": rows["dxf"]["dxf_path"],
        "elapsed_s": round(time.perf_counter() - t_start, 1),
        "leftover_drawing_id": ctx["drawing_id_left"],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    failed = [s["name"] for s in steps if s["status"] == "FAIL"]
    print(f"{'FAIL' if failed else 'PASS'}: {len(steps) - len(failed)}/{len(steps)}  보고서 {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
