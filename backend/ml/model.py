"""
model.py  —  Finvy EOD Price Prediction Model  (Phase 2 + Phase 3 upgrades)
============================================================================
Phase 2 changes:
  2.3  QUANTILE REGRESSION HEADS
         → FusionHead now outputs [q10, q25, q50, q75, q90] per sample
         → monotonicity constraint ensures q10 < q25 < q50 < q75 < q90
         → gives full uncertainty range instead of dampened single number

Phase 3 changes:
  3.1  MULTI-HORIZON OUTPUT (horizons = [1, 5, 20] days)
         → one set of quantile heads per horizon
         → shared LSTM + Transformer backbone (efficient, no double training)
  3.2  INTERVENING ATTENTION for user news
         → user_sentiment token key vector is scaled up by user_weight
         → forces ALL tabular features to recontextualize around user news
         → guaranteed influence, not just learned attention
  3.3  ADDITIVE FUSION ADJUSTMENT (backup guarantee)
         → user_sentiment × user_weight × learnable scale_factor
         → added directly to median prediction as safety net
         → capped at 40% contribution of base prediction magnitude
  3.4  HORIZON-DECAY on intervention scale
         → user news influence decays exponentially with prediction horizon
         → short-term (1d): full weight | long-term (20d): ~14% weight
         → learnable decay rate (lambda) per horizon

Usage:
  from model import FinvyModel, ModelConfig
  cfg   = ModelConfig()
  model = FinvyModel(cfg)
"""

import math
import torch
import torch.nn as nn
import torch.nn.functional as F
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ModelConfig:
    # ── Input dimensions ──────────────────────────────────────────────────
    seq_len:             int   = 30
    n_price_features:    int   = 27
    n_tabular_features:  int   = 31

    # ── Ticker embeddings ─────────────────────────────────────────────────
    n_tickers:           int   = 50
    ticker_embed_dim:    int   = 16

    # ── LSTM branch ───────────────────────────────────────────────────────
    lstm_hidden:         int   = 128
    lstm_layers:         int   = 2
    lstm_dropout:        float = 0.3

    # ── Transformer branch ────────────────────────────────────────────────
    transformer_dim:     int   = 64
    transformer_heads:   int   = 4
    transformer_layers:  int   = 2
    transformer_ff_dim:  int   = 128
    transformer_dropout: float = 0.1

    # ── Fusion head ───────────────────────────────────────────────────────
    fusion_hidden:       int   = 64
    fusion_out:          int   = 32
    dropout:             float = 0.25

    # ── 2.3 Quantile regression ───────────────────────────────────────────
    n_quantiles:         int   = 5
    quantiles:           list  = field(default_factory=lambda: [0.10, 0.25, 0.50, 0.75, 0.90])

    # ── 3.1 Multi-horizon prediction ──────────────────────────────────────
    horizons:            list  = field(default_factory=lambda: [1, 5, 20])

    # ── 3.2 User news intervention ────────────────────────────────────────
    user_intervention_scale: float = 3.0   # key vector scale factor
    max_user_contribution:   float = 0.40  # cap: user news ≤ 40% of base pred

    # ── MC-dropout ────────────────────────────────────────────────────────
    mc_passes:           int   = 20


# ── Positional encoding ───────────────────────────────────────────────────────

class PositionalEncoding(nn.Module):
    def __init__(self, d_model: int, max_len: int = 512, dropout: float = 0.1):
        super().__init__()
        self.dropout = nn.Dropout(dropout)
        pe  = torch.zeros(max_len, d_model)
        pos = torch.arange(0, max_len).unsqueeze(1).float()
        div = torch.exp(
            torch.arange(0, d_model, 2).float() * (-math.log(10000.0) / d_model)
        )
        pe[:, 0::2] = torch.sin(pos * div)
        pe[:, 1::2] = torch.cos(pos * div)
        self.register_buffer("pe", pe.unsqueeze(0))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x + self.pe[:, :x.size(1)]
        return self.dropout(x)


# ── Branch 1: LSTM sequence encoder ──────────────────────────────────────────

class LSTMBranch(nn.Module):
    def __init__(self, cfg: ModelConfig):
        super().__init__()
        self.input_proj = nn.Linear(cfg.n_price_features, cfg.lstm_hidden)
        self.lstm = nn.LSTM(
            input_size    = cfg.lstm_hidden,
            hidden_size   = cfg.lstm_hidden,
            num_layers    = cfg.lstm_layers,
            batch_first   = True,
            dropout       = cfg.lstm_dropout if cfg.lstm_layers > 1 else 0.0,
            bidirectional = True,
        )
        bidir_dim = cfg.lstm_hidden * 2
        self.attn_proj  = nn.Linear(bidir_dim, bidir_dim)
        self.attn_query = nn.Parameter(torch.randn(bidir_dim))
        self.dropout  = nn.Dropout(cfg.lstm_dropout)
        self.out_proj = nn.Sequential(
            nn.Linear(cfg.lstm_hidden * 2, 128),
            nn.LayerNorm(128),
            nn.GELU(),
            nn.Dropout(cfg.lstm_dropout),
            nn.Linear(128, 64),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x   = self.input_proj(x)
        out, _ = self.lstm(x)                                     # (B, T, 2H)
        proj   = torch.tanh(self.attn_proj(out))                  # (B, T, 2H)
        scores = (proj * self.attn_query).sum(dim=-1)             # (B, T)
        attn   = torch.softmax(scores, dim=1).unsqueeze(-1)       # (B, T, 1)
        context = (out * attn).sum(dim=1)                         # (B, 2H)
        context = self.dropout(context)
        return self.out_proj(context)                             # (B, 64)


# ══════════════════════════════════════════════════════════════════════════════
# Branch 2: Transformer tabular encoder  (Phase 3.2 — Intervening Attention)
# ══════════════════════════════════════════════════════════════════════════════

class InterveningAttention(nn.Module):
    """
    Multi-head self-attention with optional key-vector intervention.

    When user news is provided, the user_sentiment token's KEY vector is
    scaled up by (1 + intervention_scale × user_weight). This forces all
    other tokens to attend more strongly to the user news token, causing
    them to recontextualize their representations around the user's input.

    Without intervention (user_weight=0): behaves as standard self-attention.
    With intervention (user_weight=1): guaranteed recontextualization.

    This is more powerful than just adding user_sentiment as another feature
    because it changes the RELATIONSHIPS between all features, not just adds
    one more data point.
    """

    def __init__(self, d_model: int, n_heads: int, dropout: float = 0.1,
                 intervention_scale: float = 3.0):
        super().__init__()
        self.d_model            = d_model
        self.n_heads            = n_heads
        self.head_dim           = d_model // n_heads
        self.intervention_scale = intervention_scale

        self.q_proj = nn.Linear(d_model, d_model)
        self.k_proj = nn.Linear(d_model, d_model)
        self.v_proj = nn.Linear(d_model, d_model)
        self.out    = nn.Linear(d_model, d_model)
        self.dropout= nn.Dropout(dropout)

    def forward(
        self,
        x:                  torch.Tensor,          # (B, seq, d)
        intervention_idx:   Optional[int] = None,  # token index of user news
        user_weight:        Optional[torch.Tensor] = None,  # (B,) or scalar
    ) -> torch.Tensor:
        B, S, D = x.shape
        H, Hd   = self.n_heads, self.head_dim

        Q = self.q_proj(x).view(B, S, H, Hd).transpose(1, 2)   # (B,H,S,Hd)
        K = self.k_proj(x).view(B, S, H, Hd).transpose(1, 2)
        V = self.v_proj(x).view(B, S, H, Hd).transpose(1, 2)

        # 3.2: Scale up the intervention token's key vector
        if intervention_idx is not None and user_weight is not None:
            # user_weight: scalar or (B,) → broadcast to (B, H, 1, Hd)
            if isinstance(user_weight, torch.Tensor):
                uw = user_weight.view(B, 1, 1, 1)
            else:
                uw = torch.tensor(user_weight, device=x.device).view(1, 1, 1, 1)

            scale = 1.0 + self.intervention_scale * uw
            # Clone before in-place op to avoid breaking autograd
            K = K.clone()
            K[:, :, intervention_idx: intervention_idx + 1, :] = (
                K[:, :, intervention_idx: intervention_idx + 1, :] * scale
            )

        scale_factor = math.sqrt(Hd)
        attn = torch.matmul(Q, K.transpose(-2, -1)) / scale_factor   # (B,H,S,S)
        attn = F.softmax(attn, dim=-1)
        attn = self.dropout(attn)

        out  = torch.matmul(attn, V)                                  # (B,H,S,Hd)
        out  = out.transpose(1, 2).contiguous().view(B, S, D)
        return self.out(out)


class TransformerEncoderLayerWithIntervention(nn.Module):
    """
    Standard Pre-LN TransformerEncoderLayer with InterveningAttention.
    Replaces nn.TransformerEncoderLayer for the tabular branch.
    """

    def __init__(self, d_model: int, n_heads: int, ff_dim: int,
                 dropout: float = 0.1, intervention_scale: float = 3.0):
        super().__init__()
        self.attn    = InterveningAttention(d_model, n_heads, dropout, intervention_scale)
        self.ff      = nn.Sequential(
            nn.Linear(d_model, ff_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(ff_dim, d_model),
            nn.Dropout(dropout),
        )
        self.norm1   = nn.LayerNorm(d_model)
        self.norm2   = nn.LayerNorm(d_model)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x, intervention_idx=None, user_weight=None):
        # Pre-LN (more stable)
        attn_out = self.attn(self.norm1(x), intervention_idx, user_weight)
        x = x + self.dropout(attn_out)
        x = x + self.ff(self.norm2(x))
        return x


class TransformerBranch(nn.Module):
    """
    Feature-tokenization Transformer with intervening attention for user news.

    Tabular features (sentiment, VIX, PE, macro, shock flags) are each
    treated as a separate token. User news is optionally injected as an
    additional token with boosted key vectors.

    CLS token aggregates the attended representations into a 64-dim vector.
    """

    def __init__(self, cfg: ModelConfig):
        super().__init__()
        d = cfg.transformer_dim

        self.feat_embed = nn.Linear(1, d)
        self.cls_token  = nn.Parameter(torch.randn(1, 1, d))

        # +1 for CLS, +1 for optional user news token
        self.pos_enc = PositionalEncoding(
            d, max_len=cfg.n_tabular_features + 2,
            dropout=cfg.transformer_dropout
        )

        self.layers = nn.ModuleList([
            TransformerEncoderLayerWithIntervention(
                d_model            = d,
                n_heads            = cfg.transformer_heads,
                ff_dim             = cfg.transformer_ff_dim,
                dropout            = cfg.transformer_dropout,
                intervention_scale = cfg.user_intervention_scale,
            )
            for _ in range(cfg.transformer_layers)
        ])

        self.out_proj = nn.Sequential(
            nn.Linear(d, 64),
            nn.LayerNorm(64),
            nn.GELU(),
        )

        # User news token — learnable embedding for the user's news input
        self.user_news_embed = nn.Linear(1, d)

    def forward(
        self,
        x:              torch.Tensor,            # (B, n_tabular_features)
        user_sentiment: Optional[torch.Tensor] = None,  # (B,) or None
        user_weight:    Optional[torch.Tensor] = None,  # (B,) or None
    ) -> torch.Tensor:
        B = x.size(0)

        # Embed each scalar feature as a token
        tokens = self.feat_embed(x.unsqueeze(-1))    # (B, n_feats, d)
        cls    = self.cls_token.expand(B, -1, -1)    # (B, 1, d)

        intervention_idx = None

        if user_sentiment is not None and user_weight is not None:
            # 3.2: Add user news as an additional token
            us = user_sentiment.unsqueeze(-1).unsqueeze(-1)      # (B, 1, 1)
            user_token = self.user_news_embed(us)                # (B, 1, d)

            # CLS is at index 0, tabular features at 1..n, user news at n+1
            tokens = torch.cat([cls, tokens, user_token], dim=1) # (B, n+2, d)
            intervention_idx = tokens.size(1) - 1                # last token

        else:
            tokens = torch.cat([cls, tokens], dim=1)             # (B, n+1, d)

        tokens = self.pos_enc(tokens)

        for layer in self.layers:
            tokens = layer(tokens, intervention_idx, user_weight)

        cls_out = tokens[:, 0]                                   # CLS → (B, d)
        return self.out_proj(cls_out)                            # (B, 64)


# ══════════════════════════════════════════════════════════════════════════════
# Fusion head  (Phase 2.3 + 3.1 + 3.3 + 3.4)
# ══════════════════════════════════════════════════════════════════════════════

class QuantileHead(nn.Module):
    """
    Predicts N quantiles from a feature vector.
    Applies monotonicity constraint: outputs are sorted so q10 < q25 < ... < q90.
    depth parameter controls network depth — longer horizons need more capacity.
    """

    def __init__(self, in_dim: int, fusion_out: int, n_quantiles: int, dropout: float,
                 depth: int = 1):
        super().__init__()
        layers = []
        current_dim = in_dim
        for _ in range(depth):
            layers.extend([
                nn.Linear(current_dim, fusion_out),
                nn.GELU(),
                nn.Dropout(dropout),
            ])
            current_dim = fusion_out
        layers.append(nn.Linear(current_dim, n_quantiles))
        self.net = nn.Sequential(*layers)

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        raw = self.net(z)                           # (B, Q) — not yet ordered
        # Monotonicity constraint: sort quantiles ascending
        sorted_q, _ = torch.sort(raw, dim=-1)
        return sorted_q                             # (B, Q)  q10 < q25 < ... < q90


class DirectionHead(nn.Module):
    """Binary classification head: P(up) for a single horizon."""

    def __init__(self, in_dim: int = 144, hidden: int = 64, dropout: float = 0.25):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, hidden),
            nn.LayerNorm(hidden),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden, 1),
            nn.Sigmoid(),
        )

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        return self.net(z)  # (B, 1), values in [0, 1]


class MultiHorizonFusionHead(nn.Module):
    """
    One QuantileHead per prediction horizon.
    All horizons share the same backbone features (efficient).

    Horizons: [1, 5, 20] → 3 × 5 = 15 output values per sample

    User news additive adjustment (Phase 3.3):
      - Applied to median (q50) of each horizon
      - Scaled by learnable scale_factor × e^(-lambda × horizon_days)
      - Capped at max_user_contribution × |base_median|

    This is the BACKUP guarantee on top of the intervening attention (3.2).
    Even if attention doesn't fully capture the user signal, the additive
    adjustment ensures some guaranteed influence.
    """

    def __init__(self, cfg: ModelConfig):
        super().__init__()
        self.horizons              = cfg.horizons       # e.g. [1, 5, 20]
        self.n_quantiles           = cfg.n_quantiles
        self.max_user_contribution = cfg.max_user_contribution
        q50_idx = len(cfg.quantiles) // 2
        self.q50_idx               = q50_idx

        # Shared feature reduction
        fusion_input_dim = 128 + cfg.ticker_embed_dim
        self.shared = nn.Sequential(
            nn.Linear(fusion_input_dim, cfg.fusion_hidden),
            nn.LayerNorm(cfg.fusion_hidden),
            nn.GELU(),
            nn.Dropout(cfg.dropout),
        )

        # Per-horizon feature adaptation layers
        # Longer horizons get their own learned feature transform so they
        # can diverge from the short-term representation
        self.horizon_adapters = nn.ModuleDict({
            str(h): nn.Sequential(
                nn.Linear(cfg.fusion_hidden, cfg.fusion_hidden),
                nn.LayerNorm(cfg.fusion_hidden),
                nn.GELU(),
                nn.Dropout(cfg.dropout),
            )
            for h in cfg.horizons
        })

        # Per-horizon quantile heads — longer horizons get deeper networks
        horizon_depths = {1: 1, 5: 2, 20: 3}
        self.heads = nn.ModuleDict({
            str(h): QuantileHead(
                in_dim    = cfg.fusion_hidden,
                fusion_out= cfg.fusion_out,
                n_quantiles=cfg.n_quantiles,
                dropout   = cfg.dropout,
                depth     = horizon_depths.get(h, 1),
            )
            for h in cfg.horizons
        })

        # 3.3 User news additive adjustment
        # learnable scale_factor: how much 1 unit of user sentiment moves prediction
        self.user_scale_factor = nn.Parameter(torch.ones(1) * 0.01)

        # 3.4 Learnable horizon-decay rates (one per horizon)
        # initialized to give ~37% weight at 20 days (lambda ≈ 0.05)
        self.horizon_decay_lambdas = nn.ParameterDict({
            str(h): nn.Parameter(torch.tensor(0.05))
            for h in cfg.horizons
        })

    def forward(
        self,
        z:              torch.Tensor,            # (B, 128+ticker_embed_dim) concat of LSTM+Transformer+Ticker
        user_sentiment: Optional[torch.Tensor] = None,  # (B,)
        user_weight:    Optional[torch.Tensor] = None,  # (B,)
    ) -> dict[str, torch.Tensor]:
        """
        Returns dict: {horizon_days: quantile_tensor (B, Q)}
        e.g. {"1": (B,5), "5": (B,5), "20": (B,5)}
        """
        shared_feat = self.shared(z)   # (B, fusion_hidden)
        outputs     = {}

        for h in self.horizons:
            h_str   = str(h)
            adapted = self.horizon_adapters[h_str](shared_feat)  # (B, fusion_hidden)
            q_preds = self.heads[h_str](adapted)       # (B, Q)

            # 3.3 + 3.4: user news additive adjustment with horizon decay
            if user_sentiment is not None and user_weight is not None:
                lam         = self.horizon_decay_lambdas[h_str]
                decay       = torch.exp(-lam.abs() * h)       # scalar, in (0,1)
                adjustment  = (
                    user_sentiment
                    * user_weight
                    * self.user_scale_factor
                    * decay
                )                                             # (B,)

                # Cap: adjustment ≤ max_user_contribution × |base_median|
                base_median = q_preds[:, self.q50_idx].detach().abs()
                cap         = self.max_user_contribution * base_median
                adjustment  = torch.clamp(adjustment, -cap, cap)

                # Apply to all quantiles (shift the distribution)
                q_preds = q_preds + adjustment.unsqueeze(1)

                # Re-apply monotonicity after shift (shift preserves order,
                # but clipping might not — re-sort to be safe)
                q_preds, _ = torch.sort(q_preds, dim=-1)

            outputs[h_str] = q_preds

        return outputs


# ── Full model ────────────────────────────────────────────────────────────────

class FinvyModel(nn.Module):
    """
    Unified multi-horizon quantile prediction model.

    Forward pass:
      x_seq       → LSTMBranch         → z_lstm (64-dim)
      x_tab       → TransformerBranch  → z_transformer (64-dim)
                    ↑ intervening attention if user_sentiment provided
      concat      → MultiHorizonFusionHead → {horizon: (B, Q)}
                    ↑ additive user adjustment with horizon decay

    At inference, use predict_price() for human-readable output.
    """

    def __init__(self, cfg: ModelConfig = None):
        super().__init__()
        self.cfg                = cfg or ModelConfig()
        self.lstm_branch        = LSTMBranch(self.cfg)
        self.transformer_branch = TransformerBranch(self.cfg)
        self.ticker_embed       = nn.Embedding(self.cfg.n_tickers, self.cfg.ticker_embed_dim)
        self.fusion             = MultiHorizonFusionHead(self.cfg)
        fusion_input_dim = 128 + self.cfg.ticker_embed_dim  # 144
        self.direction_heads = nn.ModuleDict({
            str(h): DirectionHead(in_dim=fusion_input_dim, hidden=64, dropout=self.cfg.dropout)
            for h in self.cfg.horizons
        })
        self._init_weights()

    def _init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Linear):
                nn.init.xavier_uniform_(m.weight)
                if m.bias is not None:
                    nn.init.zeros_(m.bias)

    def forward(
        self,
        x_seq:          torch.Tensor,
        x_tab:          torch.Tensor,
        user_sentiment: Optional[torch.Tensor] = None,
        user_weight:    Optional[torch.Tensor] = None,
        ticker_id:      Optional[torch.Tensor] = None,
    ) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
        """
        Returns (horizon-1 quantiles (B, Q), direction_probs {h_str: (B,1)}).
        """
        z_lstm  = self.lstm_branch(x_seq)
        z_trans = self.transformer_branch(x_tab, user_sentiment, user_weight)

        if ticker_id is not None:
            z_tick = self.ticker_embed(ticker_id)
            z = torch.cat([z_lstm, z_trans, z_tick], dim=-1)
        else:
            B = z_lstm.size(0)
            z_tick = torch.zeros(B, self.cfg.ticker_embed_dim, device=z_lstm.device)
            z = torch.cat([z_lstm, z_trans, z_tick], dim=-1)

        all_outputs = self.fusion(z, user_sentiment, user_weight)
        dir_outputs = {h_str: self.direction_heads[h_str](z) for h_str in self.direction_heads}

        return all_outputs[str(self.cfg.horizons[0])], dir_outputs

    def forward_all_horizons(
        self,
        x_seq:          torch.Tensor,
        x_tab:          torch.Tensor,
        user_sentiment: Optional[torch.Tensor] = None,
        user_weight:    Optional[torch.Tensor] = None,
        ticker_id:      Optional[torch.Tensor] = None,
    ) -> tuple[dict[str, torch.Tensor], dict[str, torch.Tensor]]:
        """Returns (quantile_dict, direction_dict) for ALL horizons."""
        z_lstm  = self.lstm_branch(x_seq)
        z_trans = self.transformer_branch(x_tab, user_sentiment, user_weight)

        if ticker_id is not None:
            z_tick = self.ticker_embed(ticker_id)
            z = torch.cat([z_lstm, z_trans, z_tick], dim=-1)
        else:
            B = z_lstm.size(0)
            z_tick = torch.zeros(B, self.cfg.ticker_embed_dim, device=z_lstm.device)
            z = torch.cat([z_lstm, z_trans, z_tick], dim=-1)

        q_outputs = self.fusion(z, user_sentiment, user_weight)
        dir_outputs = {h_str: self.direction_heads[h_str](z) for h_str in self.direction_heads}

        return q_outputs, dir_outputs

    @torch.no_grad()
    def predict_price(
        self,
        x_seq:              torch.Tensor,
        x_tab:              torch.Tensor,
        current_price:      float,
        user_sentiment:     Optional[float] = None,
        user_weight:        float = 0.0,
        n_passes:           int   = None,
        ticker_id:          Optional[int] = None,
        rolling_alpha_vol:  float = 0.01,
        nifty_expected_return: float = 0.0,
        interval_offsets:   Optional[dict] = None,
    ) -> dict:
        """
        Human-readable inference output.

        Returns per-horizon predictions with quantile ranges:
          {
            "1d": {
              "base_case":    {"return_pct": ..., "price": ...},
              "worst_case":   {"return_pct": ..., "price": ...},   # q10
              "best_case":    {"return_pct": ..., "price": ...},   # q90
              "signal":       "bullish" | "bearish" | "neutral",
              "user_news_moved_by_pct": ...,  # how much user news shifted prediction
            },
            "5d":  {...},
            "20d": {...},
          }
        """
        n_passes = n_passes or self.cfg.mc_passes

        us_tensor = None
        uw_tensor = None
        if user_sentiment is not None and user_weight > 0:
            us_tensor = torch.tensor([user_sentiment], dtype=torch.float32, device=x_seq.device)
            uw_tensor = torch.tensor([user_weight],    dtype=torch.float32, device=x_seq.device)

        tick_tensor = None
        if ticker_id is not None:
            tick_tensor = torch.tensor([ticker_id], dtype=torch.long, device=x_seq.device)

        # MC-dropout: run n_passes forward passes for uncertainty
        self.train()
        all_pass_outputs = []
        all_dir_outputs = []
        try:
            for _ in range(n_passes):
                out, dir_out = self.forward_all_horizons(x_seq, x_tab, us_tensor, uw_tensor, tick_tensor)
                all_pass_outputs.append(out)
                all_dir_outputs.append(dir_out)
        finally:
            self.eval()

        # Also run without user news to compute how much user news moved prediction
        no_user_out, _ = self.forward_all_horizons(x_seq, x_tab, None, None, tick_tensor)

        # Denormalization: model outputs vol-normalized alpha
        # alpha_norm * rolling_alpha_vol + nifty_expected_return = predicted_return
        def _denorm(q_val):
            return q_val * rolling_alpha_vol + nifty_expected_return

        result = {}
        horizon_labels = {1: "1d", 5: "5d", 20: "20d"}

        for h in self.cfg.horizons:
            h_str = str(h)
            label = horizon_labels.get(h, f"{h}d")

            # Average quantile predictions across MC passes
            avg_q = torch.stack(
                [p[h_str] for p in all_pass_outputs], dim=0
            ).mean(dim=0)[0]   # (Q,) for batch=1

            q10, q25, q50, q75, q90 = [float(avg_q[i]) for i in range(5)]

            # Split-conformal correction from calibrate.py (model units):
            # shift the outer band, never past the inner quartiles.
            if interval_offsets and h_str in interval_offsets:
                off = float(interval_offsets[h_str])
                q10, q90 = min(q10 - off, q25), max(q90 + off, q75)

            # Direction head probability (average across MC passes)
            avg_dir = torch.stack(
                [d[h_str] for d in all_dir_outputs], dim=0
            ).mean(dim=0)[0, 0]
            p_up = float(avg_dir)

            # Denormalize quantile values to actual returns
            q10_r, q25_r, q50_r, q75_r, q90_r = (
                _denorm(q10), _denorm(q25), _denorm(q50),
                _denorm(q75), _denorm(q90),
            )

            # User news contribution (median shift vs no-user baseline)
            base_q50_r  = _denorm(float(no_user_out[h_str][0, 2]))
            user_moved  = round((q50_r - base_q50_r) * 100, 3)

            # Horizon-decay info
            lam   = float(self.fusion.horizon_decay_lambdas[h_str].abs())
            decay = float(math.exp(-lam * h))

            result[label] = {
                "base_case":  {
                    "return_pct": round(q50_r * 100, 3),
                    "price":      round(current_price * (1 + q50_r), 2),
                },
                "worst_case": {
                    "return_pct": round(q10_r * 100, 3),
                    "price":      round(current_price * (1 + q10_r), 2),
                },
                "best_case":  {
                    "return_pct": round(q90_r * 100, 3),
                    "price":      round(current_price * (1 + q90_r), 2),
                },
                "quartiles": {
                    "q25_price": round(current_price * (1 + q25_r), 2),
                    "q75_price": round(current_price * (1 + q75_r), 2),
                },
                "signal": (
                    "bullish" if q50_r > 0.002
                    else "bearish" if q50_r < -0.002
                    else "neutral"
                ),
                "interval_width_pct":    round((q90_r - q10_r) * 100, 3),
                "user_news_moved_by_pct":user_moved if us_tensor is not None else 0.0,
                "user_weight_applied":   round(user_weight * decay * 100, 1),
                "horizon_decay_factor":  round(decay, 3),
                "direction_probability": round(p_up, 3),
                "direction_confidence": "high" if abs(p_up - 0.5) > 0.1 else "low",
            }

        return result


# ── RLHF reward-weighted fine-tune head ──────────────────────────────────────

class RLHFFineTuner:
    """
    Fine-tunes only the fusion head based on trader feedback.
    LSTM and Transformer branches stay frozen.

    Phase 4 upgrade: buffer is saved to disk so it persists across restarts.
    """

    BUFFER_PATH = "data/rlhf_buffer.jsonl"

    def __init__(self, model: FinvyModel, lr: float = 1e-4):
        self.model = model

        # Freeze everything except the fusion head
        for module in (model.lstm_branch, model.transformer_branch,
                       model.ticker_embed, model.direction_heads):
            for p in module.parameters():
                p.requires_grad = False

        self.optimizer = torch.optim.AdamW(
            model.fusion.parameters(), lr=lr, weight_decay=1e-4
        )
        self.buffer: list[dict] = []

        # Load existing buffer from disk if available
        self._load_buffer()

    def _load_buffer(self):
        # Tensors are saved as a .pt file alongside the .jsonl metadata
        pt_path   = Path(self.BUFFER_PATH).with_suffix(".pt")
        json_path = Path(self.BUFFER_PATH)
        if not json_path.exists() or not pt_path.exists():
            return
        import json
        try:
            meta_lines = [json.loads(l) for l in json_path.read_text().splitlines() if l.strip()]
            tensors    = torch.load(pt_path, map_location="cpu")
            for i, meta in enumerate(meta_lines):
                self.buffer.append({
                    "x_seq":     tensors["x_seq"][i],
                    "x_tab":     tensors["x_tab"][i],
                    "pred":      meta["predicted_return"],
                    "reward":    meta["reward"],
                    "direction": meta.get("direction"),
                    "ticker_id": meta.get("ticker_id", 0),
                    "saved_at":  meta.get("saved_at", ""),
                })
            import logging
            logging.getLogger("rlhf").info(
                f"[RLHF] Loaded {len(self.buffer)} feedback items from {json_path}"
            )
        except Exception as e:
            import logging
            logging.getLogger("rlhf").warning(f"[RLHF] Could not load buffer: {e}")

    def _save_buffer(self):
        import json
        json_path = Path(self.BUFFER_PATH)
        pt_path   = json_path.with_suffix(".pt")
        json_path.parent.mkdir(parents=True, exist_ok=True)
        # Overwrite both files atomically to avoid duplicates across sessions
        with open(json_path, "w") as f:
            for item in self.buffer:
                f.write(json.dumps({
                    "predicted_return": item["pred"],
                    "reward":           item["reward"],
                    "direction":        item.get("direction"),
                    "ticker_id":        item.get("ticker_id", 0),
                    "saved_at":         item.get("saved_at", ""),
                }) + "\n")
        torch.save({
            "x_seq": torch.stack([item["x_seq"] for item in self.buffer]),
            "x_tab": torch.stack([item["x_tab"] for item in self.buffer]),
        }, pt_path)

    def collect_feedback(
        self,
        x_seq:            torch.Tensor,
        x_tab:            torch.Tensor,
        predicted_return: float,
        reward:           float,
        direction:        Optional[float] = None,
        ticker_id:        int = 0,
    ):
        """
        direction: -1 = prediction was too high, +1 = too low, 0 = fair.
        reward:    feedback weight; only its magnitude is used for training.
        """
        from datetime import datetime
        item = {
            "x_seq":     x_seq.detach().cpu(),
            "x_tab":     x_tab.detach().cpu(),
            "pred":      predicted_return,
            "reward":    reward,
            "direction": direction,
            "ticker_id": int(ticker_id),
            "saved_at":  datetime.now().isoformat(),
        }
        self.buffer.append(item)
        self._save_buffer()

    def finetune(self, min_samples: int = 16, steps: int = 5,
                 nudge_iqr: float = 0.25) -> float | None:
        """
        Nudges the 1-day median toward what traders said:
          too high -> target = q50 - nudge_iqr * IQR
          too low  -> target = q50 + nudge_iqr * IQR
          fair     -> target = q50 (anchors the prediction in place)
        Targets are fixed from the model's own output before the update, so
        everything stays in model units (alpha-normalised or raw returns).
        """
        items = [it for it in self.buffer if it.get("direction") is not None]
        if len(self.buffer) < min_samples or not items:
            return None

        # Buffered tensors are kept on CPU; the model may live on CUDA.
        dev   = next(self.model.parameters()).device
        x_seq = torch.cat([it["x_seq"] for it in items], dim=0).to(dev)
        x_tab = torch.cat([it["x_tab"] for it in items], dim=0).to(dev)
        tid   = torch.tensor([int(it.get("ticker_id", 0)) for it in items], dtype=torch.long, device=dev)
        dirs  = torch.tensor([float(it["direction"]) for it in items], dtype=torch.float32, device=dev)
        wts   = torch.tensor([max(0.05, abs(float(it["reward"]))) for it in items],
                             dtype=torch.float32, device=dev)

        q50 = self.model.fusion.q50_idx
        self.model.eval()
        with torch.no_grad():
            q_before, _ = self.model(x_seq, x_tab, ticker_id=tid)
            iqr    = (q_before[:, q50 + 1] - q_before[:, q50 - 1]).abs().clamp(min=1e-3)
            target = q_before[:, q50] + dirs * nudge_iqr * iqr

        # Frozen branches stay in eval mode (no dropout noise); only fusion trains.
        self.model.fusion.train()
        avg_loss = 0.0
        for _ in range(steps):
            q_now, _ = self.model(x_seq, x_tab, ticker_id=tid)
            loss = (wts * (q_now[:, q50] - target) ** 2).mean()
            self.optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(self.model.fusion.parameters(), 1.0)
            self.optimizer.step()
            avg_loss += loss.item() / steps
        self.model.eval()

        self.buffer.clear()
        for p in (Path(self.BUFFER_PATH), Path(self.BUFFER_PATH).with_suffix(".pt")):
            if p.exists():
                p.unlink()
        return avg_loss


# ── Quick sanity check ────────────────────────────────────────────────────────

if __name__ == "__main__":
    cfg   = ModelConfig(n_tabular_features=31, n_tickers=50, ticker_embed_dim=16)
    model = FinvyModel(cfg)
    model.eval()

    B = 4
    x_seq = torch.randn(B, cfg.seq_len, cfg.n_price_features)
    x_tab = torch.randn(B, cfg.n_tabular_features)
    ticker_id = torch.tensor([0, 1, 2, 3], dtype=torch.long)

    out, dir_out = model(x_seq, x_tab, ticker_id=ticker_id)
    print(f"Forward pass (h=1):     {out.shape}")
    for h_str, d in dir_out.items():
        print(f"  Direction {h_str}d:          P(up)={d[:, 0].tolist()}")

    all_out, all_dir = model.forward_all_horizons(x_seq, x_tab, ticker_id=ticker_id)
    for h_str, q in all_out.items():
        print(f"  Horizon {h_str:>2}d:            shape={tuple(q.shape)}")

    # Without ticker (backward compat)
    out_no_ticker, _ = model(x_seq, x_tab)
    print(f"Without ticker:         {out_no_ticker.shape}")

    # predict_price() with alpha denormalization
    result = model.predict_price(
        x_seq[:1], x_tab[:1],
        current_price     = 3456.75,
        user_sentiment    = -0.72,
        user_weight       = 0.85,
        ticker_id         = 0,
        rolling_alpha_vol = 0.015,
    )
    print("\npredict_price() output:")
    for horizon, data in result.items():
        print(f"\n  {horizon}:")
        print(f"    Base:   {data['base_case']}")
        print(f"    Worst:  {data['worst_case']}")
        print(f"    Best:   {data['best_case']}")
        print(f"    Signal: {data['signal']}")

    total_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"\nTrainable params: {total_params:,}")
    print("Model OK.")
    print("Model OK.")
