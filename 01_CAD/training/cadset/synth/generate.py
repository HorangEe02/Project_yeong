"""합성 도면 한 장 = DXF + PNG + 영역 라벨. 여러 장은 COCO 하나로 묶는다.

python -m cadset.synth.generate --per-family 200 --seed 0 [--root PATH]
"""

import argparse
import json
import random
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
from ezdxf.addons.drawing.properties import LayoutProperties
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from cadset.paths import COCO_REL, data_root
from cadset.synth.parts import ASSEMBLY_FAMILIES, ASSEMBLY_ITEMS, draw_part
from cadset.synth.sheet import (
    LAYER_DIM,
    LAYER_PART,
    LAYER_SHEET,
    PARTS_TABLE_MAX_ROWS,
    Box,
    Sheet,
    draw_frame,
    draw_parts_table,
    draw_title_block,
    drawing_area,
    to_coco_bbox,
)
from cadset.taxonomy import SYNTH_FAMILIES

REGION_CLASSES: tuple[str, ...] = ("title_block", "dimension_area", "parts_table")
PARTS_TABLE_PROB: float = 0.5
MATERIALS: tuple[str, ...] = ("S45C", "SUS304", "A6061", "SS400", "SCM440")
ITEM_NAMES: tuple[str, ...] = ("SHAFT", "KEY", "BEARING", "COLLAR", "SPACER", "RETAINING RING", "NUT", "WASHER")

_DPI = 100  # 선 굵기(최소 1px)만 정한다. 이미지 크기는 figsize로 맞춘다


@dataclass(frozen=True)
class SynthSample:
    sample_id: str
    family: str
    dxf_path: Path
    png_path: Path
    image_size: tuple[int, int]  # (W, H) 픽셀
    regions: tuple[tuple[str, Box], ...]
    sheet: Sheet = field(default_factory=Sheet)
    unlabeled: tuple[Box, ...] = ()  # 라벨 없는 잉크 영역(주기 문단, 치수 지운 뷰). COCO에 쓰지 않는다
    extra: dict = field(default_factory=dict)  # COCO images 항목에 그대로 실린다


def _render(doc, sheet: Sheet, png_path: Path, px_long_side: int) -> tuple[int, int]:
    """흰 바탕 검은 선. 축이 그림 전체를 덮어 시트 mm → 픽셀이 축마다 정확히 선형이다."""
    long_mm = max(sheet.width, sheet.height)
    w, h = round(px_long_side * sheet.width / long_mm), round(px_long_side * sheet.height / long_mm)
    fig = Figure(figsize=(w / _DPI, h / _DPI), dpi=_DPI)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    msp = doc.modelspace()
    props = LayoutProperties.from_layout(msp)
    props.set_colors("#ffffff")
    Frontend(RenderContext(doc), MatplotlibBackend(ax, adjust_figure=False)).draw_layout(
        msp, finalize=True, layout_properties=props
    )
    # 백엔드가 그린 뒤 자동 범위를 걸므로 그리기가 끝난 뒤에 다시 건다
    ax.set_xlim(0, sheet.width)
    ax.set_ylim(0, sheet.height)
    ax.set_aspect("auto")
    if fig.canvas.get_width_height() != (w, h):
        raise RuntimeError(f"canvas size {fig.canvas.get_width_height()} != {(w, h)}")
    png_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png_path, dpi=_DPI, facecolor="white")
    return w, h


def new_document():
    """세 레이어와, 렌더링·상자 계산이 같은 글꼴(DejaVuSans)을 쓰는 Standard 문자 스타일을 갖춘 DXF 문서."""
    doc = ezdxf.new("R2010")
    doc.styles.get("Standard").dxf.font = "DejaVuSans.ttf"
    for name in (LAYER_SHEET, LAYER_PART, LAYER_DIM):
        doc.layers.add(name, color=7)
    return doc


def generate_one(sample_id: str, family: str, seed: int, root: Path, px_long_side: int = 2000) -> SynthSample:
    """dxf/synth/{family}/{sample_id}.dxf, images/synth/{family}/{sample_id}.png"""
    rng = random.Random(seed)
    sheet = Sheet()
    doc = new_document()
    msp = doc.modelspace()

    # 조립 유형은 늘 부품표를 단다. rng는 유형과 상관없이 똑같이 한 번 꺼낸다
    has_table = rng.random() < PARTS_TABLE_PROB or family in ASSEMBLY_FAMILIES
    fields = {
        "part_name": family.replace("_", " ").upper(),
        "material": rng.choice(MATERIALS),
        "drawing_no": f"SYN-{family[:3].upper()}-{sample_id.rsplit('_', 1)[-1]}",
        "scale": "1:1",  # 뷰를 실척으로 그린다
        "date": f"{rng.randint(2015, 2026)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
    }
    draw_frame(msp, sheet)
    regions = [("title_block", draw_title_block(msp, sheet, fields))]
    if has_table:
        if family in ASSEMBLY_ITEMS:  # 행 i = 도면의 i번 풍선. 재질만 rng로 고른다
            rows = [(str(i), name, rng.choice(MATERIALS)) for i, name in enumerate(ASSEMBLY_ITEMS[family], 1)]
        else:
            rows = [
                (str(i), rng.choice(ITEM_NAMES), rng.choice(MATERIALS))
                for i in range(1, rng.randint(1, PARTS_TABLE_MAX_ROWS) + 1)
            ]
        regions.append(("parts_table", draw_parts_table(msp, sheet, rows)))
    for box in draw_part(msp, family, rng, drawing_area(sheet, has_table)):
        regions.append(("dimension_area", box))

    dxf_path = root / "dxf" / "synth" / family / f"{sample_id}.dxf"
    png_path = root / "images" / "synth" / family / f"{sample_id}.png"
    dxf_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(dxf_path)
    size = _render(doc, sheet, png_path, px_long_side)
    return SynthSample(sample_id, family, dxf_path, png_path, size, tuple(regions))


def write_coco(samples: list[SynthSample], out_path: Path, root: Path) -> None:
    ordered = sorted(samples, key=lambda s: s.png_path.relative_to(root).as_posix())
    images, annotations = [], []
    for image_id, s in enumerate(ordered, start=1):
        w, h = s.image_size
        images.append(
            {"id": image_id, "file_name": s.png_path.relative_to(root).as_posix(), "width": w, "height": h, **s.extra}
        )
        for name, box in s.regions:
            x, y, bw, bh = to_coco_bbox(box, s.sheet, w, h)
            annotations.append(
                {
                    "id": len(annotations) + 1,
                    "image_id": image_id,
                    "category_id": REGION_CLASSES.index(name) + 1,
                    "bbox": [x, y, bw, bh],
                    "area": bw * bh,
                    "iscrowd": 0,
                }
            )
    coco = {
        "images": images,
        "annotations": annotations,
        "categories": [{"id": i, "name": n} for i, n in enumerate(REGION_CLASSES, start=1)],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(coco, ensure_ascii=False), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="합성 도면 생성")
    p.add_argument("--per-family", type=int, default=200)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--root", type=Path, default=None)
    args = p.parse_args(argv)
    root = args.root or data_root()
    # 중단된 재생성이 옛 라벨을 새 PNG 옆에 남기지 않게. 매니페스트 훑기는 라벨 파일이 없으면 멈춘다
    (root / COCO_REL).unlink(missing_ok=True)
    samples = []
    for family in SYNTH_FAMILIES:
        for i in range(args.per_family):
            samples.append(generate_one(f"{family}_{i:05d}", family, args.seed + len(samples), root))
    write_coco(samples, root / COCO_REL, root)
    print(f"{len(samples)} samples -> {root / COCO_REL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
