"""
CAD Vision API — 사진 스캔 라우터.

사진을 받아 원본과 정리본을 스캔 폴더로 보관하고, 조회·모서리 고치기·버리기를 맡는다.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from loguru import logger

from app.api.schemas import ScanCornersRequest, ScanResponse
from app.api.utils import safe_error, save_upload, validate_file_extension
from config.settings import settings
from core import scan_store

router = APIRouter(prefix="/api/v1", tags=["scans"])

_BAD_IMAGE = "그림으로 읽을 수 없거나 너무 큽니다."
_HEADS = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")  # JPEG, PNG. Pillow는 내용으로 형식을 고르므로 머리로 거른다
_FILES = {
    "original": (scan_store.ORIGINAL_NAME, "image/jpeg"),
    "clean": (scan_store.CLEAN_NAME, "image/png"),
}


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
    name_type = _FILES.get(kind)
    if name_type is None:
        raise _not_found()
    try:
        path = scan_store.scan_path(_root(), scan_id) / name_type[0]
    except scan_store.ScanNotFound:
        raise _not_found()
    if not path.is_file():
        raise _not_found()
    return FileResponse(path, media_type=name_type[1], headers={"Cache-Control": "no-store"})


@router.put("/scans/{scan_id}/corners", response_model=ScanResponse)
async def set_scan_corners(scan_id: str, req: ScanCornersRequest):
    """모서리 네 점을 고쳐 정리본을 다시 만든다."""
    try:
        return ScanResponse.from_meta(scan_store.reclean(_root(), scan_id, req.corners))
    except scan_store.ScanNotFound:
        raise _not_found()
    except scan_store.ScanStateError as e:
        logger.info(f"모서리 고치기 거절: {e}")
        raise HTTPException(status_code=409, detail="지금 상태에서는 모서리를 고칠 수 없습니다.")
    except scan_store.InvalidCorners:
        raise HTTPException(status_code=422, detail="모서리 네 점이 올바르지 않습니다.")
    except Exception as e:
        raise safe_error(e, "모서리 고치기")


@router.delete("/scans/{scan_id}")
async def delete_scan(scan_id: str):
    """등록하지 않은 스캔을 버린다."""
    try:
        meta = scan_store.read_meta(_root(), scan_id)
        if meta.get("status") != "cleaned":
            raise HTTPException(status_code=409, detail="이미 등록했거나 등록 중인 스캔은 버릴 수 없습니다.")
        scan_store.delete_scan(_root(), scan_id)
        return {"status": "deleted", "scan_id": scan_id}
    except scan_store.ScanNotFound:
        raise _not_found()
    except HTTPException:
        raise
    except Exception as e:
        raise safe_error(e, "스캔 버리기")
