"""USPTO 주간 특허 등록 아카이브(.tar)에서 도면 PNG와 메타 한 줄을 만든다. 네트워크 접속 없음.

특허 하나가 끝났다는 기록은 meta/uspto.jsonl의 한 줄뿐이다. PNG는 그 줄보다 먼저 쓰고,
줄 없이 남은 PNG는 중단된 실행의 찌꺼기라서 다시 처리할 때 지우고 새로 쓴다.
"""
import argparse
import io
import json
import logging
import re
import shutil
import tarfile
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from PIL import Image

from cadset.paths import data_root
from cadset.taxonomy import IPC_SUBCLASSES

log = logging.getLogger(__name__)

MAX_PER_CLASS = 400  # IPC 서브클래스당 도면 수 상한
MAX_SHEETS_PER_PATENT = 3  # 특허당 앞에서부터 3장
MAX_SIDE = 2000
SOURCE_URL = "https://data.uspto.gov/bulkdata/datasets/ptgrdt"

_SHEET_RE = re.compile(r"-D(\d{5})\.tiff?$", re.IGNORECASE)  # D00000은 표지 대표 이미지라 번호 0으로 걸러진다
_PATENT_NO_RE = re.compile(r"[0-9A-Z]+")


@dataclass(frozen=True)
class PatentMeta:
    patent_no: str
    title: str
    abstract: str
    ipc: str
    files: tuple[str, ...]  # 루트 기준 상대경로


def _text(el: ET.Element | None) -> str:
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def parse_grant_xml(xml: bytes, source: str = "") -> PatentMeta | None:
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        log.warning("XML 파싱 실패 (%s): %s", source, e)
        return None
    patent_no = _text(root.find(".//publication-reference//doc-number"))
    if not _PATENT_NO_RE.fullmatch(patent_no):
        log.warning("특허 번호가 올바르지 않아 건너뜀 (%s): %r", source, patent_no)
        return None
    appl = root.find(".//application-reference")
    if appl is None or appl.get("appl-type") != "utility":
        return None
    ipcr = root.find(".//classifications-ipcr/classification-ipcr")
    if ipcr is None:
        return None
    ipc = "".join(_text(ipcr.find(tag)) for tag in ("section", "class", "subclass"))
    if ipc not in IPC_SUBCLASSES:
        return None
    return PatentMeta(patent_no, _text(root.find(".//invention-title")), _text(root.find(".//abstract")), ipc, ())


def _read_tar(tar_path: Path, status: dict) -> Iterator[tuple[str, bytes]]:
    """ZIP을 하나씩 메모리로 읽어 낸다. status["truncated"]는 순회가 끝난 뒤에 믿을 수 있다."""
    status["truncated"] = True
    try:
        with tarfile.open(tar_path, "r:") as tf:
            for m in tf:
                if not (m.isreg() and m.name.lower().endswith(".zip")):
                    continue
                yield m.name, tf.extractfile(m).read()  # 잘린 ZIP이면 read가 ReadError를 낸다
            # tarfile은 헤더 경계에서 잘려도 조용히 끝난다. 끝 표지(0 블록 둘)가 있어야 온전한 tar다.
            tf.fileobj.seek(tf.offset)
            status["truncated"] = tf.fileobj.read(1024) != bytes(1024)
    except tarfile.TarError as e:
        log.warning("tar 읽기 실패 (%s): %s", tar_path.name, e)


def iter_patent_zips(tar_path: Path) -> Iterator[tuple[str, bytes]]:
    yield from _read_tar(tar_path, {})


def load_meta(root: Path) -> tuple[set[str], dict[str, int]]:
    """meta/uspto.jsonl에서 끝난 특허 번호와 IPC별 도면 수를 읽는다."""
    path = root / "meta" / "uspto.jsonl"
    done: set[str] = set()
    counts: dict[str, int] = {}
    if not path.exists():
        return done, counts
    with path.open(encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            try:
                rec = json.loads(line)
                done.add(rec["patent_no"])
                counts[rec["ipc"]] = counts.get(rec["ipc"], 0) + len(rec["files"])
            except (ValueError, KeyError, TypeError) as e:
                raise ValueError(f"{path}:{n}: 메타 줄을 읽을 수 없음 ({e!r})") from e
    return done, counts


def _decode_sheet(data: bytes) -> Image.Image:
    with Image.open(io.BytesIO(data), formats=("TIFF",)) as im:
        im = im.convert("L")
    im.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)  # 줄이기만 하고 키우지 않는다
    return im


def extract_patent(zip_bytes: bytes, root: Path, counts: dict[str, int], bulk_file: str,
                   zip_name: str = "") -> PatentMeta | None:
    try:
        z = zipfile.ZipFile(io.BytesIO(zip_bytes))
        names = z.namelist()
        xml_name = next((n for n in names if n.lower().endswith(".xml")), None)
        if xml_name is None:
            log.warning("XML 없는 ZIP을 건너뜀: %s", zip_name)
            return None
        meta = parse_grant_xml(z.read(xml_name), zip_name)
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError) as e:
        log.warning("읽을 수 없는 ZIP을 건너뜀: %s (%s)", zip_name, e)
        return None
    if meta is None or meta.patent_no in load_meta(root)[0]:
        return None
    remaining = MAX_PER_CLASS - counts.get(meta.ipc, 0)
    if remaining <= 0:
        return None
    sheets: dict[int, str] = {}
    for n in names:
        m = _SHEET_RE.search(n.rsplit("/", 1)[-1])
        if m and int(m.group(1)) >= 1:
            sheets.setdefault(int(m.group(1)), n)
    chosen = sorted(sheets)[: min(MAX_SHEETS_PER_PATENT, remaining)]
    if not chosen:
        return None
    out_dir = root / "images" / "uspto" / meta.patent_no
    if out_dir.exists():
        try:
            shutil.rmtree(out_dir)  # 줄 없이 남은 이전 실행의 PNG
        except OSError as e:
            log.warning("이전 폴더를 지우지 못해 특허를 건너뜀: %s (%r)", out_dir, e)
            return None
    out_dir.mkdir(parents=True)
    files: list[str] = []
    for num in chosen:
        out = out_dir / f"{meta.patent_no}-D{num:02d}.png"
        try:
            im = _decode_sheet(z.read(sheets[num]))
        except Exception as e:  # TIFF 하나가 깨지는 방식이 너무 많다(잘림, 미지원 압축, Pillow 크기 제한)
            log.warning("도면을 읽지 못해 건너뜀: %s / %s (%r)", zip_name or meta.patent_no, sheets[num], e)
            continue
        im.save(out, format="PNG")  # 디스크 오류는 도면 탓이 아니므로 실행을 멈춘다
        files.append(out.relative_to(root).as_posix())
    if not files:
        out_dir.rmdir()
        return None
    meta = PatentMeta(meta.patent_no, meta.title, meta.abstract, meta.ipc, tuple(files))
    record = {"patent_no": meta.patent_no, "title": meta.title, "abstract": meta.abstract, "ipc": meta.ipc,
              "files": list(files), "source_url": SOURCE_URL, "bulk_file": bulk_file}
    meta_path = root / "meta" / "uspto.jsonl"
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    with meta_path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")  # 커밋 기록: PNG를 다 쓴 뒤 한 번에
    counts[meta.ipc] = counts.get(meta.ipc, 0) + len(files)
    return meta


def _sweep_orphans(root: Path, done: set[str]) -> None:
    """메타 줄이 없는 images/uspto/* 폴더(중단된 실행의 찌꺼기)를 지운다."""
    img = root / "images" / "uspto"
    dirs = [d for d in img.iterdir() if d.is_dir()] if img.is_dir() else []
    meta_path = root / "meta" / "uspto.jsonl"
    if dirs and not meta_path.exists():
        raise RuntimeError(f"{meta_path} 가 없는데 {img} 에 폴더가 있어 지우지 않고 멈춤")
    orphans = sorted((d for d in dirs if d.name not in done), key=lambda d: d.name)
    removed = []
    for d in orphans:
        try:
            shutil.rmtree(d)
            removed.append(d.name)
        except OSError as e:
            log.warning("고아 폴더를 지우지 못함: %s (%s)", d, e)
    if removed:
        log.warning("메타 줄 없는 고아 폴더 %d개를 지움: %s", len(removed), ", ".join(removed[:5]))


def process_tar(tar_path: Path, root: Path, counts: dict[str, int]) -> tuple[int, bool]:
    status: dict = {}
    zips = extracted = 0
    for name, data in _read_tar(tar_path, status):
        zips += 1
        if extract_patent(data, root, counts, tar_path.name, name) is not None:
            extracted += 1
    log.info("%s: ZIP %d개를 읽고 특허 %d건을 새로 추출함", tar_path.name, zips, extracted)
    return extracted, status["truncated"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="USPTO 주간 tar에서 특허 도면을 수집한다")
    ap.add_argument("--tar", action="append", type=Path, default=[], help="여러 번 줄 수 있다")
    args = ap.parse_args(argv)
    for tar in args.tar:
        if not tar.is_file():
            ap.error(f"--tar 파일이 없음: {tar}")
    logging.basicConfig(level=logging.INFO)
    root = data_root()
    raw = root / "raw" / "uspto"
    tars = args.tar or sorted(raw.glob("*.tar"), key=lambda p: p.name)
    if not tars:
        print(f"처리할 tar가 없습니다. USPTO 주간 파일(.tar)을 {raw} 에 넣어 주세요.")
        return 1
    done, counts = load_meta(root)
    _sweep_orphans(root, done)
    truncated = []
    for tar in tars:
        _, cut = process_tar(tar, root, counts)
        if cut:
            truncated.append(tar.name)
    for ipc in IPC_SUBCLASSES:
        print(f"{ipc}: {counts.get(ipc, 0)}")
    print(f"합계: {sum(counts.get(ipc, 0) for ipc in IPC_SUBCLASSES)}")
    if truncated:
        print("잘린 tar(다시 받아야 함): " + ", ".join(truncated))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
