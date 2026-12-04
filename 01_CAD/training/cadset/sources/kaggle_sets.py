"""Kaggle 데이터셋 두 개(도면 이미지)를 라이선스를 확인한 뒤 받아 images/{source}/에 넣는다.

라이선스가 기대와 다르면 내려받지 않는다. `kaggle` 패키지는 import하는 순간 인증을 시도하므로
받는 함수 두 개 안에서만 import한다. 이미지는 임시 이름으로 쓴 뒤 바꿔서 중단된 실행이 반쯤 쓴 파일을 남기지 않는다.
"""
import argparse
import io
import json
import logging
import random
import re
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image

from cadset.paths import data_root

log = logging.getLogger(__name__)

EXPECTED_LICENSE: dict[str, str] = {"kaggle_2d": "CC0-1.0", "kaggle_airbag": "CC-BY-4.0"}
AIRBAG_SAMPLE = 1000
SAMPLE_SEED = 42
MAX_SIDE = 2000

_OPEN_FORMATS = ("PNG", "JPEG", "BMP", "TIFF")  # 받은 파일은 믿을 수 없으니 이 디코더만 쓴다
_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
_SLUG_RE = re.compile(f"{_NAME}/{_NAME}")


def check_license(metadata: dict, source: str) -> str:
    """확인한 라이선스 이름을 돌려준다. ingest가 그 이름을 메타 파일에 남긴다."""
    if source not in EXPECTED_LICENSE:
        raise ValueError(f"알 수 없는 source: {source!r}")
    licenses = metadata.get("licenses")
    names = {str(e.get("name") or "").strip() for e in licenses if isinstance(e, dict)} if isinstance(licenses, list) else set()
    if not names or "" in names:
        raise ValueError("Kaggle 메타데이터에 라이선스 이름이 없음")
    if len(names) > 1:
        raise ValueError(f"라이선스가 여러 개로 표기됨: {sorted(names)}")
    (name,) = names
    if name != EXPECTED_LICENSE[source]:
        raise ValueError(f"라이선스가 기대({EXPECTED_LICENSE[source]})와 다름: {name}")
    return name


def sample_files(files: list[str], n: int, seed: int) -> list[str]:
    files = sorted(files)
    if n >= len(files):
        return files
    return sorted(random.Random(seed).sample(files, n))


def _check_slug(slug: str) -> None:
    if not _SLUG_RE.fullmatch(slug):
        raise ValueError(f"올바르지 않은 slug(OWNER/NAME 형식이어야 함): {slug!r}")


def _write_atomic(dest: Path, write) -> None:
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        write(tmp)
        tmp.replace(dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _store_image(src: Path, dest: Path) -> bool:
    """src를 완전히 디코딩해 보고 dest에 넣는다. 못 읽거나 줄여 다시 쓰지 못하는 이미지면 False.

    입력 바이트에 달린 일(디코딩, 모드 변환, 축소, 재인코딩)은 메모리에서 try 안에 하고,
    디스크 쓰기는 try 밖에 둔다. 디스크 오류(OSError)는 실행을 멈춘다.
    """
    try:
        with Image.open(src, formats=_OPEN_FORMATS) as im:
            im.load()
            data = None
            if max(im.size) > MAX_SIDE:
                fmt = im.format
                # Pillow는 "1"과 "P"를 요청한 필터와 상관없이 NEAREST로 줄여 가는 선이 사라진다
                resized = im.convert({"1": "L", "P": "RGB"}[im.mode]) if im.mode in ("1", "P") else im.copy()
                resized.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                resized.save(buf, format=fmt)
                data = buf.getvalue()
    except Exception as e:  # 깨진 파일이 깨지는 방식이 너무 많다(손상, 잘림, 미지원 형식, 크기 제한)
        log.warning("이미지를 읽지 못해 건너뜀: %s (%s: %s)", src, type(e).__name__, e)
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    if data is None:
        _write_atomic(dest, lambda tmp: shutil.copyfile(src, tmp))
    else:
        _write_atomic(dest, lambda tmp: tmp.write_bytes(data))
    return True


def _check_recorded_slug(meta_path: Path, slug: str) -> bool:
    """meta 파일에 다른 slug가 있거나 meta 파일을 읽을 수 없으면 ValueError. meta 파일이 있으면 True."""
    if not meta_path.exists():
        return False
    try:
        old = json.loads(meta_path.read_text(encoding="utf-8"))["slug"]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ValueError(f"{meta_path}를 읽을 수 없음 ({type(e).__name__}: {e})") from e
    if old != slug:
        raise ValueError(f"{meta_path}에 다른 slug가 이미 기록됨: 기존 {old!r}, 이번 {slug!r}")
    return True


def _write_meta(meta_path: Path, slug: str, license_name: str, files: int) -> None:
    text = json.dumps({"slug": slug, "license": license_name, "files": files}, ensure_ascii=False)
    if not meta_path.exists() or meta_path.read_text(encoding="utf-8") != text:
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(meta_path, lambda tmp: tmp.write_text(text, encoding="utf-8"))


def ingest(extracted_dir: Path, source: str, slug: str, root: Path, license_name: str) -> list[Path]:
    """license_name은 check_license가 확인해 돌려준 이름이다."""
    if source not in EXPECTED_LICENSE:
        raise ValueError(f"알 수 없는 source: {source!r}")
    _check_slug(slug)
    meta_path = root / "meta" / f"{source}.json"
    if not _check_recorded_slug(meta_path, slug):
        # 복사 전에 slug를 남겨 둔다. 중단된 실행 뒤에 다른 slug가 섞이지 않고, 훑기의 개수 검사는 실패한다
        _write_meta(meta_path, slug, license_name, 0)
    rels = [p.relative_to(extracted_dir).as_posix() for p in extracted_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in _IMAGE_SUFFIXES]
    rels = sample_files(rels, AIRBAG_SAMPLE, SAMPLE_SEED) if source == "kaggle_airbag" else sorted(rels)
    done: list[Path] = []
    for rel in rels:
        dest = root / "images" / source / rel
        if dest.exists() or _store_image(extracted_dir / rel, dest):
            done.append(dest)
    _write_meta(meta_path, slug, license_name, len(done))
    return sorted(done)


def _fetch_metadata(slug: str) -> dict:
    """dataset-metadata.json 모양의 dict. 인증이 없으면 kaggle이 SystemExit(1)을 낸다. 네트워크가 필요해 시험하지 않는다."""
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    with tempfile.TemporaryDirectory() as tmp:
        return json.loads(Path(api.dataset_metadata(slug, tmp)).read_text(encoding="utf-8"))


def _download(slug: str, dest: Path) -> None:
    """데이터셋을 dest에 내려받아 푼다. 네트워크가 필요해 시험하지 않는다."""
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    dest.mkdir(parents=True, exist_ok=True)
    api.dataset_download_files(slug, path=str(dest), unzip=True, quiet=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Kaggle 데이터셋을 라이선스를 확인한 뒤 받아 images/{source}/에 넣는다")
    ap.add_argument("--source", required=True, choices=sorted(EXPECTED_LICENSE))
    ap.add_argument("--slug", required=True, help="OWNER/NAME")
    args = ap.parse_args(argv)
    try:
        _check_slug(args.slug)
    except ValueError as e:
        ap.error(str(e))
    logging.basicConfig(level=logging.INFO)
    root = data_root()
    try:
        _check_recorded_slug(root / "meta" / f"{args.source}.json", args.slug)
    except ValueError as e:
        print(f"{args.slug}: {e} - 받지 않음", file=sys.stderr)
        return 1
    try:
        metadata = _fetch_metadata(args.slug)
    except SystemExit:  # kaggle의 authenticate()가 인증 정보가 없을 때 내는 종료
        print("Kaggle 인증이 설정되어 있지 않습니다. 사용자가 Kaggle 인증을 먼저 설정해야 합니다"
              "(kaggle auth login 또는 API 토큰 설정).", file=sys.stderr)
        return 2
    except Exception as e:  # kaggle 예외 클래스는 인증 없이 import할 수 없어 넓게 잡는다
        print(f"{args.slug}: Kaggle API 오류 {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    try:
        license_name = check_license(metadata, args.source)
    except ValueError as e:
        print(f"{args.slug}: {e} - 받지 않음", file=sys.stderr)
        return 1
    raw = root / "raw" / "kaggle" / args.source / args.slug.replace("/", "__")
    try:
        _download(args.slug, raw)
    except Exception as e:  # 위와 같은 이유
        print(f"{args.slug}: Kaggle API 오류 {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    taken = ingest(raw, args.source, args.slug, root, license_name)
    print(f"{args.source}: {len(taken)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
