"""
CAD Vision REST API — FastAPI 애플리케이션.

라우터 기반 모듈 구조. 각 기능별 엔드포인트는 routers/ 에서 관리.

실행:
    uvicorn app.api.main:app --host 0.0.0.0 --port 8000
    또는: python run_api.py
"""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from starlette.responses import JSONResponse

from app.api.routers import analysis, drawings, feedback, health, scans, stats, tools, viewer, viewer_3d
from config.settings import settings

# ── Rate Limiter (in-memory, IP 기반) ──

_rate_limit_store: dict[str, list[float]] = {}
API_RATE_LIMIT_RPM = 60  # 조회가 아닌 요청과 LLM을 부르는 조회의 분당 최대 수
# 조회(GET·HEAD)는 따로 세고 한도를 높게 둔다. 웹 화면 하나가 썸네일을 15장씩 받아서,
# 조회를 위 한도에 같이 세면 화면을 몇 번 옮기는 것만으로 막힌다.
API_READ_RATE_LIMIT_RPM = 600


def _check_rate_limit(key: str, limit: int) -> bool:
    """간단한 rate limiting. key마다 1분 동안 limit번까지 허용한다. True면 허용, False면 차단."""
    now = time.time()
    window = 60.0  # 1분

    if key not in _rate_limit_store:
        _rate_limit_store[key] = []

    # 1분 이전 기록 제거
    _rate_limit_store[key] = [
        t for t in _rate_limit_store[key] if now - t < window
    ]

    if len(_rate_limit_store[key]) >= limit:
        return False

    _rate_limit_store[key].append(now)
    return True


# ── FastAPI 앱 ──


@asynccontextmanager
async def lifespan(app: FastAPI):
    """시작 때 파이프라인을 만든다. 모델 계약·색인 불일치면 서버가 뜨지 않는다. 복원본 작업은 내려갈 때 취소한다."""
    from core.dependencies import get_pipeline

    get_pipeline()
    try:  # 청소가 실패해도 서버는 뜬다
        from core import scan_store

        root = Path(settings.scan_dir).resolve()
        scan_store.fail_unfinished(root)  # 지난번에 만들던 복원본은 이어 만들 수 없다
        scan_store.sweep(root)
    except Exception as e:
        logger.warning(f"스캔 청소 실패: {e}")
    consumer = None
    try:  # 복원본 작업을 못 띄워도 서버는 뜬다
        from core import scan_vectorize

        consumer = asyncio.create_task(scan_vectorize.consume(lambda: Path(settings.scan_dir).resolve()))
    except Exception as e:
        logger.warning(f"복원본 작업 시작 실패: {type(e).__name__}")
    try:
        yield
    finally:
        if consumer is not None:
            consumer.cancel()
            with suppress(asyncio.CancelledError):
                await consumer


app = FastAPI(
    title="CAD Vision API",
    description="AI 기반 산업 도면 검색 및 분류 시스템",
    version="6.0",
    lifespan=lifespan,
)

# ── Rate Limit 미들웨어 ──

_READ_METHODS = {"GET", "HEAD"}


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """IP 기반 Rate Limiting. 조회(GET·HEAD)와 그 밖의 요청을 따로 센다. 사전 요청(OPTIONS)은 세지 않는다."""
    if request.method == "OPTIONS":
        return await call_next(request)
    client_ip = request.client.host if request.client else "unknown"
    # LLM을 부르는 조회(use_llm)는 계산 요청으로 센다. BOM의 LLM 폴백은 core/llm.py의 제한을 거치지 않는다.
    is_read = request.method in _READ_METHODS and "use_llm" not in request.query_params
    # 한도는 요청마다 전역에서 읽는다(시험과 scripts/e2e_check.py가 실행 중에 바꾼다)
    if is_read:
        allowed = _check_rate_limit(f"{client_ip}:read", API_READ_RATE_LIMIT_RPM)
    else:
        allowed = _check_rate_limit(f"{client_ip}:write", API_RATE_LIMIT_RPM)
    if not allowed:
        return JSONResponse(
            status_code=429,
            content={"detail": "요청이 너무 많습니다. 잠시 후 다시 시도하세요."},
        )
    return await call_next(request)


# CORS. 나중에 더한 미들웨어가 바깥을 감싸므로 요청 제한보다 뒤에 더한다.
# 순서가 바뀌면 429 응답에 CORS 헤더가 붙지 않아 웹 화면이 안내문을 읽지 못한다.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://localhost:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)


# ── 라우터 등록 ──

app.include_router(health.router)
app.include_router(drawings.router)
app.include_router(scans.router)
app.include_router(analysis.router)
app.include_router(stats.router)
app.include_router(tools.router)
app.include_router(feedback.router)
app.include_router(viewer.router)
app.include_router(viewer_3d.router)
