"""
run_pipeline.py
===============
End-to-end pipeline (updated for Phase 1 + 2 + 3 fixes):
1) Scrape and score news        (scrape_news.py)
2) Collect training dataset     (collect_train.py)
3) Train model                  (train.py)
4) Save final checkpoint        (models/finvy_final.pt)

New flags added:
  --require_news      : only use news-backed days (old behaviour, not recommended)
  --no_oversample     : disable extreme-move oversampling (ablation)
  --source            : news sources e.g. google,moneycontrol,bse

Usage examples:
  python run_pipeline.py
  python run_pipeline.py --years 3 --tickers TCS.NS INFY.NS RELIANCE.NS
  python run_pipeline.py --source google,moneycontrol,bse --epochs 80
  python run_pipeline.py --skip_collect --dataset data/dataset.pkl
  python run_pipeline.py --no_oversample    # ablation: no oversampling
"""

import argparse
import subprocess
import sys
from pathlib import Path


def _run(cmd: list[str]):
    print("\n> " + " ".join(cmd))
    completed = subprocess.run(cmd)
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tickers",       nargs="+",  default=None)
    parser.add_argument("--years",         type=int,   default=3)
    parser.add_argument("--delay",         type=float, default=2.0)
    parser.add_argument("--news_delay",    type=float, default=3.0)
    parser.add_argument("--news_source",   default="all",
                        help="News sources: all | google,moneycontrol,bse,nse,et,yahoo")
    parser.add_argument("--dataset",       default="data/dataset.pkl")
    parser.add_argument("--models_dir",    default="models")
    parser.add_argument("--epochs",        type=int,   default=80)
    parser.add_argument("--folds",         type=int,   default=5)
    parser.add_argument("--batch_size",    type=int,   default=64)
    parser.add_argument("--lr",            type=float, default=3e-4)
    parser.add_argument("--patience",      type=int,   default=12)
    parser.add_argument("--device",        default="auto", choices=["auto","cuda","cpu"])
    parser.add_argument("--require_cuda",  action="store_true")
    parser.add_argument("--skip_news",     action="store_true")
    parser.add_argument("--skip_collect",  action="store_true")
    parser.add_argument("--no_finbert",    action="store_true")
    # Phase 1 new flags
    parser.add_argument("--require_news",  action="store_true",
                        help="Only emit news-backed training samples (not recommended — reduces data 75%%)")
    # Phase 2 new flags
    parser.add_argument("--no_oversample", action="store_true",
                        help="Disable extreme-move oversampling (ablation study only)")
    args = parser.parse_args()

    Path("data").mkdir(parents=True, exist_ok=True)
    Path(args.models_dir).mkdir(parents=True, exist_ok=True)

    # ── Step 1: Scrape news ───────────────────────────────────────────────
    if not args.skip_news and not args.skip_collect:
        news_cmd = [
            sys.executable, "scrape_news.py",
            "--years",  str(args.years),
            "--source", args.news_source,
            "--delay",  str(args.news_delay),
        ]
        if args.no_finbert:
            news_cmd.append("--no_finbert")
        if args.tickers:
            news_cmd.extend(["--tickers", *args.tickers])
        _run(news_cmd)

    # ── Step 2: Collect training data ─────────────────────────────────────
    if not args.skip_collect:
        collect_cmd = [
            sys.executable, "collect_train.py",
            "--years", str(args.years),
            "--delay", str(args.delay),
        ]
        if args.no_finbert:
            collect_cmd.append("--no_finbert")
        if args.require_news:
            collect_cmd.append("--require_news")
        if args.tickers:
            collect_cmd.extend(["--tickers", *args.tickers])
        _run(collect_cmd)

    # ── Step 3: Train ─────────────────────────────────────────────────────
    train_cmd = [
        sys.executable, "train.py",
        "--dataset",    args.dataset,
        "--models_dir", args.models_dir,
        "--epochs",     str(args.epochs),
        "--folds",      str(args.folds),
        "--batch_size", str(args.batch_size),
        "--lr",         str(args.lr),
        "--patience",   str(args.patience),
        "--device",     args.device,
    ]
    if args.require_cuda:
        train_cmd.append("--require_cuda")
    if args.no_oversample:
        train_cmd.append("--no_oversample")
    _run(train_cmd)

    # ── Done ──────────────────────────────────────────────────────────────
    final_model = Path(args.models_dir) / "finvy_final.pt"
    if final_model.exists():
        print(f"\n{'='*55}")
        print(f"Pipeline complete. Model saved at: {final_model}")
        print("\nImport in Python:")
        print("  from model import FinvyModel, ModelConfig")
        print("  import torch")
        print("  ckpt  = torch.load('models/finvy_final.pt', map_location='cpu')")
        print("  cfg   = ModelConfig(**ckpt['model_config'])")
        print("  model = FinvyModel(cfg)")
        print("  model.load_state_dict(ckpt['model_state'])")
        print("\nPredict with user news:")
        print("  result = model.predict_price(")
        print("      x_seq, x_tab,")
        print("      current_price  = 3456.75,")
        print("      user_sentiment = -0.72,   # FinBERT score of your news")
        print("      user_weight    = 0.85,    # how much to trust it (0-1)")
        print("  )")
        print(f"{'='*55}")
    else:
        print("\nTraining finished but finvy_final.pt was not found. Check training logs.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()