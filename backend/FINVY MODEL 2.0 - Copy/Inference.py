"""
inference.py  —  Finvy Live Inference Engine
=============================================
Bridges the trained model (finvy_final.pt) with real-world usage.

What this does:
  1. Loads finvy_final.pt
  2. For any Nifty 50 ticker + date:
       a. Fetches last 31 days of OHLCV  (Stooq → NSE → yfinance fallback)
       b. Computes the technical and direction features used in training
       c. Loads today's sentiment from sentiment_daily.csv
       d. Fetches today's macro values (nifty50, dxy, gold, india_vix, us10y)
       e. Computes shock features
       f. Normalises EXACTLY the same way as collect_train.py
       g. Calls model.predict_price()
       h. Returns full quantile output for all horizons
  3. Optionally accepts user_sentiment + user_weight for news injection
  4. Hooks into RLHFFineTuner.collect_feedback() for continuous learning

Usage:
  # Command line
  python inference.py --ticker TCS.NS
  python inference.py --ticker RELIANCE.NS --user_news "RBI hikes rates by 50bps"
  python inference.py --ticker INFY.NS --user_news "Strong Q3 results beat estimates" --user_weight 0.9

  # Python API
  from inference import FinvyInference
  engine = FinvyInference("models/finvy_final.pt")
  result = engine.predict("TCS.NS")
  result = engine.predict("TCS.NS", user_news="RBI cuts rates unexpectedly", user_weight=0.85)
  engine.record_feedback("TCS.NS", predicted_return=0.012, reward=1.0)
"""

import argparse
import json
import logging
import os
import random
import time
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import torch
import yfinance as yf

from model import FinvyModel, ModelConfig, RLHFFineTuner

warnings.filterwarnings("ignore")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
)
log = logging.getLogger("inference")


# ══════════════════════════════════════════════════════════════════════════════
# Constants — must match collect_train.py exactly
# ══════════════════════════════════════════════════════════════════════════════

SEQUENCE_LEN = 30       # 30-day lookback window
BUFFER_DAYS  = 10       # extra days fetched to absorb weekends / holidays

# Feature lists and the direction-feature logic are imported from the training
# collector so inference can never drift from what the checkpoint was trained on.
from collect_train import (  # noqa: E402
    NIFTY_50_SECTORS,
    PRICE_FEATURES,
    TABULAR_FEATURES,
    add_direction_features,
)

MACRO_SYMBOLS = {
    "nifty50":   "^NSEI",
    "dxy":       "DX-Y.NYB",
    "gold":      "GC=F",
    "india_vix": "^INDIAVIX",
    "us10y":     "^TNX",
}

_UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/123.0.0.0 Safari/537.36",
]


# ══════════════════════════════════════════════════════════════════════════════
# Session patch (same as collect_train.py)
# ══════════════════════════════════════════════════════════════════════════════

def _patch_yf_session():
    ua = random.choice(_UA_POOL)
    headers = {
        "User-Agent":      ua,
        "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection":      "keep-alive",
    }
    try:
        s = requests.Session()
        s.headers.update(headers)
        s.get("https://finance.yahoo.com", timeout=10)
        try:
            import yfinance.data as _yfdata
            _yfdata.YfData.cookies = s.cookies
        except Exception:
            pass
        try:
            yf.utils.user_agent_headers = headers
        except Exception:
            pass
    except Exception as e:
        log.debug(f"[session] patch failed: {e}")


def _safe_history(ticker_obj, start, end, retries=3) -> pd.DataFrame:
    for attempt in range(retries):
        try:
            hist = ticker_obj.history(
                start=start, end=end,
                interval="1d", auto_adjust=True,
                actions=False, timeout=30
            )
            if not hist.empty:
                return hist
            _patch_yf_session()
            time.sleep(2 + attempt * 2)
        except Exception as e:
            log.warning(f"  [history] attempt {attempt+1}: {e}")
            _patch_yf_session()
            time.sleep(2 + attempt * 2)
    return pd.DataFrame()


# ══════════════════════════════════════════════════════════════════════════════
# Price fetcher — Stooq → yfinance fallback
# (same priority as collect_train.py)
# ══════════════════════════════════════════════════════════════════════════════

def _fetch_ohlcv(ticker: str, start: str, end: str) -> pd.DataFrame:
    # Try Stooq first
    try:
        import pandas_datareader as pdr
        df = pdr.get_data_stooq(ticker, start=start, end=end)
        if not df.empty:
            df = df.sort_index()
            df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
            df = df[["Open", "High", "Low", "Close", "Volume"]]
            df = df[df["Close"] > 0]
            log.info(f"  [price] Stooq: {len(df)} rows for {ticker}")
            return df
    except Exception as e:
        log.debug(f"  [price] Stooq failed: {e}")

    # Fallback to yfinance
    raw = _safe_history(yf.Ticker(ticker), start=start, end=end)
    if not raw.empty:
        raw.index = pd.to_datetime(raw.index).tz_localize(None).normalize()
        df = raw[["Open", "High", "Low", "Close", "Volume"]].copy()
        df = df[df["Close"] > 0]
        log.info(f"  [price] yfinance fallback: {len(df)} rows for {ticker}")
        return df

    return pd.DataFrame()


# ══════════════════════════════════════════════════════════════════════════════
# Technical indicators (identical to collect_train.py)
# ══════════════════════════════════════════════════════════════════════════════

def _ema(s: pd.Series, span: int) -> pd.Series:
    return s.ewm(span=span, adjust=False).mean()


def _add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    close  = df["Close"]
    high   = df["High"]
    low    = df["Low"]
    volume = df["Volume"]

    delta = close.diff()
    gain  = delta.clip(lower=0).rolling(14).mean()
    loss  = (-delta.clip(upper=0)).rolling(14).mean()
    df["rsi"] = 100 - (100 / (1 + gain / (loss + 1e-9)))

    ema12 = _ema(close, 12)
    ema26 = _ema(close, 26)
    df["macd"]        = ema12 - ema26
    df["macd_signal"] = _ema(df["macd"], 9)
    df["macd_hist"]   = df["macd"] - df["macd_signal"]

    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    df["bb_upper"] = sma20 + 2 * std20
    df["bb_lower"] = sma20 - 2 * std20
    df["bb_pct"]   = (close - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"] + 1e-9)

    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low  - close.shift()).abs(),
    ], axis=1)
    df["atr"] = tr.max(axis=1).rolling(14).mean()

    typical      = (high + low + close) / 3
    df["vwap"]      = (typical * volume).rolling(20).sum() / (volume.rolling(20).sum() + 1e-9)
    df["vol_ratio"] = volume / (volume.rolling(20).mean() + 1e-9)

    df["sma5"]       = close.rolling(5).mean()
    df["sma5_slope"] = df["sma5"].diff(3) / (df["sma5"].shift(3) + 1e-9)
    df["range_atr"]  = (high - low) / (df["atr"] + 1e-9)
    df["open_gap"]   = (df["Open"] - close.shift()) / (close.shift() + 1e-9)

    df["ret_1d"]  = close.pct_change(1)
    df["ret_5d"]  = close.pct_change(5)
    df["ret_20d"] = close.pct_change(20)

    df["sma20"]      = close.rolling(20).mean()
    df["sma50"]      = close.rolling(50).mean()
    df["ret_60d"]    = close.pct_change(60)
    df["rvol_5d"]    = close.pct_change().rolling(5).std()
    df["rvol_20d"]   = close.pct_change().rolling(20).std()
    df["rvol_60d"]   = close.pct_change().rolling(60).std()
    df["vol_regime"] = df["rvol_5d"] / (df["rvol_60d"] + 1e-8)
    df["momentum_5_20"]  = df["sma5"] / (df["sma20"] + 1e-9) - 1.0
    df["momentum_20_50"] = df["sma20"] / (df["sma50"] + 1e-9) - 1.0
    df["dist_sma20"] = (close - df["sma20"]) / (df["sma20"] + 1e-9)
    df["dist_sma50"] = (close - df["sma50"]) / (df["sma50"] + 1e-9)

    high_52w = close.rolling(252, min_periods=60).max()
    low_52w  = close.rolling(252, min_periods=60).min()
    df["pct_from_52w_high"] = (close - high_52w) / (high_52w + 1e-9)
    df["pct_from_52w_low"]  = (close - low_52w)  / (low_52w + 1e-9)
    df["mean_rev_z"] = (close - df["sma50"]) / (close.rolling(50).std() + 1e-9)

    delta_w = close.diff(5)
    gain_w  = delta_w.clip(lower=0).rolling(14).mean()
    loss_w  = (-delta_w.clip(upper=0)).rolling(14).mean()
    df["rsi_weekly"] = 100 - (100 / (1 + gain_w / (loss_w + 1e-9)))
    df["pct_up_days_20"] = (close.diff() > 0).rolling(20).mean()

    return df


# ══════════════════════════════════════════════════════════════════════════════
# Decayed carry-forward sentiment (identical to collect_train.py)
# ══════════════════════════════════════════════════════════════════════════════

def _add_decayed_sentiment_features(
    df: pd.DataFrame,
    half_life_days: float = 10.0,
    max_days: int = 60,
) -> pd.DataFrame:
    raw = pd.to_numeric(df.get("sentiment", 0.0), errors="coerce").fillna(0.0)
    has_news = pd.to_numeric(df.get("has_news", 0), errors="coerce").fillna(0).astype(int)

    decayed: list[float] = []
    days_since: list[int] = []
    carried: list[int] = []
    last_sentiment = 0.0
    last_age = None

    for score, has_real_news in zip(raw, has_news):
        if has_real_news > 0:
            last_sentiment = float(score)
            last_age = 0
            decayed.append(last_sentiment)
            days_since.append(0)
            carried.append(0)
            continue

        if last_age is None:
            decayed.append(0.0)
            days_since.append(max_days)
            carried.append(0)
            continue

        last_age = min(last_age + 1, max_days)
        decay = 0.5 ** (last_age / half_life_days)
        decayed.append(float(last_sentiment * decay))
        days_since.append(last_age)
        carried.append(1 if last_age < max_days else 0)

    df["raw_sentiment"] = raw.values
    df["sentiment"] = decayed
    df["days_since_news"] = days_since
    df["sentiment_carried"] = carried
    return df


# ══════════════════════════════════════════════════════════════════════════════
# Shock detector (identical to collect_train.py)
# ══════════════════════════════════════════════════════════════════════════════

def _add_shock_features(df: pd.DataFrame, window: int = 20,
                         threshold: float = 2.0) -> pd.DataFrame:
    s            = df["sentiment"].fillna(0.0)
    rolling_mean = s.rolling(window, min_periods=5).mean().fillna(0.0)
    rolling_std  = s.rolling(window, min_periods=5).std().fillna(1e-8) + 1e-8
    z_score      = (s - rolling_mean) / rolling_std

    df["shock_flag"]      = (z_score.abs() > threshold).astype(int)
    df["shock_direction"] = np.where(df["shock_flag"] == 1, np.sign(z_score).astype(int), 0)
    df["shock_magnitude"] = np.where(df["shock_flag"] == 1, z_score.abs().round(4), 0.0)
    return df


# ══════════════════════════════════════════════════════════════════════════════
# Normalisation (MUST be identical to collect_train.py normalise_sequences)
# ══════════════════════════════════════════════════════════════════════════════

def _normalise(X_seq: np.ndarray) -> np.ndarray:
    """
    Normalisation must match collect_train.py exactly or predictions are garbage.
      OHLCV (first 5 cols) → relative to window-start price (price/base - 1)
      Indicators (rest)    → z-score per sample per feature
    """
    out     = X_seq.copy()
    n_price = 5

    base = out[:, 0, :n_price][:, np.newaxis, :]
    base = np.where(base == 0, 1.0, base)
    out[:, :, :n_price] = out[:, :, :n_price] / base - 1.0

    mean = out[:, :, n_price:].mean(axis=1, keepdims=True)
    std  = out[:, :, n_price:].std(axis=1,  keepdims=True) + 1e-8
    out[:, :, n_price:] = (out[:, :, n_price:] - mean) / std

    return out


# ══════════════════════════════════════════════════════════════════════════════
# FinBERT scorer for user-provided news text
# ══════════════════════════════════════════════════════════════════════════════

class _FinBERTScorer:
    _instance = None

    @classmethod
    def get(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self.enabled = False
        try:
            import torch
            import torch.nn.functional as F
            from transformers import AutoTokenizer, AutoModelForSequenceClassification
            self._torch = torch
            self._F     = F
            self._tok   = AutoTokenizer.from_pretrained("ProsusAI/finbert")
            self._model = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert")
            self._model.eval()
            self.enabled = True
            log.info("FinBERT loaded for user news scoring.")
        except Exception as e:
            log.warning(f"FinBERT unavailable: {e}. User news will use weight=0.")

    def score(self, text: str) -> float:
        if not self.enabled or not text.strip():
            return 0.0
        try:
            enc = self._tok(text, return_tensors="pt", truncation=True, max_length=512)
            with self._torch.no_grad():
                logits = self._model(**enc).logits
            probs = self._F.softmax(logits, dim=1).numpy()[0]
            score = float(probs[0] - probs[1])
            label = "positive" if score > 0.1 else "negative" if score < -0.1 else "neutral"
            log.info(f"  [FinBERT] user news → {score:+.3f} ({label})")
            return score
        except Exception as e:
            log.warning(f"  [FinBERT] scoring error: {e}")
            return 0.0


# ══════════════════════════════════════════════════════════════════════════════
# Main inference engine
# ══════════════════════════════════════════════════════════════════════════════

class FinvyInference:
    """
    Live inference engine for Finvy.

    Loads a trained checkpoint and provides predict() for any Nifty 50 ticker.
    Handles all data fetching, feature engineering, and normalisation internally.
    Hooks into RLHF via record_feedback().

    Example:
        engine = FinvyInference("models/finvy_final.pt")
        result = engine.predict("TCS.NS")
        result = engine.predict("TCS.NS",
                                user_news="RBI hikes rates 50bps surprise",
                                user_weight=0.85)
        engine.record_feedback("TCS.NS",
                               predicted_return=0.012,
                               reward=1.0)
        engine.run_rlhf_update()
    """

    def __init__(self, model_path: str = "models/finvy_final.pt"):
        self.model_path = model_path
        self.device     = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model      = None
        self.model_cfg  = None
        self.rlhf       = None
        self._last_tensors: dict = {}   # stores x_seq, x_tab for RLHF feedback
        self._cross_cache:  dict = {}   # prediction date -> Nifty 50 closes

        self._load_model()
        self._load_sentiment_index()
        _patch_yf_session()

    # ── Model loading ─────────────────────────────────────────────────────

    def _load_model(self):
        path = Path(self.model_path)
        if not path.exists():
            raise FileNotFoundError(
                f"{path} not found. Run: python run_pipeline.py first."
            )

        ckpt           = torch.load(path, map_location=self.device, weights_only=False)
        self.model_cfg = ModelConfig(**ckpt["model_config"])
        self.model     = FinvyModel(self.model_cfg).to(self.device)
        self.model.load_state_dict(ckpt["model_state"])
        self.model.eval()
        self.rlhf = RLHFFineTuner(self.model, lr=1e-4)

        # Load tabular normalization stats saved by collect_train.py
        self.tab_means = np.array(ckpt.get("tab_means", np.zeros(len(TABULAR_FEATURES))), dtype=np.float32)
        self.tab_stds  = np.array(ckpt.get("tab_stds",  np.ones(len(TABULAR_FEATURES))),  dtype=np.float32)
        self.ckpt_meta = ckpt.get("meta", {})

        n_tab = self.model_cfg.n_tabular_features
        n_seq = self.model_cfg.n_price_features
        if len(TABULAR_FEATURES) != n_tab or len(self.tab_means) != n_tab:
            raise ValueError(
                f"Tabular feature mismatch: inference builds {len(TABULAR_FEATURES)}, "
                f"checkpoint expects {n_tab} (tab_means has {len(self.tab_means)})."
            )
        if len(PRICE_FEATURES) != n_seq:
            raise ValueError(
                f"Price feature mismatch: inference builds {len(PRICE_FEATURES)}, "
                f"checkpoint expects {n_seq}."
            )

        # Ticker-to-id mapping and alpha mode flag
        self.ticker_to_id = ckpt.get("meta", {}).get("ticker_to_id", {})
        if not self.ticker_to_id:
            self.ticker_to_id = ckpt.get("ticker_to_id", {})
        self.uses_alpha = ckpt.get("meta", {}).get("uses_alpha", False)

        # Conformal band offsets written by calibrate.py for this checkpoint
        self.interval_offsets = None
        conf_path = path.parent / "conformal.json"
        if conf_path.exists():
            conf = json.loads(conf_path.read_text())
            if conf.get("checkpoint") == path.name:
                self.interval_offsets = conf.get("offsets")
                log.info(f"  conformal offsets : {self.interval_offsets}")
            else:
                log.warning(f"  {conf_path.name} is for {conf.get('checkpoint')}, not {path.name}; bands uncalibrated")

        log.info(f"Model loaded from {path}")
        log.info(f"  n_price_features  : {self.model_cfg.n_price_features}")
        log.info(f"  n_tabular_features: {self.model_cfg.n_tabular_features}")
        log.info(f"  horizons          : {self.model_cfg.horizons}")
        log.info(f"  quantiles         : {self.model_cfg.quantiles}")
        log.info(f"  device            : {self.device}")

    # ── Sentiment index ───────────────────────────────────────────────────

    def _load_sentiment_index(self):
        csv_path = Path("data/news/sentiment_daily.csv")
        self._sentiment_index: dict[str, pd.DataFrame] = {}

        if not csv_path.exists():
            log.warning(
                f"[sentiment] {csv_path} not found. "
                "Sentiment will be 0.0 for all days. "
                "Run scrape_news.py to generate it."
            )
            return

        df = pd.read_csv(csv_path)
        df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.tz_localize(None).dt.normalize()
        df = df.dropna(subset=["date", "ticker"])

        for col in ["sentiment", "news_count", "has_news", "sources", "news_titles"]:
            if col not in df.columns:
                df[col] = 0 if col in ["news_count", "has_news"] else ""

        for ticker, grp in df.groupby("ticker"):
            self._sentiment_index[ticker] = grp.set_index("date")

        log.info(
            f"[sentiment] Loaded {len(df):,} rows for "
            f"{df['ticker'].nunique()} tickers"
        )

    def _get_sentiment_for_date(self, ticker: str, date: pd.Timestamp) -> dict:
        """Returns sentiment dict for a specific ticker + date."""
        default = {
            "sentiment": 0.0, "news_count": 0,
            "has_news": 0, "sources": "", "news_titles": "",
        }

        if ticker not in self._sentiment_index:
            return default

        idx = self._sentiment_index[ticker]
        date = pd.Timestamp(date).tz_localize(None).normalize()

        if date in idx.index:
            row = idx.loc[date]
            return {
                "sentiment":   float(row.get("sentiment", 0.0)),
                "news_count":  int(row.get("news_count", 0)),
                "has_news":    int(row.get("has_news", 1)),
                "sources":     str(row.get("sources", "")),
                "news_titles": str(row.get("news_titles", "")),
            }

        # Look back 1 day for weekend carry-forward
        prev = date - pd.Timedelta(days=1)
        if prev in idx.index:
            row = idx.loc[prev]
            return {
                "sentiment":   float(row.get("sentiment", 0.0)) * 0.5,
                "news_count":  int(row.get("news_count", 0)),
                "has_news":    1,
                "sources":     str(row.get("sources", "")),
                "news_titles": str(row.get("news_titles", "")),
            }

        return default

    # ── Macro fetcher ─────────────────────────────────────────────────────

    def _fetch_macro(self, start: str, end: str) -> pd.DataFrame:
        frames = {}
        for name, sym in MACRO_SYMBOLS.items():
            try:
                h = _safe_history(yf.Ticker(sym), start=start, end=end)
                if not h.empty:
                    h.index = pd.to_datetime(h.index).tz_localize(None).normalize()
                    frames[name] = h["Close"].rename(name)
            except Exception as e:
                log.debug(f"  [macro] {sym} failed: {e}")

        if not frames:
            return pd.DataFrame()

        macro = pd.concat(frames.values(), axis=1).ffill().bfill()
        macro = macro.pct_change().fillna(0)
        return macro

    # ── Build features (the core of inference) ────────────────────────────

    def _build_features(self, ticker: str, as_of_date: datetime = None
                         ) -> tuple[np.ndarray, np.ndarray, float, dict]:
        """
        Fetches all data and builds X_seq, X_tab for the given ticker.

        Returns:
          X_seq       (1, 30, 19)  normalised price sequence
          X_tab       (1, 14)      tabular features for prediction date
          current_price float      last close price (for predict_price())
          meta        dict         useful context (date, news_titles, etc.)
        """
        as_of_date = as_of_date or datetime.now()

        # Need SEQUENCE_LEN + buffer days of OHLCV + extra for indicator warmup
        # Indicators need up to 26 bars to warm up (MACD EMA26)
        fetch_days = SEQUENCE_LEN + BUFFER_DAYS + 300
        start = (as_of_date - timedelta(days=fetch_days * 2)).strftime("%Y-%m-%d")
        end   = (as_of_date + timedelta(days=1)).strftime("%Y-%m-%d")

        # ── Fetch OHLCV ───────────────────────────────────────────────────
        log.info(f"Fetching OHLCV for {ticker}…")
        hist = _fetch_ohlcv(ticker, start, end)

        if hist.empty:
            raise RuntimeError(f"No OHLCV data for {ticker}. Check ticker symbol.")

        if len(hist) < SEQUENCE_LEN + 20:
            raise RuntimeError(
                f"Only {len(hist)} rows for {ticker} — need at least {SEQUENCE_LEN + 20}."
            )

        # ── Compute indicators ────────────────────────────────────────────
        # Direction features run on the full history so OBV and rolling
        # windows warm up the same way they did in training.
        hist = _add_indicators(hist)
        hist = add_direction_features(hist)

        # Use the last SEQUENCE_LEN + 1 complete rows
        # (last row = prediction date, previous 30 = sequence window)
        hist = hist.dropna(subset=["rsi", "macd", "atr"]).tail(SEQUENCE_LEN + 1)

        if len(hist) < SEQUENCE_LEN + 1:
            raise RuntimeError(
                f"After indicator warmup only {len(hist)} rows remain for {ticker}."
            )

        prediction_date = hist.index[-1]
        current_price   = float(hist["Close"].iloc[-1])

        log.info(f"  Prediction date : {prediction_date.date()}")
        log.info(f"  Current price   : ₹{current_price:,.2f}")

        # ── Sentiment for ALL days (needed for carry-forward decay) ──────
        hist["sentiment"]   = 0.0
        hist["news_count"]  = 0
        hist["has_news"]    = 0
        for dt in hist.index:
            s = self._get_sentiment_for_date(ticker, dt)
            hist.loc[dt, "sentiment"]  = s["sentiment"]
            hist.loc[dt, "news_count"] = s["news_count"]
            hist.loc[dt, "has_news"]   = s["has_news"]

        # Rebuild decayed carry-forward sentiment (matches collect_train.py)
        hist = _add_decayed_sentiment_features(hist)

        sent = self._get_sentiment_for_date(ticker, prediction_date)
        log.info(
            f"  Sentiment       : {sent['sentiment']:+.3f} | "
            f"news_count={sent['news_count']} | has_news={sent['has_news']}"
        )

        # ── Shock features ────────────────────────────────────────────────
        hist = _add_shock_features(hist)

        # ── Macro ─────────────────────────────────────────────────────────
        macro = self._fetch_macro(start, end)
        if not macro.empty:
            hist = hist.join(macro, how="left")
            hist[macro.columns] = hist[macro.columns].ffill().bfill().fillna(0.0)

        for col in ["nifty50", "dxy", "gold", "india_vix", "us10y"]:
            if col not in hist.columns:
                hist[col] = 0.0

        # ── Previous close context ────────────────────────────────────────
        hist["prev_close"]        = hist["Close"].shift(1)
        hist["prev_close_return"] = hist["Close"] / (hist["prev_close"] + 1e-9) - 1.0

        # ── Rolling alpha vol for denormalization ─────────────────────────
        stock_ret_1d = hist["Close"].pct_change()
        nifty_ret_1d = hist.get("nifty50", pd.Series(0.0, index=hist.index))
        alpha_1d = stock_ret_1d - nifty_ret_1d
        rolling_alpha_vol = alpha_1d.rolling(20, min_periods=5).std().fillna(
            alpha_1d.std() if alpha_1d.std() > 0 else 0.01
        ).clip(lower=1e-6)
        current_rolling_vol = float(rolling_alpha_vol.iloc[-1])

        # ── Relative strength ─────────────────────────────────────────────
        stock_ret_20d = hist["Close"].pct_change(20)
        nifty_ret_20d = hist["nifty50"].rolling(20).sum()
        hist["relative_strength"] = (stock_ret_20d - nifty_ret_20d).fillna(0.0)

        # ── Cross-ticker features (market_breadth, sector_momentum_rank) ──
        breadth, sector_rank = self._cross_ticker_features(ticker, prediction_date)
        hist.loc[prediction_date, "market_breadth"]       = breadth
        hist.loc[prediction_date, "sector_momentum_rank"] = sector_rank

        # ── Zero-fill any still-missing feature columns ───────────────────
        for col in PRICE_FEATURES + TABULAR_FEATURES:
            if col not in hist.columns:
                log.warning(f"  [build] '{col}' missing — zero-filling")
                hist[col] = 0.0

        # ── Build X_seq: 30-day window ending at prediction_date ─────────
        seq_rows = hist.iloc[-(SEQUENCE_LEN + 1):-1]   # rows [-31:-1] = 30 bars
        X_seq    = seq_rows[PRICE_FEATURES].values.astype(np.float32)
        X_seq    = X_seq[np.newaxis, :, :]              # (1, 30, 19)

        # Normalise — MUST match collect_train.py normalise_sequences()
        X_seq = _normalise(X_seq)

        # ── Build X_tab: tabular features for prediction date ─────────────
        tab_row = hist.iloc[-1]                          # prediction date row
        X_tab   = np.array(
            [float(tab_row.get(col, 0.0)) for col in TABULAR_FEATURES],
            dtype=np.float32,
        )
        # Apply same z-score normalization used during training
        X_tab = (X_tab - self.tab_means) / (self.tab_stds + 1e-8)
        X_tab = X_tab[np.newaxis, :]                    # (1, 17)

        meta = {
            "ticker":            ticker,
            "prediction_date":   prediction_date.date().isoformat(),
            "current_price":     current_price,
            "sentiment":         sent["sentiment"],
            "news_count":        sent["news_count"],
            "has_news":          sent["has_news"],
            "news_titles":       sent["news_titles"],
            "shock_flag":        int(tab_row.get("shock_flag", 0)),
            "shock_magnitude":   float(tab_row.get("shock_magnitude", 0.0)),
            "rolling_alpha_vol": current_rolling_vol,
        }

        return X_seq, X_tab, current_price, meta

    def _cross_ticker_features(self, ticker: str, prediction_date: pd.Timestamp
                               ) -> tuple[float, float]:
        """
        Same definitions as collect_train.main():
          market_breadth       share of Nifty 50 stocks up on the previous trading day
          sector_momentum_rank pct-rank of this stock's 5d return in its sector, scaled to [-1, 1]
        Falls back to the training fill values (0.5, 0.0) if the download fails.
        """
        key = pd.Timestamp(prediction_date).tz_localize(None).normalize()
        try:
            closes = self._cross_cache.get(key)
            if closes is None:
                tickers = sorted(set(NIFTY_50_SECTORS) | {ticker})
                start = (key - timedelta(days=30)).strftime("%Y-%m-%d")
                end   = (key + timedelta(days=1)).strftime("%Y-%m-%d")
                raw = yf.download(tickers, start=start, end=end,
                                  progress=False, auto_adjust=False)
                closes = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw[["Close"]]
                closes.index = pd.to_datetime(closes.index).tz_localize(None).normalize()
                closes = closes.loc[:key].dropna(how="all")
                self._cross_cache = {key: closes}
            if len(closes) < 7:
                raise ValueError(f"only {len(closes)} rows of Nifty 50 closes")

            ret_1d   = closes.pct_change(1, fill_method=None)
            daily_up = (ret_1d > 0).mean(axis=1)
            breadth  = float(daily_up.shift(1).iloc[-1])

            ret_5d = closes.pct_change(5, fill_method=None).iloc[-1]
            sector = NIFTY_50_SECTORS.get(ticker, "Unknown")
            peers  = [t for t in ret_5d.index if NIFTY_50_SECTORS.get(t, "Unknown") == sector]
            ranks  = ret_5d[peers].dropna().rank(pct=True)
            sector_rank = float(ranks[ticker] * 2 - 1) if ticker in ranks else 0.0

            if not np.isfinite(breadth):
                breadth = 0.5
            return breadth, sector_rank
        except Exception as e:
            log.warning(f"  [cross] Nifty 50 breadth/sector rank unavailable ({e}); using neutral values")
            return 0.5, 0.0

    # ── Public: predict ───────────────────────────────────────────────────

    def predict(
        self,
        ticker:       str,
        as_of_date:   datetime = None,
        user_news:    str  = None,
        user_weight:  float = 0.8,
    ) -> dict:
        """
        Main prediction method.

        Args:
            ticker      : NSE ticker e.g. "TCS.NS"
            as_of_date  : predict as of this date (default: today)
            user_news   : optional news text — FinBERT scored and injected
            user_weight : how much to trust user news (0.0 to 1.0)

        Returns:
            Full prediction dict with quantile ranges for each horizon,
            plus metadata and user news contribution info.
        """
        log.info(f"\n{'='*55}")
        log.info(f"Predicting: {ticker}")
        if user_news:
            log.info(f"User news : \"{user_news[:80]}\"")

        # Build features
        X_seq, X_tab, current_price, meta = self._build_features(ticker, as_of_date)

        # Store tensors for RLHF feedback
        self._last_tensors[ticker] = {
            "x_seq":    torch.from_numpy(X_seq).float(),
            "x_tab":    torch.from_numpy(X_tab).float(),
            "meta":     meta,
        }

        # Score user news with FinBERT if provided
        user_sentiment = None
        if user_news and user_weight > 0:
            scorer         = _FinBERTScorer.get()
            user_sentiment = scorer.score(user_news)
            log.info(
                f"  User sentiment  : {user_sentiment:+.3f} | "
                f"weight={user_weight:.2f}"
            )

        # Run model prediction
        x_seq_t = torch.from_numpy(X_seq).float().to(self.device)
        x_tab_t = torch.from_numpy(X_tab).float().to(self.device)

        ticker_id_int = self.ticker_to_id.get(ticker, 0)

        result = self.model.predict_price(
            x_seq_t, x_tab_t,
            current_price  = current_price,
            user_sentiment = user_sentiment,
            user_weight    = user_weight if user_news else 0.0,
            ticker_id      = ticker_id_int,
            rolling_alpha_vol = meta.get("rolling_alpha_vol", 0.01),
            interval_offsets  = self.interval_offsets,
        )

        # Attach metadata to result
        result["meta"] = meta
        result["user_news"] = {
            "text":      user_news,
            "sentiment": round(user_sentiment, 4) if user_sentiment is not None else None,
            "weight":    user_weight if user_news else 0.0,
        }

        self._print_result(result, meta)
        return result

    # ── Public: record feedback for RLHF ─────────────────────────────────

    def record_feedback(
        self,
        ticker:           str,
        predicted_return: float,
        reward:           float,
        direction:        float | None = None,
    ):
        """
        Records trader feedback for RLHF fine-tuning.

        Call this the day AFTER a prediction, once you know if it was correct.

        Args:
            ticker           : same ticker used in predict()
            predicted_return : the return that was predicted (q50 / 100)
            reward           : feedback weight (magnitude is used)
            direction        : -1 too high, +1 too low, 0 fair
        """
        if ticker not in self._last_tensors:
            log.warning(
                f"[RLHF] No stored tensors for {ticker}. "
                "Call predict() first before recording feedback."
            )
            return

        stored = self._last_tensors[ticker]
        self.rlhf.collect_feedback(
            x_seq            = stored["x_seq"],
            x_tab            = stored["x_tab"],
            predicted_return = predicted_return,
            reward           = reward,
            direction        = direction,
            ticker_id        = self.ticker_to_id.get(ticker, 0),
        )

        log.info(
            f"[RLHF] Feedback recorded for {ticker} | "
            f"predicted={predicted_return:+.4f} | reward={reward:+.1f} | "
            f"buffer_size={len(self.rlhf.buffer)}"
        )

    def run_rlhf_update(self, min_samples: int = 16) -> float | None:
        """
        Runs one RLHF fine-tune step if buffer has enough samples.
        Only the fusion head is updated — LSTM and Transformer stay frozen.

        Returns loss value or None if not enough samples yet.
        """
        loss = self.rlhf.finetune(min_samples=min_samples)
        if loss is not None:
            log.info(f"[RLHF] Fine-tune complete | loss={loss:.6f}")
            # Save updated model
            # Keep tab_means/tab_stds and the training meta (ticker_to_id,
            # uses_alpha); without them the reloaded model normalises wrongly.
            meta = dict(self.ckpt_meta)
            meta["rlhf_updated_at"] = datetime.now().isoformat()
            tmp_path = f"{self.model_path}.tmp"
            torch.save({
                "model_state":  self.model.state_dict(),
                "model_config": self.model_cfg.__dict__,
                "meta":         meta,
                "tab_means":    self.tab_means,
                "tab_stds":     self.tab_stds,
                "saved_at":     datetime.now().isoformat(),
            }, tmp_path)
            os.replace(tmp_path, self.model_path)
            log.info(f"[RLHF] Updated model saved → {self.model_path}")
        else:
            log.info(
                f"[RLHF] Not enough samples yet "
                f"({len(self.rlhf.buffer)}/{min_samples})"
            )
        return loss

    # ── Pretty print ──────────────────────────────────────────────────────

    def _print_result(self, result: dict, meta: dict):
        print(f"\n{'='*55}")
        print(f"  {meta['ticker']}  |  {meta['prediction_date']}  |  ₹{meta['current_price']:,.2f}")
        if meta["has_news"]:
            print(f"  News: {meta['news_count']} headlines | sentiment={meta['sentiment']:+.3f}")
        if meta["shock_flag"]:
            print(f"  ⚠️  SENTIMENT SHOCK detected (magnitude={meta['shock_magnitude']:.2f}σ)")
        print(f"{'='*55}")

        horizon_labels = {"1d": "1-Day", "5d": "5-Day", "20d": "20-Day"}
        for label, data in result.items():
            if label in ("meta", "user_news"):
                continue
            h_label = horizon_labels.get(label, label)
            signal_icon = "🟢" if data["signal"] == "bullish" else "🔴" if data["signal"] == "bearish" else "⚪"
            print(f"\n  {h_label}  {signal_icon} {data['signal'].upper()}")
            print(f"    Base case   : ₹{data['base_case']['price']:>10,.2f}  ({data['base_case']['return_pct']:+.2f}%)")
            print(f"    Worst case  : ₹{data['worst_case']['price']:>10,.2f}  ({data['worst_case']['return_pct']:+.2f}%)")
            print(f"    Best case   : ₹{data['best_case']['price']:>10,.2f}  ({data['best_case']['return_pct']:+.2f}%)")
            print(f"    Uncertainty : ±{data['interval_width_pct']/2:.2f}%")
            if result["user_news"]["text"]:
                print(f"    User news Δ : {data['user_news_moved_by_pct']:+.3f}%  (decay={data['horizon_decay_factor']:.2f})")

        print(f"\n{'='*55}\n")


# ══════════════════════════════════════════════════════════════════════════════
# CLI
# ══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="Finvy — Live NSE Stock Prediction"
    )
    parser.add_argument("--ticker",      required=True, help="NSE ticker e.g. TCS.NS")
    parser.add_argument("--model",       default="models/finvy_final.pt")
    parser.add_argument("--user_news",   default=None,
                        help="Optional news text — FinBERT scored and injected")
    parser.add_argument("--user_weight", type=float, default=0.8,
                        help="How much to trust user news (0.0 to 1.0, default 0.8)")
    parser.add_argument("--feedback",    action="store_true",
                        help="After prediction, prompt for reward feedback (for RLHF)")
    args = parser.parse_args()

    engine = FinvyInference(model_path=args.model)

    result = engine.predict(
        ticker      = args.ticker,
        user_news   = args.user_news,
        user_weight = args.user_weight,
    )

    # Optional RLHF feedback collection
    if args.feedback:
        print("\nRecord feedback for RLHF (press Enter to skip):")
        pred_ret = result["1d"]["base_case"]["return_pct"] / 100
        try:
            reward_str = input(
                "  Was this prediction useful? "
                "[+1 = correct/useful, 0 = neutral, -1 = wrong]: "
            ).strip()
            if reward_str in ("+1", "1"):
                engine.record_feedback(args.ticker, pred_ret, reward=+1.0)
            elif reward_str == "0":
                engine.record_feedback(args.ticker, pred_ret, reward=0.0)
            elif reward_str == "-1":
                engine.record_feedback(args.ticker, pred_ret, reward=-1.0)
            else:
                print("  Skipped.")

            # Try RLHF update
            engine.run_rlhf_update()

        except (KeyboardInterrupt, EOFError):
            print("\n  Skipped.")


if __name__ == "__main__":
    main()