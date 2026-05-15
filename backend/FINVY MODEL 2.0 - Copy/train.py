"""
train.py  —  Finvy Walk-Forward Trainer  (Phase 2 fixes)
=========================================================
Phase 2 fixes applied:
  2.1  ASYMMETRIC HUBER LOSS
         → penalizes wrong-direction predictions on extreme-move days 5x harder
         → fixes prediction dampening ("model says -3% when truth is -15%")
  2.3  QUANTILE REGRESSION HEADS
         → model outputs [q10, q25, q50, q75, q90] instead of single scalar
         → gives full uncertainty range: "base case -8%, worst case -18%"
  2.4  EXTREME MOVE OVERSAMPLING
         → samples with |return| > 5% are oversampled 10x in each batch
         → model sees shock days far more often during training

Usage:
  python train.py                          # default config
  python train.py --epochs 100 --folds 5
  python train.py --checkpoint models/finvy_v1.pt --resume
"""

import argparse
import json
import logging
import pickle
import time
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, TensorDataset, WeightedRandomSampler
from torch.optim.lr_scheduler import CosineAnnealingLR, OneCycleLR

from model import FinvyModel, ModelConfig, RLHFFineTuner, MultiHorizonFusionHead

logging.basicConfig(
    level   = logging.INFO,
    format  = "%(asctime)s  %(levelname)s  %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("training.log"),
    ]
)
log = logging.getLogger("trainer")


# ── Training config ───────────────────────────────────────────────────────────

@dataclass
class TrainConfig:
    dataset_path:   str   = "data/dataset.pkl"
    models_dir:     str   = "models"
    n_folds:        int   = 5
    val_ratio:      float = 0.15
    test_ratio:     float = 0.10
    epochs:         int   = 80
    batch_size:     int   = 64
    lr:             float = 3e-4
    weight_decay:   float = 1e-4
    grad_clip:      float = 1.0
    patience:       int   = 12
    min_delta:      float = 1e-5

    # 2.1 Asymmetric loss params
    huber_delta:        float = 0.5    # Huber transition point (~0.5 sigma for vol-normalized alpha)
    extreme_threshold:  float = 2.0    # 2-sigma move = "extreme day" (vol-normalized)
    extreme_penalty:    float = 5.0    # wrong-direction penalty multiplier (unchanged)

    # 2.4 Oversampling
    oversample_extreme: bool  = True   # oversample extreme-move days
    oversample_factor:  int   = 10     # extreme days appear this many times more

    # Direction accuracy early stopping
    min_delta_dir:  float = 0.005   # 0.5% improvement threshold

    device:         str   = "cpu"
    checkpoint:     str   = None
    resume:         bool  = False

    # Quantile heads config (mirrors ModelConfig.quantiles)
    quantiles: tuple = (0.10, 0.25, 0.50, 0.75, 0.90)


# ══════════════════════════════════════════════════════════════════════════════
# 2.1  Asymmetric Huber Loss
#      Fixes prediction dampening by heavily penalizing the model when:
#        - the move is large (|target| > extreme_threshold)
#        - AND the model predicted the wrong direction (sign mismatch)
# ══════════════════════════════════════════════════════════════════════════════

class AsymmetricHuberLoss(nn.Module):
    """
    Extended Huber loss that adds an asymmetric penalty for extreme days.

    Standard Huber handles normal noise well.
    The extra penalty term specifically targets the "model plays safe"
    failure mode where it predicts -3% when the truth is -15%.

    Loss = HuberLoss(pred, target)
         + extreme_penalty × |pred - target| × wrong_direction_mask × extreme_mask

    extreme_mask        : 1 where |target| > extreme_threshold
    wrong_direction_mask: 1 where sign(pred) ≠ sign(target)
    """

    def __init__(
        self,
        delta:             float = 0.01,
        extreme_threshold: float = 0.05,
        extreme_penalty:   float = 5.0,
    ):
        super().__init__()
        self.delta             = delta
        self.extreme_threshold = extreme_threshold
        self.extreme_penalty   = extreme_penalty

    def forward(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        # pred, target: (B,)  for single-output  OR
        # pred: (B, Q), target: (B,)  for quantile output — use median (q50 = index 2)

        # For quantile output, extract median for the asymmetric penalty
        if pred.dim() == 2:
            pred_for_penalty = pred[:, 2]   # q50 = median
        else:
            pred_for_penalty = pred

        # ── Standard Huber loss ────────────────────────────────────────────
        if pred.dim() == 2:
            # Quantile loss (handled in QuantileLoss below)
            # This class only adds the asymmetric penalty on top
            base_loss = torch.tensor(0.0, device=pred.device)
        else:
            base_loss = F.huber_loss(pred, target, delta=self.delta)

        # ── Asymmetric extreme-day penalty ─────────────────────────────────
        extreme_mask       = (target.abs() > self.extreme_threshold).float()
        wrong_dir_mask     = ((torch.sign(pred_for_penalty) != torch.sign(target)).float())
        error_magnitude    = (pred_for_penalty - target).abs()

        extreme_penalty    = (
            self.extreme_penalty
            * error_magnitude
            * wrong_dir_mask
            * extreme_mask
        )

        n_extreme = int(extreme_mask.sum().item())
        if n_extreme > 0:
            log.debug(
                f"  [loss] {n_extreme} extreme days in batch | "
                f"penalty={extreme_penalty.mean().item():.5f}"
            )

        return base_loss + extreme_penalty.mean()


# ══════════════════════════════════════════════════════════════════════════════
# 2.3  Quantile Loss
#      Paired with the quantile regression heads in model.py.
#      Predicts 5 quantiles simultaneously:
#        q10 = pessimistic case, q50 = median, q90 = optimistic case
# ══════════════════════════════════════════════════════════════════════════════

class QuantileLoss(nn.Module):
    """
    Pinball / quantile regression loss.
    For each quantile q and sample:
      loss = q × (target - pred)      if target > pred  (underestimation)
           = (q-1) × (target - pred)  if target ≤ pred  (overestimation)

    Averaged across all quantiles and samples.
    Ensures quantile ordering via monotonicity constraint in model.py.
    """

    def __init__(self, quantiles: tuple = (0.10, 0.25, 0.50, 0.75, 0.90)):
        super().__init__()
        self.quantiles = quantiles

    def forward(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        # pred:   (B, Q)  — Q quantile predictions per sample
        # target: (B,)    — single ground truth per sample

        target = target.view(-1)                       # (B,)
        losses = []

        for i, q in enumerate(self.quantiles):
            err  = target - pred[:, i]
            loss = torch.max(q * err, (q - 1) * err)
            losses.append(loss.mean())

        return torch.stack(losses).mean()


class DirectionalLoss(nn.Module):
    """
    BCE loss on soft-sign of q50 prediction vs true direction.
    Sigmoid with high temperature approximates hard sign but preserves gradients.
    """

    def __init__(self, temperature: float = 10.0):
        super().__init__()
        self.temperature = temperature

    def forward(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        if pred.dim() == 2:
            q50 = pred[:, 2]
        else:
            q50 = pred
        direction_pred = torch.sigmoid(q50 * self.temperature)
        direction_true = (target > 0).float()
        return F.binary_cross_entropy(direction_pred, direction_true)


class ConfidencePenalty(nn.Module):
    """
    Extra penalty when the model is confident AND wrong-direction.
    Penalizes |q50| * wrong_direction_mask.
    """

    def __init__(self, scale: float = 2.0):
        super().__init__()
        self.scale = scale

    def forward(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        if pred.dim() == 2:
            q50 = pred[:, 2]
        else:
            q50 = pred
        wrong_dir = (torch.sign(q50) != torch.sign(target)).float()
        penalty = (q50.abs() * wrong_dir).mean() * self.scale
        return penalty


# ══════════════════════════════════════════════════════════════════════════════
# Combined loss: QuantileLoss + DirectionalLoss + ConfidencePenalty + AsymmetricPenalty
# ══════════════════════════════════════════════════════════════════════════════

class CombinedLoss(nn.Module):
    """
    Full training loss: quantile regression + asymmetric extreme penalty.
    Direction signal comes only from the auxiliary direction head BCE in MultiHorizonLoss.
    """

    def __init__(self, cfg: TrainConfig):
        super().__init__()
        self.quantile_loss = QuantileLoss(quantiles=cfg.quantiles)
        self.asym_penalty  = AsymmetricHuberLoss(
            delta             = cfg.huber_delta,
            extreme_threshold = cfg.extreme_threshold,
            extreme_penalty   = cfg.extreme_penalty,
        )

    def forward(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        q_loss    = self.quantile_loss(pred, target)
        asym_loss = self.asym_penalty(pred, target)
        return 0.65 * q_loss + 0.35 * asym_loss


class MultiHorizonLoss(nn.Module):
    """
    Trains all horizon heads (1d, 5d, 20d) simultaneously.
    Each horizon gets its own CombinedLoss + direction head BCE loss.
    1-day horizon gets 1.2x weight since it's the primary target.
    """

    def __init__(self, cfg: TrainConfig):
        super().__init__()
        self.horizons = [1, 5, 20]
        self.horizon_weights = {1: 1.2, 5: 0.8, 20: 1.0}

        horizon_scale = {1: 1.0, 5: 1.5, 20: 2.0}
        self.losses = nn.ModuleDict()
        for h in self.horizons:
            s = horizon_scale[h]
            h_cfg = TrainConfig(
                huber_delta       = cfg.huber_delta * s,
                extreme_threshold = cfg.extreme_threshold * s,
                extreme_penalty   = cfg.extreme_penalty,
                quantiles         = cfg.quantiles,
            )
            self.losses[str(h)] = CombinedLoss(h_cfg)

    def forward(
        self,
        pred_dict:   dict[str, torch.Tensor],
        target_dict: dict[str, torch.Tensor],
        mask_dict:   dict[str, torch.Tensor] = None,
        dir_pred_dict: dict[str, torch.Tensor] = None,
    ) -> tuple[torch.Tensor, dict[str, float]]:
        total = torch.tensor(0.0, device=next(iter(pred_dict.values())).device)
        per_horizon = {}
        for h in self.horizons:
            h_str = str(h)
            if h_str not in pred_dict or h_str not in target_dict:
                continue
            pred_h   = pred_dict[h_str]
            target_h = target_dict[h_str]
            if mask_dict and h_str in mask_dict:
                mask = mask_dict[h_str]
                valid = mask > 0.5
                if valid.sum() == 0:
                    continue
                pred_h   = pred_h[valid]
                target_h = target_h[valid]
            h_loss = self.losses[h_str](pred_h, target_h)

            # Direction head BCE loss
            if dir_pred_dict and h_str in dir_pred_dict:
                dir_pred = dir_pred_dict[h_str]
                if mask_dict and h_str in mask_dict:
                    dir_pred = dir_pred[valid]
                dir_true = (target_h > 0).float().unsqueeze(1)
                dir_bce = F.binary_cross_entropy(dir_pred, dir_true)
                h_loss = h_loss + 0.05 * dir_bce

            weighted = h_loss * self.horizon_weights[h]
            total = total + weighted
            per_horizon[h_str] = h_loss.item()
        return total, per_horizon


# ══════════════════════════════════════════════════════════════════════════════
# 2.4  Extreme move oversampling
#      Samples with |return| > extreme_threshold are given higher weight
#      so they appear proportionally more often in each training batch.
# ══════════════════════════════════════════════════════════════════════════════

def make_weighted_sampler(
    y:                  torch.Tensor,
    extreme_threshold:  float = 0.05,
    oversample_factor:  int   = 10,
    y_5d:               torch.Tensor = None,
    y_20d:              torch.Tensor = None,
) -> WeightedRandomSampler:
    """
    Creates a WeightedRandomSampler that oversamples extreme-move days
    so the model sees rare tail events more often during training.
    """
    # Extreme-day oversampling (across all horizons)
    is_extreme = (y.abs() > extreme_threshold).float()
    if y_5d is not None:
        is_extreme_5d = (y_5d.abs() > extreme_threshold * 1.5).float()
        is_extreme = torch.max(is_extreme, is_extreme_5d)
    if y_20d is not None:
        is_extreme_20d = (y_20d.abs() > extreme_threshold * 2.0).float()
        is_extreme = torch.max(is_extreme, is_extreme_20d)

    weights = 1.0 + (oversample_factor - 1) * is_extreme

    n_extreme = int(is_extreme.sum().item())
    log.info(
        f"  [sampler] extreme (any horizon)={n_extreme} ({n_extreme/len(y)*100:.1f}%) | "
        f"oversample={oversample_factor}x"
    )

    return WeightedRandomSampler(
        weights     = weights,
        num_samples = len(y),
        replacement = True,
    )


# ── Walk-forward splitter ─────────────────────────────────────────────────────

def walk_forward_splits(
    n_samples:  int,
    n_folds:    int,
    val_ratio:  float,
    test_ratio: float,
    embargo:    int = 30,
) -> list[dict]:
    test_start = int(n_samples * (1 - test_ratio))
    train_pool = test_start
    min_train  = min(64, max(8, train_pool // 4))
    fold_size  = train_pool // n_folds
    splits     = []

    for i in range(1, n_folds + 1):
        fold_end  = fold_size * i
        min_val   = min(64, max(4, fold_end // 4))
        val_size  = max(int(fold_end * val_ratio), min_val)
        val_size  = min(val_size, max(1, fold_end - min_train - embargo))

        val_start = fold_end - val_size
        train_end = val_start - embargo

        if train_end < min_train:
            continue

        splits.append({
            "fold":  i,
            "train": (0, train_end),
            "val":   (val_start, fold_end),
            "test":  (test_start, n_samples),
        })

    return splits


def per_ticker_walk_forward_splits(
    ticker_ids: torch.Tensor,
    n_folds:    int,
    val_ratio:  float,
    test_ratio: float,
    embargo:    int = 30,
) -> list[dict]:
    """
    Walk-forward splits that respect per-ticker temporal ordering.
    Each ticker gets its own expanding-window split, then indices
    are combined across tickers for each fold. This prevents data
    leakage where future data from one ticker appears in training
    while past data from another ticker is in validation.
    """
    ticker_ids_np = ticker_ids.numpy()
    unique_tickers = np.unique(ticker_ids_np)

    all_splits = []
    for fold_num in range(1, n_folds + 1):
        train_idx = []
        val_idx   = []
        test_idx  = []

        for tid in unique_tickers:
            t_indices = np.where(ticker_ids_np == tid)[0]
            n = len(t_indices)
            if n < 64:
                continue

            test_start = int(n * (1 - test_ratio))
            train_pool = test_start
            fold_size  = max(1, train_pool // n_folds)
            fold_end   = min(fold_size * fold_num, train_pool)

            min_train = min(32, max(8, fold_end // 4))
            min_val   = max(4, int(fold_end * 0.1))
            val_size  = max(int(fold_end * val_ratio), min_val)
            val_size  = min(val_size, max(1, fold_end - min_train - embargo))

            val_start = fold_end - val_size
            train_end = val_start - embargo

            if train_end < min_train:
                continue

            train_idx.extend(t_indices[:train_end].tolist())
            val_idx.extend(t_indices[val_start:fold_end].tolist())
            test_idx.extend(t_indices[test_start:].tolist())

        if len(train_idx) > 64 and len(val_idx) > 0:
            all_splits.append({
                "fold":      fold_num,
                "train_idx": np.array(train_idx, dtype=np.int64),
                "val_idx":   np.array(val_idx,   dtype=np.int64),
                "test_idx":  np.array(test_idx,  dtype=np.int64),
            })

    return all_splits


# ── Metrics ───────────────────────────────────────────────────────────────────

def compute_metrics(
    y_true:  np.ndarray,
    y_pred:  np.ndarray,         # median (q50) predictions
    y_q10:   np.ndarray = None,  # pessimistic
    y_q90:   np.ndarray = None,  # optimistic
    extreme_threshold: float = 0.05,
) -> dict:
    mae      = float(np.abs(y_true - y_pred).mean())
    rmse     = float(np.sqrt(((y_true - y_pred) ** 2).mean()))
    dir_acc  = float((np.sign(y_true) == np.sign(y_pred)).mean())
    pnl      = y_true * np.sign(y_pred)
    sharpe   = float(pnl.mean() / (pnl.std() + 1e-8))

    # Extreme day directional accuracy (most important metric)
    extreme_mask = np.abs(y_true) > extreme_threshold
    if extreme_mask.sum() > 0:
        extreme_dir_acc = float(
            (np.sign(y_true[extreme_mask]) == np.sign(y_pred[extreme_mask])).mean()
        )
    else:
        extreme_dir_acc = float("nan")

    metrics = {
        "mae":                round(mae,            6),
        "rmse":               round(rmse,           6),
        "dir_accuracy":       round(dir_acc,        4),
        "extreme_dir_acc":    round(extreme_dir_acc,4) if not np.isnan(extreme_dir_acc) else None,
        "sharpe_proxy":       round(sharpe,         4),
        "n_extreme_days":     int(extreme_mask.sum()),
    }

    # Interval coverage: what % of true values fall within [q10, q90]?
    if y_q10 is not None and y_q90 is not None:
        coverage_80 = float(
            np.mean((y_true >= y_q10) & (y_true <= y_q90))
        )
        avg_interval = float((y_q90 - y_q10).mean())
        metrics["interval_coverage_80pct"] = round(coverage_80, 4)
        metrics["avg_interval_width"]      = round(avg_interval, 6)

    return metrics


# ── Training loop for one fold ────────────────────────────────────────────────

def train_fold(
    model:    FinvyModel,
    X_seq:    torch.Tensor,
    X_tab:    torch.Tensor,
    y:        torch.Tensor,
    splits:   dict,
    cfg:      TrainConfig,
    device:   torch.device,
    fold_idx: int,
    y_5d:     torch.Tensor = None,
    y_20d:    torch.Tensor = None,
    mask_5d:  torch.Tensor = None,
    mask_20d: torch.Tensor = None,
    ticker_ids: torch.Tensor = None,
) -> dict:

    if "train_idx" in splits:
        t_idx = torch.from_numpy(splits["train_idx"]).long()
        v_idx = torch.from_numpy(splits["val_idx"]).long()
    else:
        t_s, t_e = splits["train"]
        v_s, v_e = splits["val"]
        t_idx = torch.arange(t_s, t_e)
        v_idx = torch.arange(v_s, v_e)

    train_y   = y[t_idx]
    train_seq = X_seq[t_idx]
    train_tab = X_tab[t_idx]
    train_tids = ticker_ids[t_idx] if ticker_ids is not None else None
    val_tids   = ticker_ids[v_idx] if ticker_ids is not None else None

    multi_horizon = y_5d is not None and y_20d is not None
    if multi_horizon:
        train_y5  = y_5d[t_idx]
        train_y20 = y_20d[t_idx]
        train_m5  = mask_5d[t_idx]  if mask_5d  is not None else torch.ones_like(train_y5)
        train_m20 = mask_20d[t_idx] if mask_20d is not None else torch.ones_like(train_y20)
        if train_tids is not None:
            train_ds  = TensorDataset(train_seq, train_tab, train_y, train_y5, train_y20, train_m5, train_m20, train_tids)
        else:
            train_ds  = TensorDataset(train_seq, train_tab, train_y, train_y5, train_y20, train_m5, train_m20)
        val_m5  = mask_5d[v_idx]  if mask_5d  is not None else torch.ones(len(v_idx))
        val_m20 = mask_20d[v_idx] if mask_20d is not None else torch.ones(len(v_idx))
        if val_tids is not None:
            val_ds    = TensorDataset(X_seq[v_idx], X_tab[v_idx], y[v_idx], y_5d[v_idx], y_20d[v_idx], val_m5, val_m20, val_tids)
        else:
            val_ds    = TensorDataset(X_seq[v_idx], X_tab[v_idx], y[v_idx], y_5d[v_idx], y_20d[v_idx], val_m5, val_m20)
    else:
        if train_tids is not None:
            train_ds  = TensorDataset(train_seq, train_tab, train_y, train_tids)
            val_ds    = TensorDataset(X_seq[v_idx], X_tab[v_idx], y[v_idx], val_tids)
        else:
            train_ds  = TensorDataset(train_seq, train_tab, train_y)
            val_ds    = TensorDataset(X_seq[v_idx], X_tab[v_idx], y[v_idx])

    # 2.4: Weighted sampler for extreme oversampling (all horizons)
    if cfg.oversample_extreme:
        sampler  = make_weighted_sampler(
            train_y,
            extreme_threshold = cfg.extreme_threshold,
            oversample_factor = cfg.oversample_factor,
            y_5d  = train_y5  if multi_horizon else None,
            y_20d = train_y20 if multi_horizon else None,
        )
        train_dl = DataLoader(
            train_ds, batch_size=cfg.batch_size,
            sampler=sampler, num_workers=0
        )
    else:
        train_dl = DataLoader(
            train_ds, batch_size=cfg.batch_size,
            shuffle=True, num_workers=0
        )

    val_dl = DataLoader(val_ds, batch_size=cfg.batch_size, shuffle=False, num_workers=0)

    optimizer = torch.optim.AdamW(
        model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay
    )
    scheduler = CosineAnnealingLR(optimizer, T_max=cfg.epochs, eta_min=1e-6)

    if multi_horizon:
        criterion = MultiHorizonLoss(cfg)
    else:
        criterion = CombinedLoss(cfg)

    best_val_loss  = float("inf")
    best_dir_acc   = 0.0
    patience_count = 0
    best_state     = None
    history        = []

    for epoch in range(1, cfg.epochs + 1):
        # ── Train ──────────────────────────────────────────────────────────
        model.train()
        train_losses = []

        for batch in train_dl:
            xb_seq = batch[0].to(device)
            xb_tab = batch[1].to(device)
            tid_batch = batch[-1].to(device) if ticker_ids is not None else None

            if multi_horizon:
                yb_1d  = batch[2].to(device)
                yb_5d  = batch[3].to(device)
                yb_20d = batch[4].to(device)
                mb_5d  = batch[5].to(device)
                mb_20d = batch[6].to(device)

                pred_dict, dir_dict = model.forward_all_horizons(xb_seq, xb_tab, ticker_id=tid_batch)
                target_dict = {"1": yb_1d, "5": yb_5d, "20": yb_20d}
                mask_dict   = {"5": mb_5d, "20": mb_20d}
                loss, _ = criterion(pred_dict, target_dict, mask_dict, dir_pred_dict=dir_dict)
            else:
                yb = batch[2].to(device)
                pred, _ = model(xb_seq, xb_tab, ticker_id=tid_batch)
                loss = criterion(pred, yb)

            optimizer.zero_grad()
            loss.backward()

            nn.utils.clip_grad_norm_(model.parameters(), cfg.grad_clip)
            optimizer.step()
            train_losses.append(loss.item())

        # ── Validate ───────────────────────────────────────────────────────
        model.eval()
        val_losses   = []
        # Per-horizon collection for metrics (use 1d as primary)
        y_true_all   = []
        y_median_all = []
        y_q10_all    = []
        y_q90_all    = []
        per_horizon_losses = {str(h): [] for h in [1, 5, 20]}

        with torch.no_grad():
            for batch in val_dl:
                xb_seq = batch[0].to(device)
                xb_tab = batch[1].to(device)
                tid_batch = batch[-1].to(device) if ticker_ids is not None else None

                if multi_horizon:
                    yb_1d  = batch[2]
                    yb_5d  = batch[3]
                    yb_20d = batch[4]
                    mb_5d  = batch[5]
                    mb_20d = batch[6]

                    pred_dict, dir_dict_val = model.forward_all_horizons(xb_seq, xb_tab, ticker_id=tid_batch)
                    pred_dict_cpu = {k: v.cpu() for k, v in pred_dict.items()}
                    dir_dict_cpu = {k: v.cpu() for k, v in dir_dict_val.items()}
                    target_dict = {"1": yb_1d, "5": yb_5d, "20": yb_20d}
                    mask_dict   = {"5": mb_5d, "20": mb_20d}
                    loss, h_losses = criterion(pred_dict_cpu, target_dict, mask_dict, dir_pred_dict=dir_dict_cpu)
                    val_losses.append(loss.item())
                    for h_str, h_loss in h_losses.items():
                        per_horizon_losses[h_str].append(h_loss)

                    pred_1d = pred_dict_cpu["1"]
                    y_true_all.append(yb_1d.numpy())
                    y_median_all.append(pred_1d[:, 2].numpy())
                    y_q10_all.append(pred_1d[:, 0].numpy())
                    y_q90_all.append(pred_1d[:, 4].numpy())
                else:
                    yb = batch[2]
                    pred, _ = model(xb_seq, xb_tab, ticker_id=tid_batch)
                    pred = pred.cpu()
                    loss = criterion(pred, yb)
                    val_losses.append(loss.item())

                    y_true_all.append(yb.numpy())
                    y_median_all.append(pred[:, 2].numpy())
                    y_q10_all.append(pred[:, 0].numpy())
                    y_q90_all.append(pred[:, 4].numpy())

        avg_train = float(np.mean(train_losses))
        avg_val   = float(np.mean(val_losses))
        metrics   = compute_metrics(
            np.concatenate(y_true_all),
            np.concatenate(y_median_all),
            np.concatenate(y_q10_all),
            np.concatenate(y_q90_all),
            extreme_threshold=cfg.extreme_threshold,
        )

        epoch_entry = {
            "epoch":      epoch,
            "train_loss": round(avg_train, 6),
            "val_loss":   round(avg_val,   6),
            **metrics,
        }
        if multi_horizon:
            for h_str, losses in per_horizon_losses.items():
                if losses:
                    epoch_entry[f"val_loss_{h_str}d"] = round(float(np.mean(losses)), 6)
        history.append(epoch_entry)

        if epoch % 10 == 0 or epoch == 1:
            horizon_info = ""
            if multi_horizon:
                horizon_info = "  " + "  ".join(
                    f"loss_{h}d={np.mean(per_horizon_losses[h]):.5f}"
                    for h in ["1", "5", "20"] if per_horizon_losses[h]
                )
            log.info(
                f"  Fold {fold_idx} | Ep {epoch:3d}/{cfg.epochs} | "
                f"train={avg_train:.5f}  val={avg_val:.5f} | "
                f"dirAcc={metrics['dir_accuracy']:.3f}  "
                f"extremeAcc={metrics.get('extreme_dir_acc','?')}  "
                f"sharpe={metrics['sharpe_proxy']:.3f}"
                f"{horizon_info}"
            )

        # ── Early stopping on val_loss ─────────────────────────────────
        scheduler.step()
        val_dir_acc = metrics["dir_accuracy"]
        if val_dir_acc > best_dir_acc:
            best_dir_acc = val_dir_acc
        if avg_val < best_val_loss - cfg.min_delta:
            best_val_loss = avg_val
            patience_count = 0
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
        else:
            patience_count += 1
            if patience_count >= cfg.patience:
                log.info(
                    f"  Early stop at epoch {epoch} (patience={cfg.patience}, "
                    f"best_dir_acc={best_dir_acc:.4f}, best_val_loss={best_val_loss:.4f})"
                )
                break

    if best_state:
        model.load_state_dict(best_state)

    return {"history": history, "best_val_loss": best_val_loss}


# ── Final test evaluation ─────────────────────────────────────────────────────

def evaluate_test(
    model:      FinvyModel,
    X_seq:      torch.Tensor,
    X_tab:      torch.Tensor,
    y:          torch.Tensor,
    test_slice: tuple,
    device:     torch.device,
    cfg:        TrainConfig,
    y_5d:       torch.Tensor = None,
    y_20d:      torch.Tensor = None,
    ticker_ids: torch.Tensor = None,
    extreme_threshold: float = 0.05,
) -> dict:

    if isinstance(test_slice, np.ndarray):
        t_idx = torch.from_numpy(test_slice).long()
    else:
        t_s, t_e = test_slice
        t_idx = torch.arange(t_s, t_e)
    test_tids = ticker_ids[t_idx] if ticker_ids is not None else None

    multi_horizon = y_5d is not None and y_20d is not None
    if multi_horizon:
        if test_tids is not None:
            test_ds_mh = TensorDataset(X_seq[t_idx], X_tab[t_idx], y[t_idx], y_5d[t_idx], y_20d[t_idx], test_tids)
        else:
            test_ds_mh = TensorDataset(X_seq[t_idx], X_tab[t_idx], y[t_idx], y_5d[t_idx], y_20d[t_idx])
        test_dl    = DataLoader(test_ds_mh, batch_size=128, shuffle=False)
    else:
        if test_tids is not None:
            test_ds = TensorDataset(X_seq[t_idx], X_tab[t_idx], y[t_idx], test_tids)
        else:
            test_ds = TensorDataset(X_seq[t_idx], X_tab[t_idx], y[t_idx])
        test_dl  = DataLoader(test_ds, batch_size=128, shuffle=False)

    model.eval()

    # Per-horizon collectors
    collectors = {}
    for h_str in ["1", "5", "20"]:
        collectors[h_str] = {"true": [], "median": [], "q10": [], "q90": [], "std": []}

    for batch in test_dl:
        xb_seq = batch[0].to(device)
        xb_tab = batch[1].to(device)
        tid_batch = batch[-1].to(device) if ticker_ids is not None else None

        with torch.no_grad():
            pred_dict, _ = model.forward_all_horizons(xb_seq, xb_tab, ticker_id=tid_batch)
            pred_dict = {k: v.cpu() for k, v in pred_dict.items()}

        # 1d targets always available
        collectors["1"]["true"].append(batch[2].numpy())
        pred_1d = pred_dict["1"]
        collectors["1"]["median"].append(pred_1d[:, 2].numpy())
        collectors["1"]["q10"].append(pred_1d[:, 0].numpy())
        collectors["1"]["q90"].append(pred_1d[:, 4].numpy())
        collectors["1"]["std"].append(pred_1d.std(dim=1).numpy())

        if multi_horizon:
            for h_str, batch_idx in [("5", 3), ("20", 4)]:
                collectors[h_str]["true"].append(batch[batch_idx].numpy())
                pred_h = pred_dict[h_str]
                collectors[h_str]["median"].append(pred_h[:, 2].numpy())
                collectors[h_str]["q10"].append(pred_h[:, 0].numpy())
                collectors[h_str]["q90"].append(pred_h[:, 4].numpy())
                collectors[h_str]["std"].append(pred_h.std(dim=1).numpy())

    # Compute metrics for 1d (primary)
    y_true   = np.concatenate(collectors["1"]["true"])
    y_median = np.concatenate(collectors["1"]["median"])
    y_q10    = np.concatenate(collectors["1"]["q10"])
    y_q90    = np.concatenate(collectors["1"]["q90"])
    y_std    = np.concatenate(collectors["1"]["std"])

    metrics = compute_metrics(
        y_true, y_median, y_q10, y_q90,
        extreme_threshold=extreme_threshold,
    )
    metrics["avg_uncertainty"] = round(float(y_std.mean()), 6)
    within_1std = float(np.mean(np.abs(y_true - y_median) < y_std))
    metrics["calibration_1spread"] = round(within_1std, 4)

    # Compute metrics for 5d and 20d horizons
    if multi_horizon:
        for h_str in ["5", "20"]:
            if collectors[h_str]["true"]:
                h_true   = np.concatenate(collectors[h_str]["true"])
                h_median = np.concatenate(collectors[h_str]["median"])
                h_q10    = np.concatenate(collectors[h_str]["q10"])
                h_q90    = np.concatenate(collectors[h_str]["q90"])
                h_scale = 1.5 if h_str == "5" else 2.0
                h_metrics = compute_metrics(
                    h_true, h_median, h_q10, h_q90,
                    extreme_threshold=extreme_threshold * h_scale,
                )
                for k, v in h_metrics.items():
                    metrics[f"{k}_{h_str}d"] = v

    return metrics


# ── Checkpoint helpers ────────────────────────────────────────────────────────

def save_checkpoint(model: FinvyModel, cfg: ModelConfig, path: Path, meta: dict,
                    tab_means=None, tab_stds=None):
    ckpt = {
        "model_state":  model.state_dict(),
        "model_config": cfg.__dict__,
        "meta":         meta,
        "saved_at":     datetime.now().isoformat(),
    }
    if tab_means is not None:
        ckpt["tab_means"] = tab_means
    if tab_stds is not None:
        ckpt["tab_stds"] = tab_stds
    torch.save(ckpt, path)
    log.info(f"Checkpoint saved -> {path}")


def load_checkpoint(path: str, device: torch.device) -> tuple[FinvyModel, dict]:
    ckpt  = torch.load(path, map_location=device, weights_only=False)
    cfg   = ModelConfig(**ckpt["model_config"])
    model = FinvyModel(cfg).to(device)
    model.load_state_dict(ckpt["model_state"])
    return model, ckpt.get("meta", {})


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset",    default="data/dataset.pkl")
    parser.add_argument("--models_dir", default="models")
    parser.add_argument("--epochs",     type=int,   default=80)
    parser.add_argument("--folds",      type=int,   default=5)
    parser.add_argument("--batch_size", type=int,   default=64)
    parser.add_argument("--lr",         type=float, default=3e-4)
    parser.add_argument("--patience",   type=int,   default=12)
    parser.add_argument("--device",     default="auto", choices=["auto","cuda","cpu"])
    parser.add_argument("--require_cuda",  action="store_true")
    parser.add_argument("--no_oversample", action="store_true",
                        help="Disable extreme-move oversampling (ablation study)")
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--resume",     action="store_true")
    args = parser.parse_args()

    if args.device == "auto":
        selected_device = "cuda" if torch.cuda.is_available() else "cpu"
    else:
        selected_device = args.device

    if args.require_cuda and not torch.cuda.is_available():
        raise RuntimeError("--require_cuda set but CUDA unavailable")

    if selected_device == "cuda" and not torch.cuda.is_available():
        log.warning("CUDA requested but unavailable. Falling back to CPU.")
        selected_device = "cpu"

    cfg = TrainConfig(
        dataset_path      = args.dataset,
        models_dir        = args.models_dir,
        n_folds           = args.folds,
        epochs            = args.epochs,
        batch_size        = args.batch_size,
        lr                = args.lr,
        patience          = args.patience,
        checkpoint        = args.checkpoint,
        resume            = args.resume,
        device            = selected_device,
        oversample_extreme= not args.no_oversample,
    )

    log.info(f"Device:            {cfg.device}")
    log.info(f"Oversample extreme:{cfg.oversample_extreme} (factor={cfg.oversample_factor}x)")
    log.info(f"Extreme threshold (config): ±{cfg.extreme_threshold:.3f}")
    log.info(f"Extreme penalty:   {cfg.extreme_penalty}x")
    if cfg.device == "cuda":
        log.info(f"CUDA device:       {torch.cuda.get_device_name(0)}")

    device = torch.device(cfg.device)

    # ── Load dataset ──────────────────────────────────────────────────────
    log.info(f"Loading dataset from {cfg.dataset_path}…")
    with open(cfg.dataset_path, "rb") as f:
        ds = pickle.load(f)

    X_seq = torch.nan_to_num(torch.from_numpy(ds["X_seq"]).float(), nan=0.0, posinf=0.0, neginf=0.0)
    X_tab = torch.nan_to_num(torch.from_numpy(ds["X_tab"]).float(), nan=0.0, posinf=0.0, neginf=0.0)
    y     = torch.nan_to_num(torch.from_numpy(ds["y"]).float(), nan=0.0, posinf=0.0, neginf=0.0)

    # Tabular normalization stats for inference
    tab_means = ds.get("tab_means")
    tab_stds  = ds.get("tab_stds")

    # Multi-horizon targets (backward-compatible: missing -> None)
    y_5d  = torch.nan_to_num(torch.from_numpy(ds["y_5d"]).float(), nan=0.0)  if "y_5d"  in ds else None
    y_20d = torch.nan_to_num(torch.from_numpy(ds["y_20d"]).float(), nan=0.0) if "y_20d" in ds else None
    mask_5d  = torch.nan_to_num(torch.from_numpy(ds["mask_5d"]).float(), nan=0.0)  if "mask_5d"  in ds else None
    mask_20d = torch.nan_to_num(torch.from_numpy(ds["mask_20d"]).float(), nan=0.0) if "mask_20d" in ds else None
    multi_horizon = y_5d is not None and y_20d is not None

    # Alpha targets (preferred) with guard: fall back when alpha is degenerate.
    uses_alpha_targets = False
    effective_extreme_threshold = 0.05
    if "y_alpha" in ds:
        y_alpha = np.asarray(ds["y_alpha"], dtype=np.float32)
        y_alpha_5d = np.asarray(
            ds.get("y_alpha_5d", ds.get("y_5d", np.zeros(len(y_alpha), dtype=np.float32))),
            dtype=np.float32,
        )
        y_alpha_20d = np.asarray(
            ds.get("y_alpha_20d", ds.get("y_20d", np.zeros(len(y_alpha), dtype=np.float32))),
            dtype=np.float32,
        )
        alpha_has_signal = (
            float(np.nanstd(y_alpha)) > 1e-8
            or float(np.nanstd(y_alpha_5d)) > 1e-8
            or float(np.nanstd(y_alpha_20d)) > 1e-8
        )
        if alpha_has_signal:
            y = torch.from_numpy(y_alpha).float()
            y_5d = torch.from_numpy(y_alpha_5d).float()
            y_20d = torch.from_numpy(y_alpha_20d).float()
            uses_alpha_targets = True
            effective_extreme_threshold = cfg.extreme_threshold
            log.info("Using ALPHA targets (vol-normalized, market-neutral)")
        else:
            log.warning("Alpha targets are near-constant/zero; falling back to RAW RETURN targets.")
            log.info("Using RAW RETURN targets")
    else:
        log.info("Using RAW RETURN targets (alpha targets not found)")

    cfg.extreme_threshold = effective_extreme_threshold
    if uses_alpha_targets:
        log.info(f"Effective extreme threshold: ±{cfg.extreme_threshold:.2f} sigma")
    else:
        log.info(f"Effective extreme threshold: ±{cfg.extreme_threshold:.2%} return")

    # Ticker IDs
    ticker_ids = torch.from_numpy(ds.get("ticker_ids", np.zeros(len(y), dtype=np.int64))).long()
    ticker_to_id = ds.get("ticker_to_id", {})
    n_tickers = max(len(ticker_to_id), 50)

    log.info(f"Dataset: {len(y):,} samples | X_seq={tuple(X_seq.shape)} | X_tab={tuple(X_tab.shape)}")
    if multi_horizon:
        log.info(f"Multi-horizon targets: 1d + 5d + 20d ✓")
    else:
        log.info(f"Single-horizon targets: 1d only (re-run collect_train.py for 5d/20d)")

    # Dataset composition
    has_news = ds.get("has_news", np.zeros(len(y), dtype=np.int32))
    n_with    = int((has_news == 1).sum())
    n_without = int((has_news == 0).sum())
    log.info(f"  With news: {n_with:,} ({n_with/len(y)*100:.0f}%) | Without: {n_without:,}")

    # Extreme move stats
    y_np      = y.numpy()
    n_extreme = int((np.abs(y_np) > cfg.extreme_threshold).sum())
    if uses_alpha_targets:
        log.info(f"  Extreme days (|target|>{cfg.extreme_threshold:.1f}σ): {n_extreme:,} ({n_extreme/len(y_np)*100:.1f}%)")
    else:
        log.info(f"  Extreme days (|target|>{cfg.extreme_threshold:.1%}): {n_extreme:,} ({n_extreme/len(y_np)*100:.1f}%)")

    # ── Model config from dataset ─────────────────────────────────────────
    model_cfg = ModelConfig(
        seq_len            = int(X_seq.shape[1]),
        n_price_features   = int(X_seq.shape[2]),
        n_tabular_features = int(X_tab.shape[1]),
        # Quantile heads — 5 outputs per sample
        n_quantiles        = len(cfg.quantiles),
        quantiles          = list(cfg.quantiles),
        n_tickers          = n_tickers,
        ticker_embed_dim   = 16,
    )

    # ── Resume or fresh start ─────────────────────────────────────────────
    if cfg.resume and cfg.checkpoint:
        log.info(f"Resuming from {cfg.checkpoint}")
        model, _ = load_checkpoint(cfg.checkpoint, device)
    else:
        model = FinvyModel(model_cfg).to(device)

    total_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    log.info(f"Model parameters: {total_params:,}")

    # ── Per-ticker walk-forward splits ───────────────────────────────────
    splits_list = per_ticker_walk_forward_splits(
        ticker_ids = ticker_ids,
        n_folds    = cfg.n_folds,
        val_ratio  = cfg.val_ratio,
        test_ratio = cfg.test_ratio,
    )
    log.info(f"Per-ticker walk-forward: {len(splits_list)} folds")
    for s in splits_list:
        log.info(
            f"  Fold {s['fold']}: train={len(s['train_idx']):,}  "
            f"val={len(s['val_idx']):,}  test={len(s['test_idx']):,}"
        )

    # ── Train across folds ────────────────────────────────────────────────
    Path(cfg.models_dir).mkdir(parents=True, exist_ok=True)
    all_fold_results = []

    for fold_splits in splits_list:
        fold_idx = fold_splits["fold"]
        log.info(f"\n{'='*60}\nFOLD {fold_idx}/{len(splits_list)}\n{'='*60}")

        fold_model = FinvyModel(model_cfg).to(device)

        fold_result = train_fold(
            model    = fold_model,
            X_seq    = X_seq,
            X_tab    = X_tab,
            y        = y,
            splits   = fold_splits,
            cfg      = cfg,
            device   = device,
            fold_idx = fold_idx,
            y_5d     = y_5d,
            y_20d    = y_20d,
            mask_5d  = mask_5d,
            mask_20d = mask_20d,
            ticker_ids = ticker_ids,
        )

        test_slice = fold_splits.get("test_idx", fold_splits.get("test"))
        test_metrics = evaluate_test(
            model       = fold_model,
            X_seq       = X_seq,
            X_tab       = X_tab,
            y           = y,
            test_slice  = test_slice,
            device      = device,
            cfg         = cfg,
            y_5d        = y_5d,
            y_20d       = y_20d,
            ticker_ids  = ticker_ids,
            extreme_threshold = cfg.extreme_threshold,
        )

        log.info(f"\nFold {fold_idx} TEST: {test_metrics}")
        fold_result["test_metrics"] = test_metrics
        all_fold_results.append(fold_result)

        ckpt_path = Path(cfg.models_dir) / f"fold_{fold_idx}.pt"
        save_checkpoint(fold_model, model_cfg, ckpt_path, {
            "fold":         fold_idx,
            "test_metrics": test_metrics,
        }, tab_means=tab_means, tab_stds=tab_stds)

    # ── Select best fold ──────────────────────────────────────────────────
    best_fold_idx = int(np.argmin([r["best_val_loss"] for r in all_fold_results]))
    log.info(f"\nBest fold: {best_fold_idx + 1}")
    best_ckpt_src = Path(cfg.models_dir) / f"fold_{best_fold_idx + 1}.pt"
    final_ckpt    = Path(cfg.models_dir) / "finvy_best.pt"
    import shutil
    shutil.copy(best_ckpt_src, final_ckpt)

    # ── Aggregate metrics ─────────────────────────────────────────────────
    test_metrics_all = [r["test_metrics"] for r in all_fold_results]
    numeric_keys = [k for k, v in test_metrics_all[0].items()
                    if isinstance(v, (int, float)) and v is not None]
    avg_metrics = {
        k: round(float(np.mean([m[k] for m in test_metrics_all if m.get(k) is not None])), 6)
        for k in numeric_keys
    }
    log.info(f"\n=== Cross-fold average TEST metrics ===")
    for k, v in avg_metrics.items():
        log.info(f"  {k:<30}: {v}")

    # ── Final retrain on all data ─────────────────────────────────────────
    log.info(f"\n{'='*60}\nFINAL RETRAIN on full training data…\n{'='*60}")

    final_model  = FinvyModel(model_cfg).to(device)

    # Build per-ticker final splits
    ticker_ids_np = ticker_ids.numpy()
    unique_tickers_final = np.unique(ticker_ids_np)
    final_train_idx, final_val_idx, final_test_idx = [], [], []
    for tid in unique_tickers_final:
        t_indices = np.where(ticker_ids_np == tid)[0]
        n = len(t_indices)
        if n < 32:
            continue
        test_start_t = int(n * (1 - cfg.test_ratio))
        val_start_t  = int(test_start_t * 0.85)
        final_train_idx.extend(t_indices[:val_start_t].tolist())
        final_val_idx.extend(t_indices[val_start_t:test_start_t].tolist())
        final_test_idx.extend(t_indices[test_start_t:].tolist())

    final_splits = {
        "train_idx": np.array(final_train_idx, dtype=np.int64),
        "val_idx":   np.array(final_val_idx,   dtype=np.int64),
        "test_idx":  np.array(final_test_idx,  dtype=np.int64),
        "fold":      0,
    }
    log.info(
        f"Final retrain: train={len(final_train_idx):,}  "
        f"val={len(final_val_idx):,}  test={len(final_test_idx):,}"
    )

    train_fold(
        model    = final_model,
        X_seq    = X_seq,
        X_tab    = X_tab,
        y        = y,
        splits   = final_splits,
        cfg      = cfg,
        device   = device,
        fold_idx = 0,
        y_5d     = y_5d,
        y_20d    = y_20d,
        mask_5d  = mask_5d,
        mask_20d = mask_20d,
        ticker_ids = ticker_ids,
    )

    final_test = evaluate_test(
        model       = final_model,
        X_seq       = X_seq,
        X_tab       = X_tab,
        y           = y,
        test_slice  = final_splits["test_idx"],
        device      = device,
        cfg         = cfg,
        y_5d        = y_5d,
        y_20d       = y_20d,
        ticker_ids  = ticker_ids,
        extreme_threshold = cfg.extreme_threshold,
    )
    log.info(f"Final model TEST: {final_test}")

    final_path = Path(cfg.models_dir) / "finvy_final.pt"
    save_checkpoint(final_model, model_cfg, final_path, {
        "fold":          "final",
        "test_metrics":  final_test,
        "cross_val_avg": avg_metrics,
        "universe":      ds.get("universe", []),
        "feature_meta":  ds.get("meta", {}),
        "quantiles":     list(cfg.quantiles),
        "ticker_to_id":  ticker_to_id,
        "uses_alpha":    uses_alpha_targets,
    }, tab_means=tab_means, tab_stds=tab_stds)
    log.info(f"Final model saved -> {final_path}")

    # ── RLHF fine-tuner init ──────────────────────────────────────────────
    log.info("\nInitialising RLHF fine-tuner…")
    rlhf = RLHFFineTuner(final_model, lr=1e-4)
    log.info("RLHF ready.")

    # ── Save training report ──────────────────────────────────────────────
    report = {
        "trained_at":    datetime.now().isoformat(),
        "dataset":       cfg.dataset_path,
        "n_samples":     int(len(y)),
        "n_with_news":   int(n_with),
        "n_without_news":int(n_without),
        "n_extreme_days":int(n_extreme),
        "multi_horizon_training": multi_horizon,
        "horizons_trained":       [1, 5, 20] if multi_horizon else [1],
        "model_config":  model_cfg.__dict__,
        "quantiles":     list(cfg.quantiles),
        "cross_val_avg": avg_metrics,
        "final_test":    final_test,
        "fold_results": [
            {"fold": i+1, "best_val_loss": r["best_val_loss"], "test": r["test_metrics"]}
            for i, r in enumerate(all_fold_results)
        ],
    }
    report_path = Path(cfg.models_dir) / "training_report.json"
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
    log.info(f"Training report -> {report_path}")
    log.info("\nTraining complete.")


if __name__ == "__main__":
    main()
