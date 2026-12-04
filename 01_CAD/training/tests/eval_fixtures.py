import json
from pathlib import Path

from PIL import Image

from cadset.manifest import ALLOWED_LICENSE, ManifestIndex, ManifestRow, write_manifest
from cadset.synth.generate import COCO_REL, generate_one, write_coco
from cadset.taxonomy import category_for


def make_index(tmp_path, specs: list[tuple[str, str, str]]) -> ManifestIndex:
    """specs: (source, raw_label, split). 행마다 8x8 PNG와 고유한 그룹."""
    root = Path(tmp_path)
    rows, meta = [], []
    for i, (source, raw_label, split) in enumerate(specs):
        sid = f"{source}_{i:04d}"
        rel = f"images/{source}/{raw_label or 'none'}/{sid}.png"
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 8), (i % 256, 50, 50)).save(root / rel)
        rows.append(ManifestRow(rel, source, sid, "", ALLOWED_LICENSE[source], raw_label,
                                category_for(source, raw_label), split, sid, ""))
        if source == "uspto":
            meta.append({"patent_no": sid, "title": f"title {i}", "abstract": f"abstract {i}", "ipc": raw_label,
                         "files": [rel], "source_url": "", "bulk_file": ""})
    if meta:
        (root / "meta").mkdir(exist_ok=True)
        (root / "meta" / "uspto.jsonl").write_text("".join(json.dumps(m) + "\n" for m in meta), encoding="utf-8")
    write_manifest(rows, root)
    return ManifestIndex.load(root)


def make_synth_index(tmp_path, specs: list[tuple[str, str]], px_long_side: int = 600) -> ManifestIndex:
    """specs: (family, split). 진짜 생성기로 표본과 COCO를 만든다. id와 시드는 specs 위치에서 정한다."""
    root = Path(tmp_path)
    samples = [generate_one(f"{family}_{i:05d}", family, seed=i, root=root, px_long_side=px_long_side)
               for i, (family, _) in enumerate(specs)]
    write_coco(samples, root / COCO_REL, root)
    rows = [ManifestRow(s.png_path.relative_to(root).as_posix(), "synth", s.sample_id, "", ALLOWED_LICENSE["synth"],
                        s.family, category_for("synth", s.family), split, s.sample_id,
                        s.dxf_path.relative_to(root).as_posix())
            for s, (_, split) in zip(samples, specs)]
    write_manifest(rows, root)
    return ManifestIndex.load(root)
