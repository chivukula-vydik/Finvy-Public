# ML pipeline

Finvy uses three kinds of models:

1. **FinvyModel**, a PyTorch network that predicts return *ranges* for 1, 5 and 20 trading days.
2. **FinBERT** (`ProsusAI/finbert`), which scores news headlines.
3. **Gemini**, which scores user-supplied "insider" news, with a keyword fallback (see [Insider-news predictions](#insider-news-predictions)).

All ML code lives in `backend/FINVY MODEL 2.0 - Copy/` (the folder name is kept because both services add it to `sys.path` by that name), plus `backend/ai_engine.py` and parts of `backend/main.py`.

- [Pipeline overview](#pipeline-overview)
- [Data collection](#data-collection)
- [Features](#features)
- [Targets](#targets)
- [Model architecture](#model-architecture)
- [Training](#training)
- [training_report.json](#training_reportjson)
- [Inference and MC-dropout uncertainty](#inference-and-mc-dropout-uncertainty)
- [FinBERT sentiment](#finbert-sentiment)
- [Risk metrics](#risk-metrics)
- [Insider-news predictions](#insider-news-predictions)
- [Calibrated bands](#calibrated-bands)
- [Online RLHF loop](#online-rlhf-loop)
- [Reproducing training](#reproducing-training)
- [Known issues](#known-issues)

## Pipeline overview

[![Ml pipeline diagram](images/architecture/07-ml-pipeline.png)](images/architecture/07-ml-pipeline.svg)

## Data collection

`collect_train.py` builds the training set for the Nifty 50 (50 tickers, `--years 3` by default in `run_pipeline.py`).

| Source | Used for | Notes |
|---|---|---|
| Stooq CSV API | Daily OHLCV (primary) | Needs `STOOQ_APIKEY`. Skipped silently without it |
| NSE historical API | Daily OHLCV (secondary) | Browser-like session with retries |
| yfinance | Daily OHLCV (fallback), macro series | `^NSEI`, `DX-Y.NYB`, `GC=F`, `^INDIAVIX`, `^TNX` |
| `scrape_news.py` output | Daily sentiment per ticker | `data/news/sentiment_daily.csv` |

Data-quality steps in the collector include: no hard news gate (days without news get `has_news = 0`), an extreme-return filter at ±35% so genuine shock days survive, holiday-aware target alignment (the target of the day before a market holiday is the next *trading* day), and a warning when sentiment scores are stale compared with prices.

The raw and processed data (`data/`, about 130 MB including `dataset.pkl` at 82 MB) is **not committed**. Regenerate it with the pipeline or download it from a GitHub Release if one is published.

## Features

**Sequence features**: a 30-day window × 27 features per day (`PRICE_FEATURES`):

| Group | Features |
|---|---|
| Price and volume | `Open`, `High`, `Low`, `Close`, `Volume` |
| Momentum and oscillators | `rsi`, `macd`, `macd_signal`, `macd_hist`, `rsi_weekly`, `momentum_5_20`, `momentum_20_50` |
| Volatility and bands | `bb_pct`, `atr`, `range_atr`, `rvol_5d`, `rvol_20d`, `rvol_60d` |
| Trend and flow | `vwap`, `vol_ratio`, `sma5_slope`, `open_gap`, `pct_up_days_20` |
| Returns | `ret_1d`, `ret_5d`, `ret_20d`, `ret_60d` |

**Tabular features**: 31 features describing the prediction day (`TABULAR_FEATURES` in `collect_train.py`), z-scored with means and standard deviations saved in the checkpoint (`tab_means`, `tab_stds`):

| Group | Features |
|---|---|
| News | `sentiment`, `raw_sentiment`, `news_count`, `has_news`, `days_since_news`, `sentiment_carried` (decayed carry-forward) |
| Previous close | `prev_close`, `prev_close_return` |
| Macro | `nifty50`, `dxy`, `gold`, `india_vix`, `us10y` |
| Shock detector | `shock_flag`, `shock_direction`, `shock_magnitude` |
| Positioning | `vol_regime`, `dist_sma20`, `dist_sma50`, `pct_from_52w_high`, `pct_from_52w_low`, `mean_rev_z`, `relative_strength` |
| Direction signals | `obv_trend`, `volume_price_div`, `gap_persistence`, `market_breadth`, `intraday_position`, `consecutive_dir`, `overnight_return`, `sector_momentum_rank` |

A ticker ID (0 to 49) feeds a learned 16-dimension embedding.

## Targets

The model predicts **market-relative, volatility-normalised returns** (`alpha_norm`, `alpha_norm_5d`, `alpha_norm_20d`). The stock's forward return over h days, minus the Nifty 50's, is divided by a rolling alpha volatility. At inference, outputs are mapped back with:

```text
return = q × rolling_alpha_vol + nifty_expected_return
price  = current_price × (1 + return)
```

5-day and 20-day targets have availability masks (`has_target_5d`, `has_target_20d`), so the last rows of each series still train the 1-day head.

## Model architecture

`model.py` defines `FinvyModel` (config in `ModelConfig`, values as stored in the shipped checkpoint):

[![Ml model architecture diagram](images/architecture/08-ml-model-architecture.png)](images/architecture/08-ml-model-architecture.svg)

Key details:

- **Quantile heads** output five values per horizon and are **sorted** in the forward pass, so q10 ≤ q25 ≤ q50 ≤ q75 ≤ q90 always holds.
- **Intervening attention** (`InterveningAttention`): when the user supplies news, it is added as an extra token whose key vector is scaled by `user_intervention_scale (3.0) × user_weight`, so every tabular token has to attend to it.
- **Additive adjustment with horizon decay**: as a backstop, `user_sentiment × user_weight × scale` is added to the median, decayed by `exp(-lambda_h × h)` with a learnable `lambda_h` per horizon, and capped at 40% of the base prediction's size.
- **Direction heads** give `P(up)` per horizon. They are trained with BCE and reported as `direction_probability`.

## Training

`train.py` (`TrainConfig` defaults):

| Setting | Value |
|---|---|
| Split strategy | Per-ticker walk-forward: each ticker's own timeline is split, then folds are merged across tickers |
| Folds | 5 |
| Embargo | 30 days between train and validation, so overlapping windows cannot leak |
| Validation / test ratios | 0.15 / 0.10 |
| Epochs / early stopping | up to 80, patience 12 (also tracks direction accuracy) |
| Batch size, optimiser | 64, AdamW with lr 3e-4 and weight decay 1e-4, gradient clip 1.0 |
| Oversampling | Extreme-move days (|target| > 2σ) are sampled 10× more often (`WeightedRandomSampler`) |

**Loss.** `MultiHorizonLoss` trains all horizons at once, weighted 1.2 (1d), 0.8 (5d) and 1.0 (20d). Each horizon uses `CombinedLoss`:

- **Quantile (pinball) loss** across the five quantiles
- **Asymmetric Huber loss** on the median, with a 5× penalty for predicting the wrong direction on extreme days. The Huber delta and the extreme threshold scale with the horizon (×1.5 for 5d, ×2 for 20d)
- **Directional loss**: BCE on a soft sign of q50
- **Confidence penalty**: |q50| when the direction is wrong
- plus BCE for the separate direction heads

**Outputs** (in `models/`):

| File | What it is |
|---|---|
| `fold_1.pt` … `fold_5.pt` | One checkpoint per fold (not committed; reproducible) |
| `finvy_best.pt` | Copy of the fold with the lowest validation loss |
| `finvy_final.pt` | Model retrained on each ticker's full train and validation range, evaluated on the last 10%. **Used for live inference** |
| `training_report.json` | Metrics and configuration (below) |

Each checkpoint is a dict: `model_state`, `model_config`, `meta` (`ticker_to_id`, `uses_alpha`, …), `saved_at`, `tab_means` and `tab_stds`. Both shipped weight files are about 3.6 MB.

## training_report.json

The shipped report (trained 2026-05-15) covers **32,831 samples** (4,101 with same-day news, 1,863 extreme days). Test metrics of `finvy_final.pt` on each ticker's held-out last 10%:

| Metric | 1 day | 5 days | 20 days |
|---|---|---|---|
| MAE (normalised alpha units) | 0.783 | 1.719 | 2.270 |
| Direction accuracy | 52.8% | 51.8% | 41.1% |
| Direction accuracy on extreme days | 57.0% | 56.8% | 60.6% |
| 80% interval coverage (q10 to q90) | 84.6% | 88.7% | 83.8% |
| Sharpe proxy | 0.066 | 0.098 | 0.136 |

How to read these: the **intervals are reasonably calibrated** (about 80% coverage is the target), but **direction accuracy is close to a coin flip**, especially at 20 days. The ranges are the useful output. The point forecast is not a trading signal. The report also includes cross-validation averages and per-fold results.

## Inference and MC-dropout uncertainty

`Inference.py` (`FinvyInference`) loads `finvy_final.pt` and, for one ticker:

1. Fetches about 41 days of OHLCV (fallback chain like the collector) and the macro series.
2. Recomputes the same indicators, decayed-sentiment and shock features.
3. Reads the day's sentiment from `data/news/sentiment_daily.csv`, or zeros if the file is missing.
4. Normalises the sequence like the collector does, and z-scores tabular features with the checkpoint's stats.
5. Calls `model.predict_price(...)`.

`predict_price` switches the model to train mode so dropout stays active, runs **20 forward passes** (`mc_passes`), averages the quantiles and direction probabilities, and switches back to eval mode. It also runs once without user news so it can report `user_news_moved_by_pct`. Per horizon, it returns:

```json
{
  "base_case":  {"return_pct": 0.41, "price": 4012.5},
  "worst_case": {"return_pct": -1.2, "price": 3948.1},
  "best_case":  {"return_pct": 1.9,  "price": 4072.3},
  "quartiles":  {"q25_price": 3985.0, "q75_price": 4040.2},
  "signal": "bullish",
  "interval_width_pct": 3.1,
  "direction_probability": 0.54,
  "direction_confidence": "low"
}
```

`signal` is `bullish` if the median return is above +0.2%, `bearish` below -0.2%, otherwise `neutral`. `ai_engine.py` maps `base_case`, `best_case`, `worst_case` and `interval_width_pct` into the `prediction_*` and `pred_*_5d` / `pred_*_20d` columns that the backend stores. In the API, `ai_confidence` after an analysis is `1 - uncertainty_pct / 10`, clamped to 0..1.

When no model prediction is stored, the backend's `_derive_horizon_predictions` builds a fallback: 1-day return = `sentiment × 5%`, a fixed ±2.2% band, and a 5-day value scaled by √5.

## FinBERT sentiment

`ai_engine.py` loads `ProsusAI/finbert` on CPU at startup. For each headline:

```text
probs = softmax(logits)          # [positive, negative, neutral]
score = probs[positive] - probs[negative]     # in [-1, 1]
```

The stock's `sentiment_score` is the mean over today's headlines. The label is `bullish` above 0.1, `bearish` below -0.1, otherwise `neutral`. Headlines come from NewsAPI (last day, if `NEWS_API_KEY` is set) and Yahoo Finance, deduplicated by title. `scrape_news.py` uses the same model to produce the historical `sentiment_daily.csv` for training.

## Risk metrics

`compute_risk_metrics(ticker)` in `main.py`, from 90 days of daily data:

| Metric | Definition |
|---|---|
| **Beta** | `cov(r_stock, r_nifty) / var(r_nifty)` on aligned daily returns against `^NSEI` |
| **RSI-14** | Simple-moving-average RSI: `100 - 100 / (1 + avg_gain_14 / avg_loss_14)` |
| **Sharpe proxy** | `mean(r) / std(r) × √252` over the last 21 daily returns (no risk-free rate) |
| **Volume buy %** | Share of the last 20 sessions that closed above their open |
| **AI confidence** | `100 × (0.30·prediction_certainty + 0.25·sentiment_strength + 0.25·rsi_conviction + 0.20·volume_pressure)`. `sentiment_strength` is currently always 0 |

`compute_buy_sell_pressure` (`/api/pressure/{ticker}`) blends three intraday (5-minute) signals: volume on up candles (50%), distance from VWAP (30%) and position in the day's range (20%), clamped to 10..90%.

## Insider-news predictions

`POST /api/portfolio/{email}/insider-prediction/{stock_id}` lets a user type a piece of news and see its possible effect:

1. `_score_text_with_finbert` (despite its name) asks **Gemini 2.5 Flash** for `{label, score, confidence}`. If that fails, it falls back to a keyword heuristic.
2. `_run_model_prediction` calls the AI engine's `/api/insider-predict`, which runs `FinvyInference.predict(ticker, user_news, user_weight)` on live features with the trained checkpoint. If the engine is unavailable, the backend uses a closed-form fallback: `adjustment = sentiment × weight × e^(-0.05·h)`, capped at ±40%, and returns `model_available: false`.

## Calibrated bands

The trained q10 to q90 bands were too wide: on the held-out test split they covered 83.8% (EOD) and 87.9% (1 week) of outcomes, not the nominal 80%. `calibrate.py` applies split-conformal quantile regression (CQR): on a calibration set it computes the score `max(q10 - y, y - q90)` and takes its finite-sample-corrected 80th percentile as one additive offset per horizon. The calibration set is the final model's validation block, with the last 20 rows per ticker dropped so 5d and 20d targets don't overlap the test period. Predictions use the same 20-pass MC-dropout averaging as the app. A negative offset shrinks the band, and it never moves past q25 or q75.

Results on the untouched test split (3,312 samples, `models/conformal.json`):

| Horizon | Coverage before | Coverage after | Avg width (alpha units) |
|---|---|---|---|
| EOD | 83.8% | 79.3% | 2.77 → 2.43 (−12%) |
| 1 week | 87.9% | 79.0% | 7.48 → 5.81 (−22%) |
| 20 days | 87.8% | 82.5% | 11.77 → 11.37 (limited by the quartile floor) |

With MC-dropout averaging, test direction accuracy is 53.0% (EOD) and 55.2% (1 week). That is a weak signal, so the base case should not be read as a forecast on its own.

`Inference.py` loads `conformal.json` when its `checkpoint` field matches the loaded file. Rerun the script after retraining:

```bash
python calibrate.py --csv data/processed/nifty50_master_dataset.csv
```

RLHF updates change the fusion head in place, so the offsets drift slowly after many updates. Recalibrate after large batches of feedback.

## Online RLHF loop

[![Sequence rlhf loop diagram](images/architecture/seq-rlhf-loop.png)](images/architecture/seq-rlhf-loop.svg)

Feedback only counts for a ticker that the engine has predicted since it last started, because `record_feedback` needs the tensors kept from `predict()`.

The backend maps each vote to a direction (too high = -1, fair = 0, too low = +1) and a weight of `max(0.05, 1 - error_pct/100)`; neither comes from the client. Once 16 samples are buffered, `RLHFFineTuner.finetune` freezes everything except the fusion head, fixes a target of `q50 ± 0.25 × IQR` from the model's own pre-update output (fair votes anchor `q50` in place), and takes 5 weighted MSE steps. The updated checkpoint keeps `tab_means`, `tab_stds` and the training `meta`, and is written atomically.

## Reproducing training

```bash
cd "backend/FINVY MODEL 2.0 - Copy"
pip install -r ../requirementsml.txt feedparser     # scrape_news.py also needs feedparser
python run_pipeline.py                               # scrape -> collect -> train (hours; heavy scraping)
python run_pipeline.py --tickers TCS.NS INFY.NS --years 2 --epochs 20   # quick smoke run
python run_pipeline.py --skip_collect --dataset data/dataset.pkl        # retrain from an existing dataset

python -m pytest tests                               # shapes, losses, embargo, alpha targets, checkpoint inference
python Inference.py --ticker TCS.NS --user_news "Strong Q3 beat" --user_weight 0.8
```

## Known issues

1. **Feature parity is now enforced.** `Inference.py` imports `PRICE_FEATURES`, `TABULAR_FEATURES` and `add_direction_features` from `collect_train.py`, refuses to load a checkpoint whose feature counts differ, and `tests/test_inference_checkpoint.py` loads `finvy_final.pt` and runs `predict()` end to end in CI. `market_breadth` and `sector_momentum_rank` are rebuilt live from a Nifty 50 download; if that fails they fall back to 0.5 and 0.
2. **`ai_confidence.sentiment_strength` is a constant 0** in `compute_risk_metrics`.
