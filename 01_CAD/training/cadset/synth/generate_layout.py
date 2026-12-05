"""배치를 흔든 합성 도면 = DXF + PNG + 영역 라벨. 출처마다 COCO 하나.

python -m cadset.synth.generate_layout --per-preset 400 --ood-per-preset 100 --seed 0 [--root PATH] [--overwrite]
"""

import argparse
import random
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from cadset.paths import data_root, regions_rel
from cadset.synth.generate import ITEM_NAMES, MATERIALS, PARTS_TABLE_PROB, SynthSample, _render, new_document, write_coco
from cadset.synth.layout import LAYOUTS, draw_notes, draw_parts, draw_title, place
from cadset.synth.parts import draw_views, place_views
from cadset.synth.sheet import LAYER_DIM, draw_frame
from cadset.taxonomy import LAYOUT_OOD_PRESETS, LAYOUT_PRESETS, SYNTH_FAMILIES

PLAIN_VIEW_PROB = 0.3
NOTES_PROB = 0.5
DEGRADE_PROB = 0.5

_PRESETS = {"synth_layout": LAYOUT_PRESETS, "synth_layout_ood": LAYOUT_OOD_PRESETS}
_ATTEMPTS = 20
_OOD_SEED_OFFSET = 1_000_000


def _cell(column: str, item: int, rng: random.Random) -> str:
    if column in ("ITEM", "NO"):
        return str(item)
    if column in ("DESCRIPTION", "PART NAME"):
        return rng.choice(ITEM_NAMES)
    if column == "MATERIAL":
        return rng.choice(MATERIALS)
    if column == "QTY":
        return str(rng.randint(1, 8))
    if column == "PART NO":
        return f"P-{rng.randint(1000, 9999)}"
    return ""  # REMARKS


def degrade_image(img: Image.Image, rng: random.Random) -> Image.Image:
    """종이 바탕 225~255, 잉크 0~60으로 옅게, 드문 얼룩 200~2,000개, 가우시안 블러 0.4~1.2 px. 크기 그대로, RGB."""
    paper, ink = rng.uniform(225, 255), rng.uniform(0, 60)
    a = np.asarray(img.convert("L"), dtype=np.float32)
    out = Image.fromarray(np.round(ink + (paper - ink) * a / 255).astype(np.uint8))
    draw = ImageDraw.Draw(out)
    w, h = out.size
    for _ in range(rng.randint(200, 2000)):
        x, y, r = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(0.5, 2.0)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=rng.randint(150, 220))
    return out.filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 1.2))).convert("RGB")


def generate_layout_one(sample_id: str, source: str, preset: str, family: str, seed: int, root: Path,
                        px_long_side: int = 2000, degrade: bool | None = None) -> SynthSample:
    """dxf/{source}/{preset}/{sample_id}.dxf, images/{source}/{preset}/{sample_id}.png"""
    if preset not in _PRESETS.get(source, ()):
        raise ValueError(f"preset {preset!r} is not a preset of source {source!r}")
    layout = LAYOUTS[preset]
    for k in range(_ATTEMPTS):
        rng = random.Random(f"{seed}|{k}")
        doc = new_document()
        msp = doc.modelspace()
        n_rows = rng.randint(1, layout.parts_max_rows) if rng.random() < PARTS_TABLE_PROB else 0
        placed = place(layout, rng, n_rows=n_rows, has_notes=rng.random() < NOTES_PROB)
        fields = {
            "part_name": family.replace("_", " ").upper(),
            "material": rng.choice(MATERIALS),
            "drawing_no": f"SYN-{family[:3].upper()}-{sample_id.rsplit('_', 1)[-1]}",
            "scale": "1:1",
            "date": f"{rng.randint(2015, 2026)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
        }
        draw_frame(msp, layout.sheet)
        draw_title(msp, placed.title, layout.title_style, fields)
        if placed.parts:
            rows = [tuple(_cell(c, i, rng) for c, _ in layout.parts_cols) for i in range(1, n_rows + 1)]
            draw_parts(msp, placed.parts, layout.parts_cols, rows, layout.parts_header)
        if placed.notes:
            draw_notes(msp, placed.notes, rng)
        views = draw_views(msp, family, rng)
        plain = rng.randrange(len(views)) if rng.random() < PLAIN_VIEW_PROB else None
        if plain is not None:  # 뷰는 남기고 치수만 지운다: 이 뷰에는 dimension_area 라벨이 없다
            for e in views[plain]:
                if e.dxf.layer == LAYER_DIM:
                    msp.delete_entity(e)
            views[plain] = [e for e in views[plain] if e.is_alive]
        try:
            boxes = place_views(views, rng, placed.area)
        except ValueError:
            continue
        break
    else:
        raise RuntimeError(f"{sample_id}: views of {family!r} did not fit {preset!r} in {_ATTEMPTS} attempts")

    regions = [("title_block", placed.title)]
    if placed.parts:
        regions.append(("parts_table", placed.parts))
    regions += [("dimension_area", b) for i, b in enumerate(boxes) if i != plain]
    unlabeled = [b for b in (placed.notes, None if plain is None else boxes[plain]) if b is not None]

    dxf_path = root / "dxf" / source / preset / f"{sample_id}.dxf"
    png_path = root / "images" / source / preset / f"{sample_id}.png"
    dxf_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(dxf_path)
    size = _render(doc, layout.sheet, png_path, px_long_side)
    degraded = rng.random() < DEGRADE_PROB if degrade is None else degrade
    if degraded:
        with Image.open(png_path) as im:
            out = degrade_image(im, rng)
        out.save(png_path)
    extra = {"preset": preset, "family": family, "n_rows": n_rows, "plain_view": plain is not None, "degraded": degraded}
    return SynthSample(sample_id, family, dxf_path, png_path, size, tuple(regions), layout.sheet, tuple(unlabeled), extra)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="배치를 흔든 합성 도면 생성")
    p.add_argument("--per-preset", type=int, default=400)
    p.add_argument("--ood-per-preset", type=int, default=100)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--root", type=Path, default=None)
    p.add_argument("--overwrite", action="store_true", help="두 출처의 images/, dxf/ 폴더를 지우고 다시 만든다")
    args = p.parse_args(argv)
    root = args.root or data_root()
    plan = (("synth_layout", args.per_preset, 0), ("synth_layout_ood", args.ood_per_preset, _OOD_SEED_OFFSET))
    existing = [d for source, *_ in plan for d in (root / "images" / source, root / "dxf" / source) if d.exists()]
    if existing and not args.overwrite:
        print("이미 있음: " + ", ".join(str(d) for d in existing) + " (다시 만들려면 --overwrite)")
        return 1
    # 중단된 재생성이 옛 라벨을 새 PNG 옆에 남기지 않게. 매니페스트 훑기는 라벨 파일이 없으면 멈춘다
    for source, *_ in plan:
        (root / regions_rel(source)).unlink(missing_ok=True)
    for d in existing:
        shutil.rmtree(d)
    for source, n, offset in plan:
        samples = []
        for k, preset in enumerate(_PRESETS[source]):
            for i in range(n):
                family = SYNTH_FAMILIES[i % len(SYNTH_FAMILIES)]
                seed = args.seed + k * 100_000 + i + offset
                samples.append(generate_layout_one(f"{preset}_{i:05d}", source, preset, family, seed, root))
        write_coco(samples, root / regions_rel(source), root)
        print(f"{source} {len(samples)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
