"""YOLO 형식 학습기가 읽는 폴더 구조로 데이터를 내보낸다. 학습기 자체는 이 패키지 밖에 있다."""
import argparse
import json
import shutil
from pathlib import Path, PurePosixPath

from cadset.manifest import ManifestIndex
from evalkit.regions import RegionIndex, load_eval_image
from evalkit.runs import use_utf8_stdout

SPLITS = ("train", "val", "test")


def flat_name(path: str) -> str:
    return path.removeprefix("images/").replace("/", "__")


def _prepare(out_dir: Path) -> None:
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"비어 있지 않은 출력 폴더: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)


def _write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def export_cls(index: ManifestIndex, regions: RegionIndex | None, out_dir: Path) -> dict[str, int]:
    out_dir = Path(out_dir)
    _prepare(out_dir)
    counts = dict.fromkeys(SPLITS, 0)
    files: dict[str, str] = {}
    for row in index.select(labeled=True):
        rel = f"{row.split}/{row.category}/{flat_name(row.path)}"
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        load_eval_image(row, index.root, regions).save(dest, format="PNG")
        files[rel] = row.path
        counts[row.split] += 1
    _write_json(out_dir / "files.json", files)
    _write_json(out_dir / "class_names.json", sorted({r.category for r in index.select(labeled=True)}))
    return counts


def export_det(index: ManifestIndex, regions: RegionIndex, out_dir: Path, source: str | None = None) -> dict[str, int]:
    out_dir = Path(out_dir)
    _prepare(out_dir)
    names = regions.class_names()
    counts = dict.fromkeys(SPLITS, 0)
    files: dict[str, str] = {}
    for row in index.rows:
        if row.path not in regions or (source is not None and row.source != source):
            continue
        flat = flat_name(row.path)
        rel = f"images/{row.split}/{flat}"
        (out_dir / "images" / row.split).mkdir(parents=True, exist_ok=True)
        (out_dir / "labels" / row.split).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(index.abspath(row), out_dir / rel)
        width, height = regions.size(row.path)
        lines = [f"{names.index(n)} {(x + w / 2) / width:.6f} {(y + h / 2) / height:.6f} {w / width:.6f} {h / height:.6f}\n"
                 for n, (x, y, w, h) in regions.boxes(row.path)]
        (out_dir / "labels" / row.split / f"{PurePosixPath(flat).stem}.txt").write_text("".join(lines), encoding="utf-8")
        files[rel] = row.path
        counts[row.split] += 1
    _write_json(out_dir / "files.json", files)
    yaml_lines = [f"path: {json.dumps(out_dir.resolve().as_posix(), ensure_ascii=False)}",
                  "train: images/train", "val: images/val", "test: images/test", f"nc: {len(names)}", "names:"]
    yaml_lines += [f"  {i}: {n}" for i, n in enumerate(names)]
    (out_dir / "dataset.yaml").write_text("\n".join(yaml_lines) + "\n", encoding="utf-8")
    return counts


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="YOLO 형식 데이터 내보내기")
    ap.add_argument("--task", choices=("cls", "det"), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--source", help="det에서 이 출처의 이미지만 내보냄")
    args = ap.parse_args(argv)
    if args.task == "cls" and args.source is not None:
        ap.error("--source는 --task det에서만 쓴다")
    index = ManifestIndex.load()
    if args.task == "cls":
        try:
            regions = RegionIndex.load(index.root)
        except FileNotFoundError:
            regions = None
        counts = export_cls(index, regions, args.out)
    else:
        counts = export_det(index, RegionIndex.load(index.root), args.out, args.source)
    print(" ".join(f"{s}={n}" for s, n in counts.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
