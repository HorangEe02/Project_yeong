"""
CAD Vision API — 사진 스캔 라우터.

사진을 받아 원본과 정리본을 스캔 폴더로 보관하고, 조회·모서리 고치기·버리기를 맡는다.
복원본(vector)을 만들기·취소하는 경로도 여기 있다. 경로는 모두 async def다(scan_vectorize의 계약:
enqueue·cancel과 meta.json 쓰기는 이벤트 루프 스레드에서만).
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from loguru import logger

from app.api.dependencies import get_pipeline
from app.api.schemas import DrawingRecordResponse, ScanCornersRequest, ScanResponse
from app.api.utils import SVG_HEADERS, safe_error, save_upload, validate_file_extension
from config.settings import settings
from core import scan_store, scan_vectorize

router = APIRouter(prefix="/api/v1", tags=["scans"])

_BAD_IMAGE = "그림으로 읽을 수 없거나 너무 큽니다."
_HEADS = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")  # JPEG, PNG. Pillow는 내용으로 형식을 고르므로 머리로 거른다
_FILES = {
    "original": (scan_store.ORIGINAL_NAME, "image/jpeg"),
    "clean": (scan_store.CLEAN_NAME, "image/png"),
}
_VECTOR_FILES = {  # vector/ 안의 것. 상태가 ready일 때만 준다(지우지 못한 옛 파일이 남아 있을 수 있다)
    scan_store.VECTOR_SVG_NAME: "image/svg+xml",
    scan_store.VECTOR_PNG_NAME: "image/png",
    scan_store.DIFF_NAME: "image/png",
}
_MAX_IDS = 50
_BUSY_STATES = ("queued", "running")
_REGISTERED = "이미 등록했거나 등록 중인 스캔입니다."
_VECTOR_OFF = "복원본 기능이 꺼져 있습니다."
_VECTOR_BUSY = "복원본을 만드는 중입니다. 끝난 뒤에 다시 하세요."
_VECTOR_NOT_READY = "복원본이 준비되지 않았습니다."


def _root() -> Path:
    return Path(settings.scan_dir).resolve()  # 요청마다 읽는다(시험이 설정을 바꾼다)


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="스캔을 찾을 수 없습니다.")


@router.post("/scans", response_model=ScanResponse)
async def create_scan(file: UploadFile = File(...)):
    """사진을 올려 원본과 정리본을 만든다. PNG/JPG만 받는다."""
    validate_file_extension(file.filename, {".png", ".jpg", ".jpeg"})
    tmp_path = save_upload(file)
    try:
        with open(tmp_path, "rb") as f:
            head = f.read(8)
        if not head.startswith(_HEADS):
            raise HTTPException(status_code=400, detail=_BAD_IMAGE)
        meta = scan_store.create_scan(_root(), tmp_path, file.filename)
        return ScanResponse.from_meta(meta)
    except HTTPException:
        raise
    except ValueError as e:
        logger.warning(f"사진 읽기 실패: {e}")  # 글에 임시 파일 경로가 있어 응답에는 싣지 않는다
        raise HTTPException(status_code=400, detail=_BAD_IMAGE)
    except Exception as e:
        raise safe_error(e, "사진 올리기")
    finally:
        tmp_path.unlink(missing_ok=True)


@router.get("/scans", response_model=list[ScanResponse])
async def list_scans(ids: str = Query("", description="쉼표로 나눈 스캔 ID. 많아야 50개")):
    """청한 스캔들을 청한 순서대로 준다. 없거나 모양이 틀린 ID는 뺀다. 스캔을 나열하는 경로가 아니다."""
    parts = ids.split(",")
    if not ids or len(parts) > _MAX_IDS:
        raise HTTPException(status_code=400, detail=f"ids는 1~{_MAX_IDS}개여야 합니다.")
    root = _root()
    out = []
    for scan_id in parts:
        try:
            out.append(ScanResponse.from_meta(scan_store.read_meta(root, scan_id)))
        except (scan_store.ScanNotFound, KeyError, TypeError, ValueError):  # 깨진 meta도 그 한 장만 뺀다
            continue
    return out


@router.get("/scans/{scan_id}", response_model=ScanResponse)
async def get_scan(scan_id: str):
    try:
        return ScanResponse.from_meta(scan_store.read_meta(_root(), scan_id))
    except scan_store.ScanNotFound:
        raise _not_found()
    except Exception as e:
        raise safe_error(e, "스캔 조회")


@router.get("/scans/{scan_id}/file/{kind}")
async def get_scan_file(scan_id: str, kind: str):
    root = _root()
    headers = {"Cache-Control": "no-store"}
    try:
        if kind in _FILES:
            name, media = _FILES[kind]
            path = scan_store.scan_path(root, scan_id) / name
        elif kind in _VECTOR_FILES:  # kind는 위 열쇠 중 하나로만 파일 이름이 된다
            if scan_store.vector_state(scan_store.read_meta(root, scan_id)) != "ready":
                raise _not_found()
            path, media = scan_store.vector_dir(root, scan_id) / kind, _VECTOR_FILES[kind]
            if kind == scan_store.VECTOR_SVG_NAME:
                headers = SVG_HEADERS
        else:
            raise _not_found()
    except scan_store.ScanNotFound:
        raise _not_found()
    if not path.is_file():
        raise _not_found()
    return FileResponse(path, media_type=media, headers=headers)


@router.post("/scans/{scan_id}/vectorize", response_model=ScanResponse, status_code=202)
async def vectorize_scan(scan_id: str):
    """복원본 만들기를 대기열에 넣는다. 앞 결과가 있으면 버리고 다시 만든다."""
    if not scan_vectorize.available():
        raise HTTPException(status_code=409, detail=_VECTOR_OFF)
    try:
        return ScanResponse.from_meta(scan_vectorize.enqueue(_root(), scan_id))
    except scan_store.ScanNotFound:
        raise _not_found()
    except scan_store.ScanStateError as e:  # enqueue는 지금의 복원본 상태를 담아 낸다
        busy = bool(e.args) and e.args[0] in _BUSY_STATES
        raise HTTPException(status_code=409, detail=_VECTOR_BUSY if busy else _REGISTERED)
    except Exception as e:
        raise safe_error(e, "복원본 만들기")


@router.delete("/scans/{scan_id}/vector", response_model=ScanResponse)
async def cancel_vector(scan_id: str):
    """기다리는 복원본 작업을 빼거나 만든 복원본을 버린다. 만드는 중이면 409."""
    root = _root()
    try:
        if scan_store.read_meta(root, scan_id).get("status") != "cleaned":
            raise HTTPException(status_code=409, detail=_REGISTERED)
        return ScanResponse.from_meta(scan_vectorize.cancel(root, scan_id))
    except HTTPException:
        raise
    except scan_store.ScanNotFound:
        raise _not_found()
    except scan_store.ScanStateError:
        raise HTTPException(status_code=409, detail=_VECTOR_BUSY)
    except Exception as e:
        raise safe_error(e, "복원본 버리기")


@router.put("/scans/{scan_id}/corners", response_model=ScanResponse)
async def set_scan_corners(scan_id: str, req: ScanCornersRequest):
    """모서리 네 점을 고쳐 정리본을 다시 만든다. 복원본이 있었으면 지워진다."""
    root = _root()
    try:
        if scan_store.vector_state(scan_store.read_meta(root, scan_id)) in _BUSY_STATES:
            raise HTTPException(status_code=409, detail=_VECTOR_BUSY)
        return ScanResponse.from_meta(scan_store.reclean(root, scan_id, req.corners))
    except HTTPException:
        raise
    except scan_store.ScanNotFound:
        raise _not_found()
    except scan_store.ScanStateError as e:
        logger.info(f"모서리 고치기 거절: {e}")
        raise HTTPException(status_code=409, detail="지금 상태에서는 모서리를 고칠 수 없습니다.")
    except scan_store.InvalidCorners:
        raise HTTPException(status_code=422, detail="모서리 네 점이 올바르지 않습니다.")
    except Exception as e:
        raise safe_error(e, "모서리 고치기")


@router.post("/scans/{scan_id}/register", response_model=DrawingRecordResponse)
async def register_scan(
    scan_id: str,
    display: Literal["original", "clean", "vector"] = Query("original", description="대표 그림: 원본, 정리본, 복원본"),
    category: str = Query("", description="카테고리 지정 (빈 문자열이면 YOLO 자동 분류)"),
    use_llm: bool = Query(False, description="LLM 메타데이터 생성 여부"),
    pipeline=Depends(get_pipeline),
):
    """스캔을 도면으로 등록한다. 같은 스캔은 한 번만 등록된다. 복원본을 골라도 색인에 넣는 그림은 정리본이다."""
    root = _root()
    try:
        meta = scan_store.read_meta(root, scan_id)
    except scan_store.ScanNotFound:
        raise _not_found()
    except Exception as e:
        raise safe_error(e, "사진 도면 등록")
    if meta.get("status") != "cleaned":
        raise HTTPException(status_code=409, detail=_REGISTERED)
    vector_state = scan_store.vector_state(meta)
    if vector_state in _BUSY_STATES:
        raise HTTPException(status_code=409, detail=_VECTOR_BUSY)
    if display == "vector" and vector_state != "ready":
        raise HTTPException(status_code=409, detail=_VECTOR_NOT_READY)
    # 위 확인과 아래 상태 바꾸기 사이에 await를 두지 않는다. 이벤트 루프에서 차례로 돌아 두 요청이 겹치지 못한다
    # 그 아래 등록을 기다리는 동안에는 다른 요청이 돈다. 그동안 registering이라 다른 처리기는 409로 거절한다
    try:
        extra = _register_metadata(meta, scan_id, display)  # 상태를 바꾸기 전에 만든다(실패해도 registering에 남지 않게)
        scan_store.set_status(root, scan_id, "registering")
    except Exception as e:
        raise safe_error(e, "사진 도면 등록")

    stem = str(meta.get("file_stem", ""))
    if not stem.lower().startswith(("photo_", "photo-")):
        stem = f"photo_{stem}"  # 파일 이름이 부품 번호로 들어가지 않게 한다(ocr.py)
    src_name, ext = (scan_store.ORIGINAL_NAME, ".jpg") if display == "original" else (scan_store.CLEAN_NAME, ".png")

    try:
        # 임시 폴더를 못 지워도(파일이 열려 있을 때) 이미 색인에 들어간 도면의 등록은 되돌리지 않는다
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            image_path = Path(tmp) / f"{stem}{ext}"
            shutil.copyfile(scan_store.scan_path(root, scan_id) / src_name, image_path)
            record = await pipeline.register_drawing_async(
                image_path=image_path, category=category, use_llm=use_llm,
                copy_to_store=True, extra_metadata=extra,
            )
    except BaseException as e:  # 취소도 받는다. 등록이 기다리는 동안에는 색인에 아무것도 없어 되돌려도 된다
        try:
            scan_store.set_status(root, scan_id, "cleaned")  # 색인에 들어가지 않았으니 되돌린다
        except Exception as e2:
            logger.error(f"등록 실패 뒤 상태 되돌리기 실패: {type(e2).__name__}: {e2}")
        if not isinstance(e, Exception):
            raise
        raise safe_error(e, "사진 도면 등록")

    # 도면은 이미 색인에 들어갔다. 뒷정리가 실패해도 상태를 되돌리지 않고 로그만 남긴다
    marked = False
    try:
        scan_store.set_status(root, scan_id, "registered", drawing_id=record.drawing_id)
        marked = True
    except Exception as e:
        logger.error(f"등록 표시 실패: {type(e).__name__}: {e}")
    if display == "original" and not (marked and Path(record.file_path).is_file()):
        # 보관본이 없으면(복사 실패) 스캔의 사진이 서버에 남은 유일한 사본이다
        logger.warning("등록 표시나 보관본을 확인하지 못해 스캔 그림을 남긴다")
    elif display == "original":
        try:
            scan_store.drop_images(root, scan_id)  # vector/도 함께 지운다
        except Exception as e:
            logger.warning(f"스캔 그림 지우기 실패: {type(e).__name__}: {e}")
    if display in ("original", "clean") and vector_state != "none":
        try:  # drop_images가 실패하거나 건너뛰어져도 부른다. 묶음과 vector/만 지운다
            scan_store.clear_vector(root, scan_id)  # 고르지 않은 복원본은 남기지 않는다
        except Exception as e:
            logger.warning(f"복원본 지우기 실패: {type(e).__name__}: {e}")
    return DrawingRecordResponse.from_record(record)


def _register_metadata(meta: dict, scan_id: str, display: str) -> dict:
    """색인 메타데이터. 값은 글자와 숫자뿐이고 None을 넣지 않는다. 복원본의 글자는 넣지 않는다."""
    extra = {"source_kind": "photo", "display_kind": display}
    if display != "original":
        extra["scan_id"] = scan_id
    if display == "vector":
        v = meta["vector"]
        extra["vectorizer"] = f"{v.get('model', '')}@{str(v.get('revision', ''))[:8]}"
        for key in ("line_recall", "line_precision"):
            if v.get(key) is not None:
                extra[f"verify_{key}"] = float(v[key])
        extra["verify_text_diff"] = int(v.get("only_clean_total", 0)) + int(v.get("only_vector_total", 0))
    return extra


@router.delete("/scans/{scan_id}")
async def delete_scan(scan_id: str):
    """등록하지 않은 스캔을 버린다."""
    try:
        meta = scan_store.read_meta(_root(), scan_id)
        if meta.get("status") != "cleaned":
            raise HTTPException(status_code=409, detail="이미 등록했거나 등록 중인 스캔은 버릴 수 없습니다.")
        if scan_store.vector_state(meta) == "running":  # queued면 버린다. drain이 없는 스캔을 건너뛴다
            raise HTTPException(status_code=409, detail=_VECTOR_BUSY)
        scan_store.delete_scan(_root(), scan_id)
        return {"status": "deleted", "scan_id": scan_id}
    except scan_store.ScanNotFound:
        raise _not_found()
    except HTTPException:
        raise
    except Exception as e:
        raise safe_error(e, "스캔 버리기")
