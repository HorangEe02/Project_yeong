import json
import math
from pathlib import Path

from PIL import Image

from cadset.manifest import ALLOWED_LICENSE, ManifestIndex, ManifestRow, write_manifest
from cadset.paths import regions_rel
from cadset.synth.generate import COCO_REL, REGION_CLASSES, generate_one, write_coco
from cadset.synth.generate_layout import generate_layout_one
from cadset.taxonomy import SYNTH_FAMILIES, category_for


def make_index(tmp_path, specs: list[tuple[str, ...]]) -> ManifestIndex:
    """specs: (source, raw_label, split[, patent]). 행마다 8x8 PNG와 고유한 그룹.
    patent를 주면 그 값이 그룹·source_id가 되어, 같은 patent의 uspto 행이 특허 하나(meta 한 줄)를 나눈다."""
    root = Path(tmp_path)
    rows, meta = [], {}
    for i, (source, raw_label, split, *patent) in enumerate(specs):
        sid = f"{source}_{i:04d}"
        group = patent[0] if patent else sid
        rel = f"images/{source}/{raw_label or 'none'}/{sid}.png"
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 8), (i % 256, 50, 50)).save(root / rel)
        rows.append(ManifestRow(rel, source, group, "", ALLOWED_LICENSE[source], raw_label,
                                category_for(source, raw_label), split, group, ""))
        if source == "uspto":
            meta.setdefault(group, {"patent_no": group, "title": f"title {i}", "abstract": f"abstract {i}",
                                    "ipc": raw_label, "files": [], "source_url": "", "bulk_file": ""})["files"].append(rel)
    if meta:
        (root / "meta").mkdir(exist_ok=True)
        (root / "meta" / "uspto.jsonl").write_text("".join(json.dumps(m) + "\n" for m in meta.values()),
                                                   encoding="utf-8")
    write_manifest(rows, root)
    return ManifestIndex.load(root)


def write_text_meta(root, source: str, docs: list[tuple[str, str, str, str]]) -> Path:
    """텍스트 전용 출처의 meta/{source}.jsonl. docs: (doc_id, title, abstract, ipc)."""
    path = Path(root) / "meta" / f"{source}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps({"doc_id": d, "title": t, "abstract": a, "ipc": ipc,
                                        "filing_date": "2020-01-01", "file": f"{d}.json"}, ensure_ascii=False) + "\n"
                            for d, t, a, ipc in docs), encoding="utf-8")
    return path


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


def make_layout_index(tmp_path, specs: list[tuple[str, str, str]], px_long_side: int = 600) -> ManifestIndex:
    """specs: (source, preset, split). 진짜 생성기로 표본을 만들고 specs에 나온 출처마다 라벨 파일 하나와 매니페스트를 쓴다.
    id와 시드는 specs 위치에서 정한다."""
    root = Path(tmp_path)
    samples = [generate_layout_one(f"{preset}_{i:05d}", source, preset, SYNTH_FAMILIES[i % len(SYNTH_FAMILIES)], i, root,
                                   px_long_side)
               for i, (source, preset, _) in enumerate(specs)]
    for source in dict.fromkeys(source for source, _, _ in specs):
        write_coco([s for s, spec in zip(samples, specs) if spec[0] == source], root / regions_rel(source), root)
    rows = [ManifestRow(s.png_path.relative_to(root).as_posix(), source, s.sample_id, "", ALLOWED_LICENSE[source],
                        preset, category_for(source, preset), split, s.sample_id, s.dxf_path.relative_to(root).as_posix())
            for s, (source, preset, split) in zip(samples, specs)]
    write_manifest(rows, root)
    return ManifestIndex.load(root)


def tiny_dfine():
    """무작위 가중치의 작은 D-FINE. 3클래스, 쿼리 20개."""
    import torch
    from transformers import DFineConfig, DFineForObjectDetection, HGNetV2Config

    torch.manual_seed(0)
    backbone = HGNetV2Config(
        stem_channels=[3, 8, 8], stage_in_channels=[8, 16, 32, 64], stage_mid_channels=[8, 8, 16, 16],
        stage_out_channels=[16, 32, 64, 128], stage_num_blocks=[1, 1, 1, 1],
        stage_downsample=[False, True, True, True], stage_light_block=[False, False, True, True],
        stage_kernel_size=[3, 3, 5, 5], stage_numb_of_layers=[1, 1, 1, 1],
        hidden_sizes=[16, 32, 64, 128], depths=[1, 1, 1, 1], out_features=["stage2", "stage3", "stage4"])
    cfg = DFineConfig(backbone_config=backbone, encoder_in_channels=[32, 64, 128], encoder_hidden_dim=32,
                      encoder_ffn_dim=64, encoder_attention_heads=2, d_model=32, decoder_in_channels=[32, 32, 32],
                      decoder_ffn_dim=64, decoder_attention_heads=2, decoder_layers=2, num_queries=20, num_denoising=10,
                      lqe_hidden_dim=16, num_labels=3,
                      id2label=dict(enumerate(REGION_CLASSES)), label2id={c: i for i, c in enumerate(REGION_CLASSES)})
    model = DFineForObjectDetection(cfg)
    # 기본 초기화는 층마다 활성값이 줄어 eval 출력이 입력과 무관한 상수가 된다
    for m in model.modules():
        if isinstance(m, torch.nn.Conv2d):
            torch.nn.init.kaiming_normal_(m.weight, nonlinearity="relu")
    return model


def tiny_dfine_for_export():
    """tiny_dfine에서 BatchNorm 감마만 1로. 기본 감마(~0.01)는 인코더 출력을 1e-8까지 줄여, 쿼리 제안의 선택이
    수치 잡음에 달리고 torch와 onnxruntime이 다른 제안을 고른다."""
    import torch

    model = tiny_dfine()
    with torch.no_grad():
        for m in model.modules():
            if isinstance(m, torch.nn.BatchNorm2d):
                m.weight.fill_(1.0)
    return model


def assert_box_whitened(orig: Image.Image, masked: Image.Image, box: tuple[float, float, float, float]) -> None:
    """상자 (x, y, w, h) 안의 픽셀이 가린 뒤 모두 흰색이고, 가리기 전에는 흰색이 아닌 픽셀이 있었다."""
    x, y, w, h = box
    crop = (math.floor(x), math.floor(y), math.ceil(x + w), math.ceil(y + h))
    white = {(255, 255, 255)}
    assert set(masked.convert("RGB").crop(crop).getdata()) == white
    assert set(orig.convert("RGB").crop(crop).getdata()) != white


def write_region_file(root: Path, source: str, images: dict[str, tuple[int, int]],
                      boxes: dict[str, list[tuple[str, tuple[float, float, float, float]]]]) -> Path:
    """손으로 만든 작은 COCO 영역 라벨 파일. images: file_name -> (너비, 높이), boxes: file_name -> [(클래스, (x, y, w, h))]."""
    ids = {name: i for i, name in enumerate(images, start=1)}
    anns = [{"id": 0, "image_id": ids[name], "category_id": REGION_CLASSES.index(cls) + 1, "bbox": list(box),
             "area": box[2] * box[3], "iscrowd": 0}
            for name, items in boxes.items() for cls, box in items]
    for n, a in enumerate(anns, start=1):
        a["id"] = n
    coco = {"images": [{"id": ids[n], "file_name": n, "width": w, "height": h} for n, (w, h) in images.items()],
            "annotations": anns,
            "categories": [{"id": i, "name": n} for i, n in enumerate(REGION_CLASSES, start=1)]}
    path = Path(root) / regions_rel(source)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(coco, ensure_ascii=False), encoding="utf-8")
    return path
