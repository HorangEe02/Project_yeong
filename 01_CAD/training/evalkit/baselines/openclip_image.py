"""현재 앱의 이미지 인코더(OpenCLIP ViT-L-14)로 한 출처의 라벨 있는 도면을 임베딩한다. 이후 모델이 넘을 기준선."""
import argparse
import sys
from pathlib import Path

import numpy as np

from cadset.manifest import ManifestIndex, ManifestRow
from cadset.paths import COCO_REL
from evalkit.regions import RegionIndex, load_eval_image
from evalkit.retrieval import Embeddings, save_embeddings
from evalkit.runs import use_utf8_stdout

MODEL_NAME = "ViT-L-14"
PRETRAINED = "datacomp_xl_s13b_b90k"


def embed_rows(index: ManifestIndex, rows: list[ManifestRow], regions: RegionIndex | None, *,
               batch_size: int = 16, device: str | None = None) -> Embeddings:
    import open_clip
    import torch

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    model, _, preprocess = open_clip.create_model_and_transforms(MODEL_NAME, pretrained=PRETRAINED)
    model = model.eval().to(device)
    out, res = [], ""
    with torch.no_grad():
        for i in range(0, len(rows), batch_size):
            imgs = [load_eval_image(r, index.root, regions) for r in rows[i:i + batch_size]]
            batch = torch.stack([preprocess(im) for im in imgs]).to(device)
            res = str(batch.shape[-1])  # 변환이 실제로 낸 한 변 크기
            f = model.encode_image(batch).float()
            out.append((f / f.norm(dim=-1, keepdim=True)).cpu().numpy())
    emb = np.concatenate(out) if out else np.zeros((0, 0))
    meta = {"encoder": f"open_clip/{MODEL_NAME}", "resolution": res, "revision": PRETRAINED}
    return Embeddings([r.path for r in rows], emb.astype(np.float32), meta)


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="OpenCLIP 이미지 기준선 임베딩")
    ap.add_argument("--source", required=True)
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
    save_embeddings(embed_rows(index, rows, regions), args.out)
    print(f"{len(rows)}행 -> {args.out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
