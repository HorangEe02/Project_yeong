"""구조 채널 GNN(GIN·GINE) SupCon 학습. 매니페스트 행으로 학습하고 seed를 고정하며 유형을 보류할 수 있다.

학습 행은 split이 train이고 raw_label이 보류 목록(structure.HOLDOUTS)에 없는 행이고, 라벨은 raw_label(--label category면 category)이다.
모델 하나마다 out_dir에 gnn_encoder.pt(앱이 읽는 체크포인트), emb.npz(rows 전체의 임베딩), train_log.json을 쓴다.

Usage:
    python -m evalkit.candidates.gnn_train --arch gin --out ROOT [--seeds 0 1 2] [--holdouts none a b]
    python -m evalkit.candidates.gnn_train --arch gin --untrained --out ROOT
    python -m evalkit.candidates.gnn_train --arch gin --label category --out ROOT   # ROOT/gin-cat, 표준 분할만
"""

import argparse
import copy
import hashlib
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch_geometric.data import Batch

from cadset.manifest import ManifestIndex
from evalkit import structure
from evalkit.retrieval import Embeddings, save_embeddings
from evalkit.runs import use_utf8_stdout


@dataclass(frozen=True)
class TrainConfig:
    epochs: int = 200
    batch: int = 256
    lr: float = 1e-3
    weight_decay: float = 1e-4
    temperature: float = 0.07
    subsample_ratio: float = 0.3
    hard_negative_ratio: float = 0.3
    hard_negative_k: int = 32
    hard_negative_start: int = 5
    hard_negative_refresh: int = 5
    noise_std: float = 0.01
    hidden: int = 128
    out_dim: int = 256
    num_layers: int = 4
    k_neighbors: int = 8


# ─────────────────────────────────────────────
# SupCon Loss (수치 안정성 개선)
# ─────────────────────────────────────────────

class SupConLoss(nn.Module):
    """Supervised Contrastive Loss (Khosla et al., 2020).

    v2: 수치 안정성을 위해 max-subtraction + clamp 적용.
    """

    def __init__(self, temperature: float = 0.07):
        super().__init__()
        self.temperature = temperature

    def forward(self, embeddings: torch.Tensor, labels: torch.Tensor) -> torch.Tensor:
        device = embeddings.device
        batch_size = embeddings.shape[0]

        if batch_size < 2:
            return torch.tensor(0.0, device=device, requires_grad=True)

        # 유사도 행렬 (L2-norm 보장)
        embeddings = F.normalize(embeddings, p=2, dim=1)
        sim_matrix = torch.matmul(embeddings, embeddings.T) / self.temperature

        # 수치 안정성: max subtraction
        sim_max, _ = sim_matrix.max(dim=1, keepdim=True)
        sim_matrix = sim_matrix - sim_max.detach()

        # 마스크
        self_mask = torch.eye(batch_size, dtype=torch.bool, device=device)
        labels_eq = labels.unsqueeze(0) == labels.unsqueeze(1)
        positive_mask = labels_eq & ~self_mask
        negative_mask = ~labels_eq & ~self_mask

        # positive가 없는 샘플 스킵
        has_positive = positive_mask.sum(dim=1) > 0
        if not has_positive.any():
            return torch.tensor(0.0, device=device, requires_grad=True)

        # exp
        exp_sim = torch.exp(sim_matrix)
        exp_sim = exp_sim.masked_fill(self_mask, 0.0)

        # denominator: all except self
        denom = exp_sim.sum(dim=1, keepdim=True).clamp(min=1e-8)

        # log prob
        log_prob = sim_matrix - torch.log(denom)

        # positive pairs 평균
        pos_log_prob = (log_prob * positive_mask.float()).sum(dim=1)
        pos_count = positive_mask.sum(dim=1).clamp(min=1).float()
        mean_log_prob = pos_log_prob / pos_count

        # loss (has_positive만)
        loss = -mean_log_prob[has_positive].mean()

        # NaN 방지
        if torch.isnan(loss) or torch.isinf(loss):
            return torch.tensor(0.0, device=device, requires_grad=True)

        return loss


# ─────────────────────────────────────────────
# Hard Negative Mining
# ─────────────────────────────────────────────

class HardNegativeMiner:
    """임베딩 공간에서 가까운 다른 카테고리 샘플을 hard negative로 식별.

    매 N 에폭마다 전체 train 임베딩을 받아,
    각 샘플의 k-NN 중 다른 카테고리인 것을 hard negative로 마킹.
    서브샘플링 시 hard negative 비율을 높여 학습 효과 극대화.
    """

    def __init__(self, k: int = 32, ratio: float = 0.3):
        self.k = k
        self.ratio = ratio  # 서브샘플에서 hard negative 비율
        self._hard_indices: set[int] = set()

    @torch.no_grad()
    def refresh(self, emb: torch.Tensor, labels: np.ndarray):
        """전체 train 임베딩으로 hard negative 인덱스 갱신."""
        all_emb = F.normalize(emb, p=2, dim=1)

        # 코사인 유사도 기반 k-NN
        sim_matrix = torch.matmul(all_emb, all_emb.T)
        n = len(labels)
        hard_set: set[int] = set()

        for i in range(n):
            topk_indices = sim_matrix[i].topk(min(self.k + 1, n)).indices[1:]  # self 제외
            for j in topk_indices.tolist():
                if labels[i] != labels[j]:
                    hard_set.add(i)
                    hard_set.add(j)
                    break  # 가장 가까운 hard negative만

        self._hard_indices = hard_set

    def subsample_with_hard(
        self, n_total: int, n_subsample: int, rng: np.random.Generator,
    ) -> np.ndarray:
        """hard negative를 우선 포함하는 서브샘플 인덱스 반환."""
        if not self._hard_indices:
            return rng.choice(n_total, size=n_subsample, replace=False)

        hard_list = np.array(sorted(self._hard_indices))
        n_hard = min(int(n_subsample * self.ratio), len(hard_list))
        n_random = n_subsample - n_hard

        hard_chosen = rng.choice(hard_list, size=n_hard, replace=False)
        remaining = np.setdiff1d(np.arange(n_total), hard_chosen)
        random_chosen = rng.choice(remaining, size=min(n_random, len(remaining)), replace=False)

        return np.concatenate([hard_chosen, random_chosen])


# ─────────────────────────────────────────────
# Graph Augmentation
# ─────────────────────────────────────────────

def augment_batch(batch, noise_std=0.01):
    """배치 전체에 가우시안 노이즈 (간소화 증강)."""
    noise = torch.randn_like(batch.x) * noise_std
    noise[:, :8] = 0  # one-hot 부분은 노이즈 안 줌
    batch.x = batch.x + noise
    return batch


# ─────────────────────────────────────────────
# Training
# ─────────────────────────────────────────────

def train_one_epoch(model, arch, graphs, order, batch_size, optimizer, criterion, noise_std):
    """1 에폭 학습 (CPU). order 순서대로 batch_size씩 자른다."""
    model.train()
    total_loss = 0.0
    n_batches = 0

    for i in range(0, len(order), batch_size):
        batch = augment_batch(Batch.from_data_list([graphs[j] for j in order[i:i + batch_size]]), noise_std)

        embeddings = structure.encode(model, arch, batch)
        loss = criterion(embeddings, batch.y)

        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()

        total_loss += loss.item()
        n_batches += 1

    return total_loss / max(n_batches, 1)


def train_encoder(graphs: list, labels: list[str], arch: str, seed: int,
                  cfg: TrainConfig = TrainConfig()) -> tuple[nn.Module, list[dict]]:
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model = structure.make_encoder(arch, hidden=cfg.hidden, out_dim=cfg.out_dim, num_layers=cfg.num_layers)

    classes = sorted(set(labels))
    label_ids = np.array([classes.index(x) for x in labels])
    # 원본 그래프는 다음 모델과 임베딩 추출이 다시 쓰므로 y는 얕은 복사본에만 붙인다
    train = []
    for g, y in zip(graphs, label_ids):
        g = copy.copy(g)
        g.y = torch.tensor(int(y), dtype=torch.long)
        train.append(g)

    optimizer = AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    scheduler = CosineAnnealingLR(optimizer, T_max=cfg.epochs)
    criterion = SupConLoss(temperature=cfg.temperature)
    miner = HardNegativeMiner(k=cfg.hard_negative_k, ratio=cfg.hard_negative_ratio) if cfg.hard_negative_ratio > 0 else None

    n = len(train)
    n_subsample = min(n, max(2 * cfg.batch, int(n * cfg.subsample_ratio)))
    log = []
    for epoch in range(cfg.epochs):
        hard = miner is not None and epoch >= cfg.hard_negative_start
        if hard and (epoch - cfg.hard_negative_start) % cfg.hard_negative_refresh == 0:
            miner.refresh(torch.from_numpy(structure.embed_graphs(model, arch, graphs)), label_ids)
            model.train()

        sub = miner.subsample_with_hard(n, n_subsample, rng) if hard else rng.choice(n, size=n_subsample, replace=False)
        loss = train_one_epoch(model, arch, train, rng.permutation(sub), cfg.batch, optimizer, criterion, cfg.noise_std)
        scheduler.step()
        log.append({"epoch": epoch, "loss": loss})

    model.eval()
    return model, log


def run_dir(root: Path, arch_dir: str, holdout: str, seed: int) -> Path:
    return root / arch_dir / f"{'std' if holdout == 'none' else 'ho' + holdout}-s{seed}"


def run_one(index, rows, graphs, arch: str, holdout: str, seed: int, out_dir: Path,
            cfg: TrainConfig = TrainConfig(), untrained: bool = False, label: str = "family") -> Path:
    t0 = time.perf_counter()
    field = {"family": "raw_label", "category": "category"}[label]
    # family는 키를 더하지 않는다: 옛 체크포인트와 바이트가 같아야 sha256 재현이 남는다
    extra = {} if label == "family" else {"label": label}
    held = structure.HOLDOUTS[holdout]
    train_idx = [i for i, r in enumerate(rows) if r.split == "train" and r.raw_label not in held]
    if untrained:
        torch.manual_seed(seed)
        model = structure.make_encoder(arch, hidden=cfg.hidden, out_dim=cfg.out_dim, num_layers=cfg.num_layers)
        epochs, families, n_train = [], [], 0
    else:
        labels = [getattr(rows[i], field) for i in train_idx]
        model, epochs = train_encoder([graphs[i] for i in train_idx], labels, arch, seed, cfg)
        families, n_train = sorted(set(labels)), len(train_idx)
    emb = structure.embed_graphs(model, arch, graphs)
    seconds = time.perf_counter() - t0

    ckpt_config = {
        "arch": arch,
        "in_channels": structure.load_app_gnn().NODE_FEATURE_DIM,
        "hidden_channels": cfg.hidden,
        "out_channels": cfg.out_dim,
        "num_layers": cfg.num_layers,
        "k_neighbors": cfg.k_neighbors,
        "exclude_layers": sorted(structure.EXCLUDE_LAYERS),
        "layer_hash": "crc32",
        "seed": seed,
        "holdout": holdout,
        "epochs": len(epochs),
        **extra,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = out_dir / "gnn_encoder.pt"
    torch.save({"model_state_dict": model.state_dict(), "config": ckpt_config, "categories": families}, ckpt_path)
    save_embeddings(Embeddings([r.path for r in rows], emb,
                               {"encoder": arch, "seed": str(seed), "holdout": holdout, **extra}), out_dir / "emb.npz")
    log = {
        "arch": arch, "seed": seed, "holdout": holdout, "untrained": untrained, **extra,
        "config": asdict(cfg), "checkpoint_config": ckpt_config,
        "families_trained": families, "n_train": n_train, "epochs": epochs, "seconds": seconds,
        "checkpoint_sha256": hashlib.sha256(ckpt_path.read_bytes()).hexdigest(),
    }
    (out_dir / "train_log.json").write_text(json.dumps(log, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_dir


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    ap = argparse.ArgumentParser(description="구조 채널 GNN SupCon 학습")
    ap.add_argument("--arch", required=True, choices=structure.ARCHS)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--holdouts", nargs="+", choices=sorted(structure.HOLDOUTS), default=None)
    ap.add_argument("--untrained", action="store_true")
    ap.add_argument("--source", default="synth")
    ap.add_argument("--epochs", type=int, default=TrainConfig.epochs)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--label", choices=("family", "category"), default="family")
    args = ap.parse_args(argv)
    if args.label == "category":
        if args.untrained or (args.holdouts is not None and args.holdouts != ["none"]):
            ap.error("--label category는 --untrained 없이 --holdouts none일 때만 쓴다")
        holdouts = ["none"]
    elif args.untrained:
        if args.arch != "gin" or (args.holdouts is not None and args.holdouts != ["none"]):
            ap.error("--untrained는 --arch gin, --holdouts none일 때만 쓴다")
        holdouts = ["none"]
    else:
        holdouts = args.holdouts or list(structure.HOLDOUTS)
    arch_dir = "gin-untrained" if args.untrained else args.arch + ("-cat" if args.label == "category" else "")
    jobs = [(seed, h, run_dir(args.out, arch_dir, h, seed)) for seed in args.seeds for h in holdouts]

    existing = [d for _, _, d in jobs if (d / "emb.npz").exists()]
    if existing and not args.overwrite:
        for d in existing:
            print(f"{d}: 이미 있음 (--overwrite로 덮어쓴다)", file=sys.stderr)
        return 1

    index = ManifestIndex.load()
    rows = sorted(index.select(source=args.source, labeled=True), key=lambda r: r.path)
    if not rows:
        print(f"{args.source}: 라벨 있는 행이 없음", file=sys.stderr)
        return 1
    graphs = structure.load_graphs(index, rows)
    cfg = TrainConfig(epochs=args.epochs)
    for seed, holdout, d in jobs:
        run_one(index, rows, graphs, args.arch, holdout, seed, d, cfg, untrained=args.untrained, label=args.label)
        log = json.loads((d / "train_log.json").read_text(encoding="utf-8"))
        losses = f"{log['epochs'][0]['loss']:.4f} -> {log['epochs'][-1]['loss']:.4f}" if log["epochs"] else "-"
        print(f"{arch_dir}/{d.name}: {log['n_train']}행, loss {losses}, {log['seconds']:.1f}s")
    return 0


if __name__ == "__main__":
    torch.set_num_threads(1)
    raise SystemExit(main())
