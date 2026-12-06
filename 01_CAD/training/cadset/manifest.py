import csv
from dataclasses import astuple, dataclass, fields
from pathlib import Path, PurePosixPath, PureWindowsPath

from cadset.paths import data_root
from cadset.taxonomy import CATEGORIES

ALLOWED_LICENSE: dict[str, str] = {
    "uspto": "PD",
    "archive_tm": "PD",
    "kaggle_2d": "CC0",
    "kaggle_airbag": "CC-BY-4.0",
    "synth": "own",
    "synth_layout": "own",
    "synth_layout_ood": "own",
}
BANNED_MARKERS: tuple[str, ...] = ("misumi", "grabcad", "partcommunity", "nsk")
SPLITS: tuple[str, ...] = ("train", "val", "test")

MANIFEST_NAME = "manifest.csv"


@dataclass(frozen=True)
class ManifestRow:
    path: str  # 루트 기준 POSIX 상대경로
    source: str  # ALLOWED_LICENSE의 키
    source_id: str  # 특허 번호, "{identifier}#p{page}", "{slug}/{file}", 합성 sample_id
    source_url: str
    license: str
    raw_label: str  # IPC 서브클래스, 합성 부품 유형, 없으면 ""
    category: str  # 분류 헤드 클래스, 없으면 ""
    split: str  # SPLITS 중 하나
    group: str  # 분할 묶음 키
    dxf_path: str  # 합성만, 없으면 ""


class ManifestError(ValueError):
    pass


def write_manifest(rows: list[ManifestRow], root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    out = root / MANIFEST_NAME
    tmp = out.with_name(out.name + ".tmp")  # 중단된 쓰기가 잘린 매니페스트를 남기지 않게
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow([c.name for c in fields(ManifestRow)])
            w.writerows(astuple(r) for r in rows)
        tmp.replace(out)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return out


def read_manifest(root: Path) -> list[ManifestRow]:
    path = root / MANIFEST_NAME
    names = [c.name for c in fields(ManifestRow)]
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None:
            raise ManifestError(f"{path}: empty file")
        if header != names:
            raise ManifestError(f"{path}: header {header!r} != {names!r}")
        rows = []
        for cells in reader:
            if len(cells) != len(names):
                raise ManifestError(f"{path}:{reader.line_num}: {len(cells)} cells, expected {len(names)}")
            rows.append(ManifestRow(*cells))
    return rows


def _bad_relpath(p: str) -> str | None:
    """Return the reason p is not a relative POSIX path, or None."""
    if "\\" in p:
        return "backslash in path"
    if PurePosixPath(p).is_absolute() or PureWindowsPath(p).is_absolute():
        return "absolute path"
    if PureWindowsPath(p).drive:
        return "drive in path"
    if ".." in PurePosixPath(p).parts:
        return "'..' segment in path"
    return None


def validate_manifest(rows: list[ManifestRow], root: Path, categories: frozenset[str]) -> None:
    problems: list[str] = []
    seen: set[str] = set()
    group_split: dict[tuple[str, str], str] = {}

    def check_file(row: ManifestRow, rel: str, what: str) -> None:
        bad = _bad_relpath(rel)
        if bad:
            problems.append(f"{row.path}: {what}: {bad}")
        elif not (root / rel).is_file():
            problems.append(f"{row.path}: {what} file not found: {rel}")

    for r in rows:
        if r.source not in ALLOWED_LICENSE:
            problems.append(f"{r.path}: unknown source {r.source!r}")
        else:
            if r.license != ALLOWED_LICENSE[r.source]:
                problems.append(
                    f"{r.path}: license {r.license!r} != {ALLOWED_LICENSE[r.source]!r} for source {r.source!r}"
                )
            if not r.path.startswith(f"images/{r.source}/"):
                problems.append(f"{r.path}: not under images/{r.source}/")
        for field, value in (("path", r.path), ("source_url", r.source_url)):
            low = value.lower()
            for m in BANNED_MARKERS:
                if m in low:
                    problems.append(f"{r.path}: banned marker {m!r} in {field}")
        if r.path in seen:
            problems.append(f"{r.path}: duplicate path")
        seen.add(r.path)
        check_file(r, r.path, "path")
        if r.split not in SPLITS:
            problems.append(f"{r.path}: bad split {r.split!r}")
        else:
            first = group_split.setdefault((r.source, r.group), r.split)
            if first != r.split:
                problems.append(
                    f"{r.path}: group {r.group!r} of source {r.source!r} in both {first!r} and {r.split!r}"
                )
        if r.category and r.category not in categories:
            problems.append(f"{r.path}: unknown category {r.category!r}")
        if r.dxf_path:
            check_file(r, r.dxf_path, "dxf_path")

    if problems:
        raise ManifestError("\n".join(problems))


class ManifestIndex:
    def __init__(self, root: Path, rows: list[ManifestRow]):
        self.root = root
        self.rows = rows
        self._by_path = {r.path: r for r in rows}

    @classmethod
    def load(cls, root: Path | None = None) -> "ManifestIndex":
        root = data_root() if root is None else Path(root)
        rows = read_manifest(root)
        validate_manifest(rows, root, CATEGORIES)
        return cls(root, rows)

    def select(
        self, source: str | None = None, split: str | None = None, labeled: bool | None = None
    ) -> list[ManifestRow]:
        return [
            r
            for r in self.rows
            if (source is None or r.source == source)
            and (split is None or r.split == split)
            and (labeled is None or bool(r.category) == labeled)
        ]

    def require(self, path: Path | str) -> ManifestRow:
        s = str(path).replace("\\", "/")
        if PureWindowsPath(s).is_absolute() or PurePosixPath(s).is_absolute():
            try:
                s = Path(path).resolve().relative_to(self.root.resolve()).as_posix()
            except ValueError:
                raise ManifestError(f"not under data root: {path}") from None
        row = self._by_path.get(s)
        if row is None:
            raise ManifestError(f"not in manifest: {path}")
        return row

    def abspath(self, row: ManifestRow) -> Path:
        return self.root / row.path
