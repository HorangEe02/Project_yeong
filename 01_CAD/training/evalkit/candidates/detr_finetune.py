"""허용 라이선스 DETR 계열 탐지기(D-FINE, RT-DETRv2)를 도면 영역 3클래스로 미세조정한다.

학습과 추론이 같은 전처리를 쓰도록 이미지는 언제나 evalkit.onnx_detect.preprocess_image를 거친다.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from cadset.manifest import ManifestIndex, ManifestRow
from cadset.synth.generate import REGION_CLASSES
from evalkit.detection import Box, detection_map
from evalkit.onnx_detect import preprocess_image, to_detections, to_rgb
from evalkit.regions import RegionIndex
from evalkit.runs import subset_digest, use_utf8_stdout

MODEL_IDS = {"dfine-s": "ustc-community/dfine-small-coco", "rtdetrv2-r18": "PekingU/rtdetr_v2_r18vd"}
REVISIONS = {"dfine-s": "f79e65b5fbb33ceb9d3ebba042955d7410c608f8",
             "rtdetrv2-r18": "5650961749fa93567c0d46fc7f43ea4f9e914107"}
GRAD_CLIP = 0.1


def _augmentation():
    from torchvision.transforms import v2

    return v2.Compose([v2.RandomPhotometricDistort(p=0.5), v2.RandomZoomOut(fill=255, side_range=(1.0, 1.5), p=0.5),
                       v2.RandomApply([v2.RandomIoUCrop()], p=0.5), v2.SanitizeBoundingBoxes()])


class RegionDataset(torch.utils.data.Dataset):
    """영역 라벨이 있는 도면. train=True면 원본 해상도에서 증강한 뒤 같은 preprocess_image를 거친다."""

    def __init__(self, index: ManifestIndex, rows: list[ManifestRow], regions: RegionIndex, *, train: bool, seed: int = 0):
        self.root, self.rows, self.regions, self.train, self.seed = index.root, list(rows), regions, train, seed
        self.epoch = 0  # train 루프가 에폭마다 바꾼다. 워커는 반복자를 만들 때 이 값을 피클로 받는다
        self.augment = _augmentation() if train else None

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, i: int) -> dict:
        path = self.rows[i].path
        with Image.open(self.root / path) as im:
            img = to_rgb(im)
        size = self.regions.size(path)
        if img.size != size:
            raise ValueError(f"{path}: 이미지 크기 {img.size}가 라벨 크기 {size}와 다름")
        found = self.regions.boxes(path)
        labels = torch.tensor([REGION_CLASSES.index(n) for n, _ in found], dtype=torch.int64)
        xyxy = torch.tensor([[x, y, x + w, y + h] for _, (x, y, w, h) in found], dtype=torch.float32).reshape(-1, 4)
        if self.train:
            img, xyxy, labels = self._augmented(i, img, xyxy, labels)
        w, h = img.size
        cxcywh = torch.stack([(xyxy[:, 0] + xyxy[:, 2]) / 2 / w, (xyxy[:, 1] + xyxy[:, 3]) / 2 / h,
                              (xyxy[:, 2] - xyxy[:, 0]) / w, (xyxy[:, 3] - xyxy[:, 1]) / h], dim=-1)
        return {"pixel_values": torch.from_numpy(preprocess_image(img)),
                "labels": {"class_labels": labels, "boxes": cxcywh}, "path": path, "size": size}

    def _augmented(self, i: int, img: Image.Image, xyxy: torch.Tensor, labels: torch.Tensor):
        from torchvision import tv_tensors

        # 내장 hash()는 프로세스마다 달라 워커 사이에 재현되지 않는다
        seed = int(np.random.SeedSequence([self.seed, self.epoch, i]).generate_state(1)[0])
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(seed)
            out = self.augment({"image": img, "labels": labels,
                                "boxes": tv_tensors.BoundingBoxes(xyxy, format="XYXY", canvas_size=(img.height, img.width))})
        if len(out["boxes"]) == 0:
            return img, xyxy, labels
        return out["image"], out["boxes"].as_subclass(torch.Tensor).float(), out["labels"]


def collate(batch: list[dict]) -> dict:
    return {"pixel_values": torch.stack([b["pixel_values"] for b in batch]), "labels": [b["labels"] for b in batch],
            "paths": [b["path"] for b in batch], "sizes": torch.tensor([b["size"] for b in batch])}


def load_model(model_id: str, classes: tuple[str, ...], revision: str | None = None) -> torch.nn.Module:
    from transformers import AutoModelForObjectDetection

    return AutoModelForObjectDetection.from_pretrained(
        model_id, revision=revision, num_labels=len(classes), id2label=dict(enumerate(classes)),
        label2id={c: i for i, c in enumerate(classes)}, ignore_mismatched_sizes=True)


def decode(logits: torch.Tensor, pred_boxes: torch.Tensor, sizes: torch.Tensor, num_queries: int | None = None
           ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """쿼리×클래스 점수에서 위로 Q개. labels (N, Q), boxes (N, Q, 4) xyxy 픽셀, scores (N, Q). sizes는 (N, 2)의 (W, H).
    num_queries는 ONNX 추적 때 Q를 파이썬 정수로 고정하려고 준다(shape에서 얻으면 Q 축이 기호 차원이 된다)."""
    n, q, c = logits.shape
    scores, idx = logits.sigmoid().flatten(1).topk(q if num_queries is None else num_queries, dim=1)
    query = idx // c
    cx, cy, w, h = pred_boxes.gather(1, query.unsqueeze(-1).expand(-1, -1, 4)).unbind(-1)
    xyxy = torch.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], dim=-1)
    return idx % c, xyxy * sizes.to(xyxy).repeat(1, 2).unsqueeze(1), scores


def evaluate_map(model, loader, index, source: str, regions, split: str, device) -> dict[str, float]:
    model.eval()
    preds = []
    with torch.inference_mode():
        for batch in loader:
            out = model(pixel_values=batch["pixel_values"].to(device))
            labels, boxes, scores = (t.cpu().numpy() for t in decode(out.logits.float(), out.pred_boxes.float(),
                                                                       batch["sizes"].to(device)))
            for k, (path, size) in enumerate(zip(batch["paths"], batch["sizes"].tolist())):
                preds += [Box(path, d["category"], tuple(d["bbox"]), d["score"])
                          for d in to_detections(labels[k], boxes[k], scores[k], tuple(size), REGION_CLASSES)]
    return detection_map(index, source, regions, preds, split=split)


def _rows(index: ManifestIndex, source: str, regions: RegionIndex, split: str, limit: int | None) -> list[ManifestRow]:
    rows = sorted((r for r in index.select(source=source, split=split) if r.path in regions), key=lambda r: r.path)[:limit]
    if not rows:
        raise ValueError(f"no {split} images with region labels for source {source!r}")
    return rows


def train(index, source: str, regions, *, model: torch.nn.Module, out_dir: Path, meta: dict | None = None,
          epochs: int = 40, batch_size: int = 8, lr: float = 1e-4, backbone_lr: float = 1e-5,
          weight_decay: float = 1e-4, warmup_steps: int = 300, workers: int = 4, patience: int = 10,
          seed: int = 0, device: str | None = None, amp: bool = False, limit: int | None = None) -> dict:
    import transformers

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    use_amp = amp and torch.device(device).type == "cuda"
    out_dir = Path(out_dir)
    train_rows, val_rows = (_rows(index, source, regions, s, limit) for s in ("train", "val"))
    train_ds = RegionDataset(index, train_rows, regions, train=True, seed=seed)
    # persistent_workers 없이 에폭마다 반복자를 새로 만들어야 워커가 바뀐 epoch 값을 받는다
    train_loader = torch.utils.data.DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=workers,
                                               collate_fn=collate, generator=torch.Generator().manual_seed(seed))
    val_loader = torch.utils.data.DataLoader(RegionDataset(index, val_rows, regions, train=False), batch_size=batch_size,
                                             num_workers=workers, collate_fn=collate)
    val_index = ManifestIndex(index.root, val_rows)  # limit으로 줄인 val만 정답으로 센다

    model.to(device)
    named = [(n, p) for n, p in model.named_parameters() if p.requires_grad]
    opt = torch.optim.AdamW([{"params": [p for n, p in named if "backbone" not in n], "lr": lr},
                             {"params": [p for n, p in named if "backbone" in n], "lr": backbone_lr}],
                            weight_decay=weight_decay)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda step: min(1.0, (step + 1) / max(warmup_steps, 1)))
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    out_dir.mkdir(parents=True, exist_ok=True)
    best_epoch, best_map, stale, epochs_run = -1, -1.0, 0, 0
    with open(out_dir / "log.jsonl", "w", encoding="utf-8") as log:
        for epoch in range(epochs):
            t0 = time.perf_counter()
            train_ds.epoch = epoch
            model.train()
            losses = []
            for batch in train_loader:
                targets = [{k: v.to(device) for k, v in t.items()} for t in batch["labels"]]
                with torch.autocast(device_type=torch.device(device).type, enabled=use_amp):
                    loss = model(pixel_values=batch["pixel_values"].to(device), labels=targets).loss
                if not torch.isfinite(loss):
                    raise RuntimeError(f"에폭 {epoch}: 손실이 유한하지 않음 ({loss.item()})")
                opt.zero_grad(set_to_none=True)
                scaler.scale(loss).backward()
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(), GRAD_CLIP)
                scaler.step(opt)
                scaler.update()
                sched.step()
                losses.append(loss.item())
            m = evaluate_map(model, val_loader, val_index, source, regions, "val", device)
            epochs_run = epoch + 1
            log.write(json.dumps({"epoch": epoch, "train_loss": float(np.mean(losses)), "val_map": m["map"],
                                  "val_map50": m["map50"], "seconds": time.perf_counter() - t0}) + "\n")
            log.flush()
            if m["map"] > best_map:
                best_epoch, best_map, stale = epoch, m["map"], 0
                model.save_pretrained(out_dir / "best")
            else:
                stale += 1
                if stale >= patience:
                    break

    meta = meta or {}
    run = {"model_id": meta.get("model_id"), "revision": meta.get("revision"), "source": source,
           "subset_digest": subset_digest(train_rows), "best_epoch": best_epoch, "best_map": best_map,
           "epochs": epochs, "batch_size": batch_size, "lr": lr, "backbone_lr": backbone_lr,
           "weight_decay": weight_decay, "warmup_steps": warmup_steps, "workers": workers, "patience": patience,
           "seed": seed, "device": device, "amp": use_amp, "limit": limit,
           "torch": torch.__version__, "transformers": transformers.__version__}
    (out_dir / "run.json").write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"best_epoch": best_epoch, "best_map": best_map, "epochs_run": epochs_run, "out_dir": str(out_dir)}


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="DETR 계열 탐지기 미세조정 (도면 영역 3클래스)")
    ap.add_argument("--source", required=True)
    ap.add_argument("--model", required=True, choices=sorted(MODEL_IDS))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--limit", type=int, help="train과 val을 앞에서 N장으로 줄임 (연기 실행용)")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)

    if args.out.exists() and any(args.out.iterdir()) and not args.overwrite:
        print(f"비어 있지 않음: {args.out} (덮어쓰려면 --overwrite)", file=sys.stderr)
        return 1
    index = ManifestIndex.load()
    regions = RegionIndex.load(index.root)
    model_id, revision = MODEL_IDS[args.model], REVISIONS[args.model]
    torch.manual_seed(args.seed)
    try:
        model = load_model(model_id, REGION_CLASSES, revision)
    except OSError as e:
        first = (str(e).splitlines() or [""])[0]
        print(f"{model_id} (개정 {revision}): 모델을 받지 못함 ({first})\n내려받기 승인과 네트워크를 확인한다.", file=sys.stderr)
        return 1
    try:
        res = train(index, args.source, regions, model=model, out_dir=args.out,
                    meta={"model_id": model_id, "revision": revision}, epochs=args.epochs, batch_size=args.batch_size,
                    lr=args.lr, workers=args.workers, seed=args.seed, amp=args.amp, limit=args.limit)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"{args.out}: 최고 에폭 {res['best_epoch']} val mAP {res['best_map']:.4f} ({res['epochs_run']}에폭)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
