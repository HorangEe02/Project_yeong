"""Archive.org에 올라온 미 정부 기술 매뉴얼(TM) 스캔 PDF를 받아 쪽마다 PNG로 만든다.

접근하는 주소는 https://archive.org/metadata/{id} 와 https://archive.org/download/{id}/{파일} 뿐이다.
PDF는 .part로 받아 끝까지 받은 뒤에만 .pdf로 바꾸고, PNG도 임시 이름으로 쓴 뒤 바꿔서
중단된 실행이 반쯤 쓴 파일을 남기지 않는다.
"""
import argparse
import logging
import re
from pathlib import Path
from urllib.parse import quote

import httpx
import pypdfium2 as pdfium
from PIL import Image

from cadset.paths import data_root

log = logging.getLogger(__name__)

MAX_ITEMS = 30
MAX_PAGES_PER_ITEM = 200  # 넘으면 균등 간격으로 뽑는다
MAX_SIDE = 2000
ITEMS_PATH = Path(__file__).with_name("archive_tm_items.txt")
USER_AGENT = "cadset-collector/0.1"

_IDENTIFIER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_PDF_FORMATS = ("Text PDF", "Image Container PDF")
_GOV_PHRASES = (
    "war department", "war dept", "department of defense", "dept. of defense", "government printing office",
    "department of the army", "dept. of the army", "united states army", "united states. army",
    "u.s. army", "u. s. army", "us army",
)
# 앞뒤에 글자가 붙으면 다른 낱말이다("various army"의 "us army" 같은 경우)
_GOV_RE = re.compile(r"(?<![a-z])(?:" + "|".join(re.escape(p) for p in _GOV_PHRASES) + r")(?![a-z])")


def _check_identifier(identifier: str) -> None:
    if not _IDENTIFIER_RE.fullmatch(identifier):
        raise ValueError(f"올바르지 않은 identifier: {identifier!r}")


def is_us_gov_item(metadata: dict) -> bool:
    for field in ("creator", "publisher"):  # contributor는 스캔·기증 기관이라 저작자 근거가 아니다
        value = metadata.get(field)
        for v in value if isinstance(value, list) else [value]:
            if isinstance(v, str) and _GOV_RE.search(" ".join(v.lower().split())):
                return True
    return False


def pick_pdf(files: list[dict]) -> str | None:
    return next((f["name"] for f in files if f.get("format") in _PDF_FORMATS and f.get("name")), None)


def read_items(path: Path) -> list[str]:
    items: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        identifier = re.split(r"\s+#", line, maxsplit=1)[0].strip()
        _check_identifier(identifier)
        if identifier in items:
            raise ValueError(f"{path}: identifier가 두 번 나옴: {identifier}")
        items.append(identifier)
    if len(items) > MAX_ITEMS:
        raise ValueError(f"{path}: 항목이 {len(items)}개로 상한 {MAX_ITEMS}개를 넘음")
    return items


def fetch_item(identifier: str, root: Path, client: httpx.Client) -> Path | None:
    _check_identifier(identifier)
    pdf = root / "raw" / "archive_tm" / f"{identifier}.pdf"
    if pdf.exists():
        return pdf
    part = pdf.with_name(pdf.name + ".part")
    try:
        r = client.get(f"https://archive.org/metadata/{identifier}", follow_redirects=True)
        r.raise_for_status()
        data = r.json()
        meta = data.get("metadata") if isinstance(data, dict) else None
        meta = meta if isinstance(meta, dict) else {}
        if not is_us_gov_item(meta):
            log.warning("미 정부 자료로 확인되지 않아 받지 않음: %s", identifier)
            return None
        files = data.get("files")
        name = pick_pdf(files if isinstance(files, list) else [])
        if name is None:
            log.warning("PDF 파일이 없어 건너뜀: %s", identifier)
            return None
        pdf.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://archive.org/download/{identifier}/{quote(name)}"
        with client.stream("GET", url, follow_redirects=True) as resp:
            resp.raise_for_status()
            with part.open("wb") as f:
                for chunk in resp.iter_bytes():
                    f.write(chunk)
        with part.open("rb") as f:
            if f.read(5) != b"%PDF-":  # 200 응답의 HTML 오류 페이지가 "이미 받은 PDF"로 굳지 않게
                raise ValueError("받은 파일이 PDF가 아님")
        part.replace(pdf)
    except (httpx.HTTPError, ValueError, OSError) as e:  # 한 항목이 실패해도 다음 항목은 계속한다
        log.warning("받지 못함: %s (%s)", identifier, e)
        part.unlink(missing_ok=True)
        return None
    return pdf


def _render_page(page: pdfium.PdfPage) -> Image.Image:
    w, h = page.get_size()
    bitmap = page.render(scale=MAX_SIDE / max(w, h, 1), grayscale=True)
    try:
        im = bitmap.to_pil().convert("L")
    finally:
        bitmap.close()
    im.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)  # 반올림으로 1쪽 넘친 경우만 줄어든다
    return im


def extract_pages(pdf_path: Path, identifier: str, root: Path) -> list[Path]:
    _check_identifier(identifier)
    try:
        pdf = pdfium.PdfDocument(str(pdf_path))
    except (pdfium.PdfiumError, OSError) as e:
        log.warning("PDF를 열지 못함: %s (%s)", identifier, e)
        return []
    out_dir = root / "images" / "archive_tm" / identifier
    out_dir.mkdir(parents=True, exist_ok=True)
    n = len(pdf)
    indices = range(n) if n <= MAX_PAGES_PER_ITEM else [i * n // MAX_PAGES_PER_ITEM for i in range(MAX_PAGES_PER_ITEM)]
    done: list[Path] = []
    try:
        for i in indices:
            out = out_dir / f"{identifier}_p{i + 1:04d}.png"
            if out.exists():
                done.append(out)
                continue
            tmp = out.with_name(out.name + ".tmp")
            page = None
            try:
                page = pdf[i]
                im = _render_page(page)
            except Exception as e:  # 쪽 하나가 깨지는 방식이 너무 많다(손상된 이미지, 미지원 필터, 크기 제한)
                log.warning("쪽을 만들지 못해 건너뜀: %s %d쪽 (%r)", identifier, i + 1, e)
                continue
            finally:
                if page is not None:
                    page.close()
            try:
                im.save(tmp, format="PNG")  # 디스크 오류는 쪽 탓이 아니므로 실행을 멈춘다
                tmp.replace(out)
            except BaseException:
                tmp.unlink(missing_ok=True)
                raise
            done.append(out)
    finally:
        pdf.close()
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Archive.org 미 정부 기술 매뉴얼을 받아 쪽 PNG를 만든다")
    ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    root = data_root()
    counts: dict[str, int] = {}
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=60.0, follow_redirects=True) as client:
        for identifier in read_items(ITEMS_PATH):
            pdf = fetch_item(identifier, root, client)
            counts[identifier] = len(extract_pages(pdf, identifier, root)) if pdf else 0
            print(f"{identifier}: {counts[identifier]}")
    print(f"합계: {sum(counts.values())}")
    empty = [i for i, c in counts.items() if c == 0]
    if empty:
        print("쪽을 얻지 못한 항목: " + ", ".join(empty))
    return 1 if empty else 0


if __name__ == "__main__":
    raise SystemExit(main())
