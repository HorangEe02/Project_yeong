"""HUPD(Hugging Face의 미국 특허 말뭉치) tar.gz를 받아 14개 IPC 서브클래스의 제목·초록만 남긴다.

tar는 디스크에 풀지 않고 흘려 읽는다. 어떤 멤버도 파일로 쓰지 않으며, 쓰는 것은
meta/hupd.jsonl과 meta/hupd.source.json 둘뿐이고 임시 이름으로 쓴 뒤 바꾼다.
"""
import argparse
import hashlib
import json
import os
import sys
import tarfile
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from cadset.paths import data_root
from cadset.taxonomy import IPC_SUBCLASSES, category_for

REPO = "HUPD/hupd"
REVISION = "f570a84b03663180b6034c1f7f4c15864f94385e"
LICENSE = "CC-BY-SA-4.0"
BASE_FILES: tuple[str, ...] = ("data/sample-jan-2016.tar.gz", "data/2018.tar.gz")
EXTRA_FILE = "data/2017.tar.gz"
RAW_REL = Path("raw") / "hupd"
META_REL = Path("meta") / "hupd.jsonl"
SOURCE_REL = Path("meta") / "hupd.source.json"
MAX_PER_SUBCLASS = 300
MIN_PER_SUBCLASS = 30
MIN_ABSTRACT_CHARS = 50
MAX_MEMBER_BYTES = 20 * 1024 * 1024
PROGRESS_EVERY = 20_000
SKIP_KEYS = ("bad_json", "oversize", "not_json_file", "other_ipc", "no_text", "duplicate")


def fetch(root: Path, files: tuple[str, ...] = BASE_FILES) -> list[Path]:
    import huggingface_hub

    return [
        Path(huggingface_hub.hf_hub_download(
            repo_id=REPO, repo_type="dataset", filename=f, revision=REVISION, local_dir=root / RAW_REL))
        for f in files
    ]


def read_tar(tar_path: Path, skipped: Counter | None = None) -> Iterator[tuple[str, bytes]]:
    with tarfile.open(tar_path, "r|gz") as tf:
        for m in tf:
            if not m.isfile():
                continue
            if not m.name.endswith(".json"):
                if skipped is not None:
                    skipped["not_json_file"] += 1
            elif m.size > MAX_MEMBER_BYTES:
                if skipped is not None:
                    skipped["oversize"] += 1
            else:
                yield m.name, tf.extractfile(m).read()


def _clean(s: str) -> str:
    return " ".join(s.split())


def _parse(data: bytes) -> tuple[str, dict] | str:
    """통과하면 (출원 번호, 레코드), 걸리면 skipped 키를 돌려준다."""
    try:
        d = json.loads(data)
    except (ValueError, RecursionError):
        return "bad_json"
    app = d.get("application_number") if isinstance(d, dict) else None
    if isinstance(app, bool) or not isinstance(app, (str, int)) or app == "":
        return "bad_json"
    ipc = d.get("main_ipcr_label")
    if not isinstance(ipc, str) or ipc[:4] not in IPC_SUBCLASSES:
        return "other_ipc"
    title, abstract = d.get("title"), d.get("abstract")
    if not isinstance(title, str) or not isinstance(abstract, str):
        return "no_text"
    title, abstract = _clean(title), _clean(abstract)
    if not title or len(abstract) < MIN_ABSTRACT_CHARS:
        return "no_text"
    filing = d.get("filing_date")
    return str(app), {"title": title, "abstract": abstract, "ipc": ipc,
                      "filing_date": filing if isinstance(filing, str) else ""}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def extract(root: Path, tars: list[Path], max_per_subclass: int = MAX_PER_SUBCLASS) -> dict:
    skipped: Counter = Counter()
    found: dict[str, dict] = {}  # 출원 번호 -> 레코드, 먼저 남긴 것이 이긴다
    members = 0
    for tar in tars:
        for _, data in read_tar(tar, skipped):
            members += 1
            if members % PROGRESS_EVERY == 0:
                print(f"{members}개 멤버 읽음, {len(found)}건 남김")
            parsed = _parse(data)
            if isinstance(parsed, str):
                skipped[parsed] += 1
            elif parsed[0] in found:
                skipped["duplicate"] += 1
            else:
                found[parsed[0]] = {**parsed[1], "file": tar.name}

    by_sub: dict[str, list[str]] = {s: [] for s in IPC_SUBCLASSES}
    for app, rec in found.items():
        by_sub[rec["ipc"][:4]].append(app)
    kept_ids: list[str] = []
    for apps in by_sub.values():
        apps.sort(key=lambda a: hashlib.sha256(a.encode("utf-8")).hexdigest())
        kept_ids += apps[:max_per_subclass]

    out = [{"doc_id": f"hupd:{a}", "title": found[a]["title"], "abstract": found[a]["abstract"],
            "ipc": found[a]["ipc"], "filing_date": found[a]["filing_date"], "file": found[a]["file"]}
           for a in kept_ids]
    out.sort(key=lambda r: r["doc_id"])
    stats = {
        "dataset": REPO, "revision": REVISION, "license": LICENSE,
        "files": {t.name: {"bytes": t.stat().st_size, "sha256": _sha256_file(t)} for t in tars},
        "max_per_subclass": max_per_subclass, "min_abstract_chars": MIN_ABSTRACT_CHARS,
        "seen": {s: len(a) for s, a in by_sub.items()},
        "kept": {s: min(len(a), max_per_subclass) for s, a in by_sub.items()},
        "skipped": {k: skipped[k] for k in SKIP_KEYS},
    }
    (root / META_REL).parent.mkdir(parents=True, exist_ok=True)
    _write_atomic(root / META_REL, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out))
    _write_atomic(root / SOURCE_REL, json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    return stats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="HUPD 특허 제목·초록 말뭉치를 받아 meta/hupd.jsonl을 만든다")
    ap.add_argument("--fetch", action="store_true", help="tar.gz를 받는다")
    ap.add_argument("--with-2017", action="store_true", help="--fetch와 함께: 2017년 tar도 받는다")
    ap.add_argument("--extract", action="store_true", help="받은 tar를 읽어 meta/hupd.jsonl을 만든다")
    args = ap.parse_args(argv)
    if not (args.fetch or args.extract):
        ap.error("--fetch나 --extract 중 하나는 줘야 한다")
    if args.with_2017 and not args.fetch:
        ap.error("--with-2017은 --fetch와 같이 쓴다")
    root = data_root()
    if args.fetch:
        fetch(root, BASE_FILES + (EXTRA_FILE,) if args.with_2017 else BASE_FILES)
    if not args.extract:
        return 0
    tars = sorted((root / RAW_REL / "data").glob("*.tar.gz"), key=lambda p: p.name)
    if not tars:
        print("no tar under raw/hupd/data (run --fetch first)", file=sys.stderr)
        return 2
    stats = extract(root, tars)
    for s in sorted(IPC_SUBCLASSES):
        print(f"{s} {category_for('uspto', s)} 본 {stats['seen'][s]} 남김 {stats['kept'][s]}")
    under = [f"{s}({k})" for s, k in sorted(stats["kept"].items()) if k < MIN_PER_SUBCLASS]
    print(f"합계 {sum(stats['kept'].values())}건, {MIN_PER_SUBCLASS}건 미만: {', '.join(under) or '없음'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
