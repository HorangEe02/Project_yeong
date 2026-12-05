"""수집기가 데이터 루트에 남긴 폴더를 훑어 manifest.csv 하나로 만든다.

학습과 색인은 매니페스트에 없는 파일을 거부하고 라이선스도 여기서 정해지므로, 훑기는 엄격하다.
설명되지 않는 파일은 조용히 넣지 않고 문제로 모아, 트리를 다 본 뒤 한 번에 ManifestError로 올린다.
"""
import argparse
import json
import logging
import re
import sys
from collections import Counter
from pathlib import Path

from cadset.manifest import ALLOWED_LICENSE, ManifestError, ManifestRow, SPLITS, validate_manifest, write_manifest
from cadset.paths import data_root, regions_rel
from cadset.sources import archive_tm
from cadset.sources.kaggle_sets import EXPECTED_LICENSE
from cadset.split import assign_splits
from cadset.taxonomy import CATEGORIES, category_for

log = logging.getLogger(__name__)

IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"})
MAX_PROBLEM_LINES = 50
NO_LABEL = "(라벨 없음)"


def _find_images(root: Path, source: str) -> list[Path]:
    """source 폴더 안의 이미지(하위 폴더 포함)를 상대경로 순으로. 다른 확장자는 개수와 앞부분만 경고한다."""
    base = root / "images" / source
    files = sorted((p for p in base.rglob("*") if p.is_file()), key=lambda p: p.relative_to(root).as_posix())
    others = [p for p in files if p.suffix.lower() not in IMAGE_SUFFIXES]
    if others:
        names = ", ".join(p.name for p in others[:3])
        log.warning("%s: 이미지가 아닌 파일 %d개는 건너뜀 (%s%s)", source, len(others), names, ", ..." if len(others) > 3 else "")
    return [p for p in files if p.suffix.lower() in IMAGE_SUFFIXES]


def _rel(root: Path, p: Path) -> str:
    return p.relative_to(root).as_posix()


def _scan_uspto(root: Path, problems: list[str]) -> list[ManifestRow]:
    images = {_rel(root, p) for p in _find_images(root, "uspto")}
    meta = root / "meta" / "uspto.jsonl"
    if not meta.is_file():
        if images:
            problems.append(f"uspto: 이미지 {len(images)}개가 있는데 meta/uspto.jsonl이 없음")
        return []
    owner: dict[str, dict] = {}  # 이미지 경로 -> 그 이미지를 나열한 레코드
    patents: set[str] = set()
    with open(meta, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            where = f"meta/uspto.jsonl:{n}"
            try:
                rec = json.loads(line)
                patent, ipc, url, files = rec["patent_no"], rec["ipc"], rec["source_url"], rec["files"]
                if not (isinstance(patent, str) and isinstance(ipc, str) and isinstance(url, str)
                        and isinstance(files, list) and all(isinstance(x, str) for x in files)):
                    raise TypeError("patent_no, ipc, source_url은 문자열, files는 문자열 목록이어야 함")
            except (ValueError, KeyError, TypeError) as e:
                problems.append(f"{where}: 읽을 수 없는 줄 ({e!r})")
                continue
            if patent in patents:
                problems.append(f"{where}: patent_no가 두 번 나옴: {patent}")
                continue
            patents.add(patent)
            for rel in files:
                if rel not in images:
                    problems.append(f"{where}: 나열된 파일이 images/uspto 아래에 없음: {rel}")
                elif rel in owner:
                    problems.append(f"{where}: 파일이 두 레코드에 나열됨: {rel}")
                else:
                    owner[rel] = rec
    rows = []
    for rel in sorted(images):
        rec = owner.get(rel)
        if rec is None:
            problems.append(f"{rel}: meta/uspto.jsonl의 어느 레코드에도 없음")
            continue
        try:
            category = category_for("uspto", rec["ipc"])
        except KeyError:
            problems.append(f"{rel}: 특허 {rec['patent_no']}의 IPC {rec['ipc']!r}를 모름")
            continue
        rows.append(ManifestRow(rel, "uspto", rec["patent_no"], rec["source_url"], ALLOWED_LICENSE["uspto"],
                                rec["ipc"], category, "train", rec["patent_no"], ""))
    return rows


def _scan_archive_tm(root: Path, problems: list[str]) -> list[ManifestRow]:
    items = set(archive_tm.read_items(archive_tm.ITEMS_PATH))  # 감사한 목록이 PD의 근거다
    unlisted: set[str] = set()
    rows = []
    for p in _find_images(root, "archive_tm"):
        rel = _rel(root, p)
        parts = p.relative_to(root / "images" / "archive_tm").parts
        m = len(parts) == 2 and re.fullmatch(re.escape(parts[0]) + r"_p(\d{4,})\.png", parts[1])
        if not m:
            problems.append(f"{rel}: images/archive_tm/{{identifier}}/{{identifier}}_p0000.png 꼴이 아님")
            continue
        ident = parts[0]
        if ident not in items:
            unlisted.add(ident)
            continue
        rows.append(ManifestRow(rel, "archive_tm", f"{ident}#p{int(m.group(1))}", f"https://archive.org/details/{ident}",
                                ALLOWED_LICENSE["archive_tm"], "", category_for("archive_tm", ""), "train", ident, ""))
    for ident in sorted(unlisted):
        problems.append(f"images/archive_tm/{ident}: {archive_tm.ITEMS_PATH.name}에 없는 identifier")
    return rows


def _scan_kaggle(root: Path, source: str, problems: list[str]) -> list[ManifestRow]:
    images = _find_images(root, source)
    if not images:
        return []
    meta = root / "meta" / f"{source}.json"
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
        slug, count = data["slug"], data["files"]
        if not (isinstance(slug, str) and slug and isinstance(count, int) and not isinstance(count, bool)):
            raise TypeError("slug는 문자열, files는 정수여야 함")
    except (OSError, ValueError, KeyError, TypeError) as e:
        problems.append(f"meta/{source}.json: 읽을 수 없음 ({e!r})")
        return []
    if count != len(images):
        problems.append(f"meta/{source}.json: files={count}인데 이미지는 {len(images)}개")
    if data.get("license") != EXPECTED_LICENSE[source]:
        problems.append(f"meta/{source}.json: 기록된 라이선스 {data.get('license')!r}가 기대({EXPECTED_LICENSE[source]})와 다름")
    rows = []
    for p in images:
        rel = p.relative_to(root / "images" / source).as_posix()
        rows.append(ManifestRow(_rel(root, p), source, f"{slug}/{rel}", f"https://www.kaggle.com/datasets/{slug}",
                                ALLOWED_LICENSE[source], "", category_for(source, ""), "train", rel, ""))
    return rows


def _check_coco(root: Path, source: str, pngs: set[str], problems: list[str]) -> None:
    """영역 라벨 파일이 합성 PNG를 빠짐없이, 그리고 그것만 나열하는지."""
    rel = regions_rel(source)
    coco = rel.as_posix()
    try:
        names = {im["file_name"] for im in json.loads((root / rel).read_text(encoding="utf-8"))["images"]}
    except FileNotFoundError:
        problems.append(f"{coco}: 합성 이미지 {len(pngs)}개가 있는데 파일이 없음")
        return
    except (OSError, ValueError, KeyError, TypeError) as e:
        problems.append(f"{coco}: 읽을 수 없음 ({e!r})")
        return
    for rel in sorted(pngs - names):
        problems.append(f"{rel}: {coco}에 없음")
    for rel in sorted(names - pngs):
        problems.append(f"{coco}: 없는 합성 이미지를 나열함: {rel}")


def _scan_synth(root: Path, problems: list[str], source: str = "synth") -> list[ManifestRow]:
    images = _find_images(root, source)
    if images:
        _check_coco(root, source, {_rel(root, p) for p in images}, problems)
    unit, kind = ("family", "부품 유형") if source == "synth" else ("preset", "배치 프리셋")
    rows = []
    for p in images:
        rel = _rel(root, p)
        parts = p.relative_to(root / "images" / source).parts
        if len(parts) != 2 or p.suffix != ".png":
            problems.append(f"{rel}: images/{source}/{{{unit}}}/{{sample_id}}.png 꼴이 아님")
            continue
        family, sample = parts[0], p.stem
        dxf = f"dxf/{source}/{family}/{sample}.dxf"
        if not (root / dxf).is_file():
            problems.append(f"{rel}: 짝이 되는 {dxf}가 없음")
            continue
        try:
            category = category_for(source, family)
        except KeyError:
            problems.append(f"{rel}: 합성 {kind} {family!r}를 모름")
            continue
        rows.append(ManifestRow(rel, source, sample, "", ALLOWED_LICENSE[source], family, category, "train", sample, dxf))
    return rows


def scan(root: Path) -> list[ManifestRow]:
    images = root / "images"
    if not images.is_dir():
        return []
    problems: list[str] = []
    rows: list[ManifestRow] = []
    scanners = {
        "uspto": lambda: _scan_uspto(root, problems),
        "archive_tm": lambda: _scan_archive_tm(root, problems),
        "kaggle_2d": lambda: _scan_kaggle(root, "kaggle_2d", problems),
        "kaggle_airbag": lambda: _scan_kaggle(root, "kaggle_airbag", problems),
        "synth": lambda: _scan_synth(root, problems),
        "synth_layout": lambda: _scan_synth(root, problems, "synth_layout"),
        "synth_layout_ood": lambda: _scan_synth(root, problems, "synth_layout_ood"),
    }
    for entry in sorted(images.iterdir()):
        if not entry.is_dir():
            problems.append(f"images/{entry.name}: images 바로 아래에는 출처 폴더만 둘 수 있음")
        elif entry.name not in ALLOWED_LICENSE:
            problems.append(f"images/{entry.name}: 허용된 출처가 아님 ({', '.join(ALLOWED_LICENSE)})")
        else:
            rows += scanners[entry.name]()
    if problems:
        raise ManifestError("\n".join(problems))
    return sorted(rows, key=lambda r: r.path)


def build(root: Path, seed: int = 42) -> list[ManifestRow]:
    rows = scan(root)
    if not rows:
        raise ManifestError(f"no images found under {root / 'images'}")
    rows = assign_splits(rows, seed)
    validate_manifest(rows, root, CATEGORIES)
    write_manifest(rows, root)
    return rows


def _table(header: list[str], body: list[list[str]]) -> str:
    cells = [header] + body
    widths = [max(len(c) for c in col) for col in zip(*cells)]
    return "\n".join(c[0].ljust(widths[0]) + "  " + "  ".join(v.rjust(w) for v, w in zip(c[1:], widths[1:])) for c in cells)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="수집한 이미지를 훑어 manifest.csv를 만든다")
    ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    root = data_root()
    try:
        rows = build(root)
    except ManifestError as e:
        lines = str(e).splitlines()
        print("\n".join(lines[:MAX_PROBLEM_LINES]), file=sys.stderr)
        print(f"문제 모두 {len(lines)}건" + (f" (앞 {MAX_PROBLEM_LINES}건만 표시)" if len(lines) > MAX_PROBLEM_LINES else ""), file=sys.stderr)
        return 1
    by_source = Counter((r.source, r.split) for r in rows)
    body = []
    for s in sorted({r.source for r in rows}):
        counts = [by_source[(s, sp)] for sp in SPLITS]
        body.append([s, *map(str, counts), str(sum(counts))])
    totals = [sum(by_source[(s, sp)] for s in {r.source for r in rows}) for sp in SPLITS]
    body.append(["합계", *map(str, totals), str(sum(totals))])
    print(_table(["source", *SPLITS, "total"], body))
    print()
    by_cat = Counter((r.category, r.split) for r in rows)
    body = []
    for c in sorted({r.category for r in rows}, key=lambda c: (c == "", c)):
        counts = [by_cat[(c, sp)] for sp in SPLITS]
        body.append([c or NO_LABEL, str(sum(counts)), *map(str, counts)])
    print(_table(["category", "total", *SPLITS], body))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
