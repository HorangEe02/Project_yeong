"""
CAD Vision REST API — FastAPI 애플리케이션.

라우터 기반 모듈 구조. 각 기능별 엔드포인트는 routers/ 에서 관리.

실행:
    uvicorn app.api.main:app --host 0.0.0.0 --port 8000
    또는: python run_api.py
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from app.api.routers import analysis, drawings, feedback, health, stats, tools, viewer, viewer_3d

# ── Rate Limiter (in-memory, IP 기반) ──

_rate_limit_store: dict[str, list[float]] = {}
API_RATE_LIMIT_RPM = 60  # 분당 최대 요청 수


def _check_rate_limit(client_ip: str) -> bool:
    """IP 기반 간단한 rate limiting. True면 허용, False면 차단."""
    now = time.time()
    window = 60.0  # 1분

    if client_ip not in _rate_limit_store:
        _rate_limit_store[client_ip] = []

    # 1분 이전 기록 제거
    _rate_limit_store[client_ip] = [
        t for t in _rate_limit_store[client_ip] if now - t < window
    ]

    if len(_rate_limit_store[client_ip]) >= API_RATE_LIMIT_RPM:
        return False

    _rate_limit_store[client_ip].append(now)
    return True


# ── FastAPI 앱 ──


@asynccontextmanager
async def lifespan(app: FastAPI):
    """시작 때 파이프라인을 만든다. 모델 계약·색인 불일치면 서버가 뜨지 않는다."""
    from core.dependencies import get_pipeline

    get_pipeline()
    yield


app = FastAPI(
    title="CAD Vision API",
    description="AI 기반 산업 도면 검색 및 분류 시스템",
    version="6.0",
    lifespan=lifespan,
)

# ── Rate Limit 미들웨어 ──

# 조회와 사전 요청은 세지 않는다. 웹 화면 하나가 썸네일을 15장씩 받아서,
# 조회까지 세면 화면을 몇 번 옮기는 것만으로 분당 제한에 걸린다.
_UNCOUNTED_METHODS = {"GET", "HEAD", "OPTIONS"}


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """IP 기반 Rate Limiting. 계산이 드는 요청(POST·PUT·DELETE)만 센다."""
    if request.method in _UNCOUNTED_METHODS:
        return await call_next(request)
    client_ip = request.client.host if request.client else "unknown"
    if not _check_rate_limit(client_ip):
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
app.include_router(analysis.router)
app.include_router(stats.router)
app.include_router(tools.router)
app.include_router(feedback.router)
app.include_router(viewer.router)
app.include_router(viewer_3d.router)
