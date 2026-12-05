"""분류 평가용 영역 가리기. 합성 도면은 표제란과 부품표에 부품 유형 이름을 그대로 찍으므로, 모델에 보이기 전에 흰색으로 덮는다.

가려야 하는데 못 가리는 이미지는 원본으로 넘어가지 않고 ValueError로 멈춘다.
"""
import json
import math
from pathlib import Path

from PIL import Image

from cadset.manifest import ManifestRow
from cadset.paths import REGION_SOURCES, regions_rel

MASK_CLASSES: tuple[str, ...] = ("title_block", "parts_table")
MASKED_SOURCES: frozenset[str] = frozenset({"synth"})

Box = tuple[float, float, float, float]  # COCO 꼴 (x, y, w, h) 픽셀


class RegionIndex:
    def __init__(self, sizes: dict[str, tuple[int, int]], boxes: dict[str, list[tuple[str, Box]]], names: tuple[str, ...]):
        self._sizes, self._boxes, self._names = sizes, boxes, names

    @classmethod
    def load(cls, root: Path) -> "RegionIndex":
        """REGION_SOURCES의 라벨 파일 가운데 있는 것을 모두 합친다. 하나도 없으면 FileNotFoundError."""
        paths = [p for p in (Path(root) / regions_rel(s) for s in REGION_SOURCES) if p.is_file()]
        if not paths:
            raise FileNotFoundError(f"영역 라벨 파일이 없음: {root}")
        sizes: dict[str, tuple[int, int]] = {}
        boxes: dict[str, list[tuple[str, Box]]] = {}
        names: tuple[str, ...] | None = None
        for path in paths:
            coco = json.loads(path.read_text(encoding="utf-8"))
            cats = {c["id"]: c["name"] for c in sorted(coco["categories"], key=lambda c: c["id"])}
            if names is not None and tuple(cats.values()) != names:
                raise ValueError(f"{path.name}: categories가 다른 라벨 파일과 다름: {tuple(cats.values())} != {names}")
            names = tuple(cats.values())
            files = {im["id"]: im["file_name"] for im in coco["images"]}
            for im in coco["images"]:
                if im["file_name"] in sizes:
                    raise ValueError(f"{path.name}: 이미지가 라벨 파일 둘에 나옴: {im['file_name']}")
                sizes[im["file_name"]] = (im["width"], im["height"])
                boxes[im["file_name"]] = []
            for a in coco["annotations"]:
                x, y, w, h = a["bbox"]
                boxes[files[a["image_id"]]].append((cats[a["category_id"]], (x, y, w, h)))
        return cls(sizes, boxes, names)

    def __contains__(self, path: str) -> bool:
        return path in self._sizes

    def size(self, path: str) -> tuple[int, int]:
        return self._sizes[path]

    def boxes(self, path: str, classes: tuple[str, ...] | None = None) -> list[tuple[str, Box]]:
        return [(n, b) for n, b in self._boxes[path] if classes is None or n in classes]

    def class_names(self) -> tuple[str, ...]:
        return self._names


def mask_regions(img: Image.Image, boxes: list[Box], pad: int = 3) -> Image.Image:
    out = img.copy()
    white = (255,) * len(out.getbands())
    for x, y, w, h in boxes:
        left, top = max(0, math.floor(x - pad)), max(0, math.floor(y - pad))
        right, bottom = min(out.width, math.ceil(x + w + pad)), min(out.height, math.ceil(y + h + pad))
        if right > left and bottom > top:
            out.paste(white, (left, top, right, bottom))
    return out


def load_eval_image(row: ManifestRow, root: Path, regions: RegionIndex | None) -> Image.Image:
    with Image.open(Path(root) / row.path) as im:
        img = im.convert("RGB")
    if row.source not in MASKED_SOURCES:
        return img
    if regions is None:
        raise ValueError(f"{row.path}: 가려야 하는 출처인데 영역 라벨이 없음")
    if row.path not in regions:
        raise ValueError(f"{row.path}: 영역 라벨에 없음")
    if img.size != regions.size(row.path):
        raise ValueError(f"{row.path}: 이미지 크기 {img.size}가 라벨 크기 {regions.size(row.path)}와 다름")
    found = regions.boxes(row.path, MASK_CLASSES)
    if not any(n == "title_block" for n, _ in found):  # 부품표는 없는 도면이 정상
        raise ValueError(f"{row.path}: 표제란(title_block) 상자가 없어 가릴 수 없음")
    return mask_regions(img, [b for _, b in found])
