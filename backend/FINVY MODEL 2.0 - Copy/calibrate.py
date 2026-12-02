"""
Split-conformal calibration of the q10..q90 bands (CQR, Romano et al. 2019).

The trained bands over-cover (about 85% to 89% of outcomes fall inside a
nominal 80% band). This finds one additive offset per horizon, in the
model's own vol-normalised units, so the band hits the target coverage on a
calibration set, then reports coverage on the untouched test split.

    python calibrate.py --csv data/processed/nifty50_master_dataset.csv

Writes models/conformal.json, which Inference.py applies at prediction time.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from collect_train import build_sequences, normalise_sequences
from model import FinvyModel, ModelConfig

HORIZONS = ("1", "5", "20")


def load_samples(csv_path: str, ticker_to_id: dict) -> dict:
    """Rebuild the training samples exactly as collect_train.main() does."""
    df = pd.read_csv(csv_path)
    df["ticker_id"] = df["ticker"].map(ticker_to_id).fillna(0).astype(int)
    parts = {k: [] for k in ("X_seq", "X_tab", "y", "y5", "y20", "m5", "m20", "tid", "date")}
    for _, d in df.groupby("ticker", sort=False):
        d = d.sort_values("Date").reset_index(drop=True)
        X_seq, X_tab, y, audit = build_sequences(d)
        if len(y) == 0:
            continue
        X_seq = normalise_sequences(X_seq)
        keep = np.abs(y) < 0.35
        parts["X_seq"].append(X_seq[keep])
        parts["X_tab"].append(X_tab[keep])
        parts["y"].append(audit["y_alpha"][keep])
        parts["y5"].append(audit["y_alpha_5d"][keep])
        parts["y20"].append(audit["y_alpha_20d"][keep])
        parts["m5"].append(audit["mask_5d"][keep])
        parts["m20"].append(audit["mask_20d"][keep])
        parts["tid"].append(audit["ticker_ids"][keep])
        parts["date"].append(audit["dates"][keep])
    out = {k: np.concatenate(v) for k, v in parts.items()}
    order = np.argsort(out["date"].astype(str), kind="stable")
    out = {k: v[order] for k, v in out.items()}
    for k in ("X_seq", "X_tab"):
        out[k] = np.nan_to_num(out[k], nan=0.0, posinf=0.0, neginf=0.0)
    return out


def final_split(tids: np.ndarray, test_ratio: float = 0.10, embargo: int = 20):
    """Same per-ticker split as train.py's final retrain. The last `embargo`
    rows of each ticker's validation block are dropped so 5d/20d targets in
    the calibration set don't overlap the test period."""
    cal, test = [], []
    for t in np.unique(tids):
        idx = np.where(tids == t)[0]
        n = len(idx)
        if n < 32:
            continue
        test_start = int(n * (1 - test_ratio))
        val_start = int(test_start * 0.85)
        cal.extend(idx[val_start:max(val_start, test_start - embargo)].tolist())
        test.extend(idx[test_start:].tolist())
    return np.array(cal), np.array(test)


@torch.no_grad()
def mc_quantiles(model: FinvyModel, X_seq, X_tab, tids, passes: int, batch: int = 512) -> dict:
    """Average quantiles over MC-dropout passes, as predict_price() does."""
    out = {h: [] for h in HORIZONS}
    model.train()
    try:
        for s in range(0, len(X_seq), batch):
            xs = torch.from_numpy(X_seq[s:s + batch]).float()
            xt = torch.from_numpy(X_tab[s:s + batch]).float()
            ti = torch.from_numpy(tids[s:s + batch]).long()
            acc = None
            for _ in range(passes):
                q, _ = model.forward_all_horizons(xs, xt, ticker_id=ti)
                acc = q if acc is None else {h: acc[h] + q[h] for h in acc}
            for h in HORIZONS:
                out[h].append((acc[h] / passes).numpy())
    finally:
        model.eval()
    return {h: np.concatenate(v) for h, v in out.items()}


def cqr_offset(q_lo, q_hi, y, coverage: float) -> float:
    """Conformal offset Q: the band [q_lo - Q, q_hi + Q] covers `coverage`
    of calibration points (finite-sample corrected). Negative Q shrinks."""
    scores = np.maximum(q_lo - y, y - q_hi)
    n = len(scores)
    level = min(1.0, np.ceil((n + 1) * coverage) / n)
    return float(np.quantile(scores, level, method="higher"))


def apply_offset(q: np.ndarray, offset: float) -> tuple[np.ndarray, np.ndarray]:
    """Widen/shrink the outer band, never past the inner quartiles."""
    lo = np.minimum(q[:, 0] - offset, q[:, 1])
    hi = np.maximum(q[:, 4] + offset, q[:, 3])
    return lo, hi


def band_stats(lo, hi, y) -> dict:
    return {"coverage": round(float(np.mean((y >= lo) & (y <= hi))), 4),
            "avg_width": round(float(np.mean(hi - lo)), 4)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="data/processed/nifty50_master_dataset.csv")
    ap.add_argument("--checkpoint", default="models/finvy_final.pt")
    ap.add_argument("--out", default="models/conformal.json")
    ap.add_argument("--coverage", type=float, default=0.80)
    ap.add_argument("--passes", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    ckpt = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
    cfg = ModelConfig(**ckpt["model_config"])
    model = FinvyModel(cfg)
    model.load_state_dict(ckpt["model_state"])
    model.eval()

    data = load_samples(args.csv, ckpt["meta"]["ticker_to_id"])
    data["X_tab"] = (data["X_tab"] - ckpt["tab_means"]) / (ckpt["tab_stds"] + 1e-8)
    cal, test = final_split(data["tid"])
    print(f"samples={len(data['y']):,}  calibration={len(cal):,}  test={len(test):,}")

    q_cal = mc_quantiles(model, data["X_seq"][cal], data["X_tab"][cal], data["tid"][cal], args.passes)
    q_test = mc_quantiles(model, data["X_seq"][test], data["X_tab"][test], data["tid"][test], args.passes)

    targets = {"1": ("y", None), "5": ("y5", "m5"), "20": ("y20", "m20")}
    result = {"coverage_target": args.coverage, "units": "alpha_norm",
              "checkpoint": Path(args.checkpoint).name, "saved_at": datetime.now().isoformat(),
              "mc_passes": args.passes, "offsets": {}, "report": {}}
    for h, (ykey, mkey) in targets.items():
        cm = np.ones(len(cal), bool) if mkey is None else data[mkey][cal] > 0
        tm = np.ones(len(test), bool) if mkey is None else data[mkey][test] > 0
        y_cal, y_test = data[ykey][cal][cm], data[ykey][test][tm]
        qc, qt = q_cal[h][cm], q_test[h][tm]

        offset = cqr_offset(qc[:, 0], qc[:, 4], y_cal, args.coverage)
        lo, hi = apply_offset(qt, offset)
        result["offsets"][h] = round(offset, 6)
        result["report"][h] = {
            "n_cal": int(cm.sum()), "n_test": int(tm.sum()),
            "test_before": band_stats(qt[:, 0], qt[:, 4], y_test),
            "test_after": band_stats(lo, hi, y_test),
            "test_dir_accuracy": round(float(np.mean(np.sign(qt[:, 2]) == np.sign(y_test))), 4),
        }
        r = result["report"][h]
        print(f"{h:>2}d  offset={offset:+.4f}  coverage {r['test_before']['coverage']:.3f} -> "
              f"{r['test_after']['coverage']:.3f}  width {r['test_before']['avg_width']:.3f} -> "
              f"{r['test_after']['avg_width']:.3f}  dir_acc={r['test_dir_accuracy']:.3f}")

    Path(args.out).write_text(json.dumps(result, indent=2))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
