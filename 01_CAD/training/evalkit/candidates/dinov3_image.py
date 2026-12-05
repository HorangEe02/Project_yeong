"""DINOv3로 한 출처의 라벨 있는 도면을 임베딩한다. 기준선(OpenCLIP)과 같은 모양의 후보 추출기."""
import argparse
import sys
from pathlib import Path

import numpy as np

from cadset.manifest import ManifestIndex, ManifestRow
from cadset.paths import COCO_REL
from evalkit.regions import RegionIndex, load_eval_image
from evalkit.retrieval import Embeddings, save_embeddings
from evalkit.runs import use_utf8_stdout

MODEL_IDS = {"b": "facebook/dinov3-vitb16-pretrain-lvd1689m", "l": "facebook/dinov3-vitl16-pretrain-lvd1689m"}
RESOLUTIONS = (224, 448)


def load_model(model_id: str, device: str | None = None) -> tuple[object, object, str]:
    import torch
    from transformers import AutoImageProcessor, AutoModel

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    processor = AutoImageProcessor.from_pretrained(model_id)
    model = AutoModel.from_pretrained(model_id).eval().to(device)
    return processor, model, device


def embed_rows(index: ManifestIndex, rows: list[ManifestRow], regions: RegionIndex | None, *,
               processor, model, device: str, resolution: int, batch_size: int = 16) -> Embeddings:
    import torch

    out = []
    with torch.inference_mode():
        for i in range(0, len(rows), batch_size):
            imgs = [load_eval_image(r, index.root, regions) for r in rows[i:i + batch_size]]
            px = processor(images=imgs, size={"height": resolution, "width": resolution}, return_tensors="pt")
            got = tuple(px["pixel_values"].shape[-2:])
            if got != (resolution, resolution):
                raise ValueError(f"processor gave input size {got}, expected {(resolution, resolution)}")
            f = model(pixel_values=px["pixel_values"].to(device)).pooler_output.float()
            out.append((f / f.norm(dim=-1, keepdim=True)).cpu().numpy())
    emb = np.concatenate(out) if out else np.zeros((0, 0))
    return Embeddings([r.path for r in rows], emb.astype(np.float32))


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="DINOv3 이미지 임베딩")
    ap.add_argument("--source", required=True)
    ap.add_argument("--size", required=True, choices=sorted(MODEL_IDS))
    ap.add_argument("--resolution", required=True, type=int, choices=RESOLUTIONS)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    if args.out.exists() and not args.overwrite:
        print(f"{args.out}: 이미 있음 (--overwrite로 덮어쓴다)", file=sys.stderr)
        return 1
    index = ManifestIndex.load()
    rows = sorted(index.select(source=args.source, labeled=True), key=lambda r: r.path)
    if not rows:
        print(f"{args.source}: 라벨 있는 행이 없음", file=sys.stderr)
        return 1
    regions = RegionIndex.load(index.root) if (index.root / COCO_REL).exists() else None
    model_id = MODEL_IDS[args.size]
    try:
        processor, model, device = load_model(model_id)
    except OSError as e:
        first = (str(e).splitlines() or [""])[0]
        print(f"{model_id}: 모델을 읽지 못함 ({first})\n"
              f"1) https://huggingface.co/{model_id} 에서 접근을 승인받는다.\n"
              f"2) 로그인한다: python -m huggingface_hub.cli.hf auth login", file=sys.stderr)
        return 2
    e = embed_rows(index, rows, regions, processor=processor, model=model, device=device,
                   resolution=args.resolution)
    meta = {"encoder": model_id, "resolution": str(args.resolution),
            "revision": getattr(model.config, "_commit_hash", None) or ""}
    save_embeddings(Embeddings(e.paths, e.emb, meta), args.out)
    print(f"{len(rows)}행 -> {args.out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
