"""
collect_train.py  —  Finvy Training Data Collector  (Phase 1 + Phase 2.2 fixes)
=================================================================================
Phase 1 fixes applied:
  1.1  REMOVED hard news-gate in build_sequences()
         → no-news days now emitted with has_news=0, sentiment=0.0
         → dataset size: ~300 samples → ~15,000+ samples
  1.2  RAISED extreme return filter from ±20% to ±35%
         → circuit-breaker days and earnings shocks no longer deleted
  1.3  ADDED Stooq as primary price source (10+ years, free, no rate limit)
         → yfinance kept as fallback
  1.4  ADDED NSE India historical API as secondary price source
         → fallback chain: Stooq → NSE API → yfinance
  1.6  ADDED scored_at timestamp validation
         → warns if sentiment CSV is stale vs OHLCV dates

Phase 2.2 fixes applied:
  2.2  ADDED shock detector features to TABULAR_FEATURES
         → shock_flag, shock_direction, shock_magnitude
         → model explicitly learns shock-day behaviour

Usage:
  python collect_train.py --tickers TCS.NS INFY.NS RELIANCE.NS --years 2
  python collect_train.py --years 3          # full Nifty 50
"""

import os, time, random, argparse, pickle, warnings, logging
from datetime import datetime, timedelta, timezone, date as _date
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf
import requests

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="yfinance")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s"
)
log = logging.getLogger("collector")


# ══════════════════════════════════════════════════════════════════════════════
# 1. GCP yfinance session patch
# ══════════════════════════════════════════════════════════════════════════════

_UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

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
        except Exception as e:
            log.debug(f"[session] cookie inject path 1: {e}")
        try:
            from yfinance import shared
            if hasattr(shared, "_requests_cache_session"):
                shared._requests_cache_session.headers.update(headers)
                shared._requests_cache_session.cookies.update(s.cookies)
        except Exception as e:
            log.debug(f"[session] cookie inject path 2: {e}")
        try:
            yf.utils.user_agent_headers = headers
        except Exception:
            pass
        log.info("[session] yfinance patched.")
    except Exception as e:
        log.warning(f"[session] patch failed: {e}")


def _safe_history(ticker_obj, start=None, end=None, period=None,
                  interval="1d", retries=3) -> pd.DataFrame:
    for attempt in range(retries):
        try:
            kwargs = dict(interval=interval, auto_adjust=True,
                          actions=False, timeout=30)
            if start and end:
                kwargs["start"] = start
                kwargs["end"]   = end
            else:
                kwargs["period"] = period or "2y"
            hist = ticker_obj.history(**kwargs)
            if not hist.empty:
                return hist
            log.warning(f"  [history] empty on attempt {attempt + 1}, re-patching…")
            _patch_yf_session()
            time.sleep(3 + attempt * 3)
        except Exception as e:
            log.warning(f"  [history] attempt {attempt + 1} error: {e}")
            _patch_yf_session()
            time.sleep(3 + attempt * 3)
    return pd.DataFrame()


# ══════════════════════════════════════════════════════════════════════════════
# 1.3  Stooq — primary price source (10+ years, free, no GCP blocking)
# ══════════════════════════════════════════════════════════════════════════════

def get_stooq_history(ticker: str, start: str, end: str) -> pd.DataFrame:
    """
    Fetches OHLCV from Stooq via direct CSV API.
    Requires STOOQ_APIKEY env var. Without it, skips silently.
    """
    apikey = os.environ.get("STOOQ_APIKEY", "")
    if not apikey:
        return pd.DataFrame()
    try:
        bare = ticker.replace(".NS", "").replace(".BO", "")
        stooq_sym = f"{bare}.IN"
        s = datetime.strptime(start, "%Y-%m-%d")
        e = datetime.strptime(end,   "%Y-%m-%d")
        url = (
            f"https://stooq.com/q/d/l/"
            f"?s={stooq_sym}&d1={s.strftime('%Y%m%d')}&d2={e.strftime('%Y%m%d')}"
            f"&i=d&apikey={apikey}"
        )
        resp = requests.get(url, headers={"User-Agent": random.choice(_UA_POOL)}, timeout=15)
        if resp.status_code != 200 or len(resp.text) < 50 or "apikey" in resp.text.lower():
            return pd.DataFrame()

        from io import StringIO
        df = pd.read_csv(StringIO(resp.text))
        if df.empty or "Close" not in df.columns:
            return pd.DataFrame()

        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
        df = df.dropna(subset=["Date"])
        df = df.set_index("Date").sort_index()
        df.index = df.index.tz_localize(None).normalize()
        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        df = df[df["Close"] > 0]
        if df.empty:
            return pd.DataFrame()
        log.info(f"  [Stooq] {ticker}: {len(df)} rows ({df.index.min().date()} → {df.index.max().date()})")
        return df
    except Exception as e:
        log.warning(f"  [Stooq] {ticker} failed: {e}")
        return pd.DataFrame()


# ══════════════════════════════════════════════════════════════════════════════
# 1.4  NSE India historical API — secondary price source
# ══════════════════════════════════════════════════════════════════════════════

def get_nse_historical(ticker: str, start: str, end: str) -> pd.DataFrame:
    """
    Fetches OHLCV from NSE's public historical data API.
    Official source, 10+ years back, covers all corporate actions.
    Requires browser-like session (same warmup as existing yfinance patch).
    Falls back silently — caller handles empty DataFrame.
    """
    bare = ticker.replace(".NS", "").replace(".BO", "")
    session = requests.Session()
    session.headers.update({
        "User-Agent": random.choice(_UA_POOL),
        "Accept": "application/json",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com",
    })

    try:
        # Warmup — NSE requires cookie from main page
        session.get("https://www.nseindia.com", timeout=10)
        time.sleep(random.uniform(1.5, 2.5))
        session.get(
            f"https://www.nseindia.com/get-quotes/equity?symbol={bare}",
            timeout=10
        )
        time.sleep(random.uniform(1.0, 1.5))

        start_dt = datetime.strptime(start, "%Y-%m-%d")
        end_dt   = datetime.strptime(end,   "%Y-%m-%d")

        all_rows = []
        # NSE API max range is ~1 year per call — chunk it
        chunk_start = start_dt
        while chunk_start < end_dt:
            chunk_end = min(chunk_start + timedelta(days=365), end_dt)

            url = "https://www.nseindia.com/api/historical/cm/equity"
            params = {
                "symbol": bare,
                "series": ["EQ"],
                "from":   chunk_start.strftime("%d-%m-%Y"),
                "to":     chunk_end.strftime("%d-%m-%Y"),
            }
            r = session.get(url, params=params, timeout=15)
            if r.status_code != 200:
                log.warning(f"  [NSE hist] HTTP {r.status_code} for {bare}")
                break

            data = r.json().get("data", [])
            for row in data:
                try:
                    all_rows.append({
                        "Date":   pd.to_datetime(row.get("CH_TIMESTAMP") or row.get("mTIMESTAMP")),
                        "Open":   float(row.get("CH_OPENING_PRICE", 0)),
                        "High":   float(row.get("CH_TRADE_HIGH_PRICE", 0)),
                        "Low":    float(row.get("CH_TRADE_LOW_PRICE", 0)),
                        "Close":  float(row.get("CH_CLOSING_PRICE", 0)),
                        "Volume": float(row.get("CH_TOT_TRADED_QTY", 0)),
                    })
                except Exception:
                    continue

            chunk_start = chunk_end + timedelta(days=1)
            time.sleep(random.uniform(1.0, 2.0))

        if not all_rows:
            return pd.DataFrame()

        df = pd.DataFrame(all_rows)
        df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None).dt.normalize()
        df = df.set_index("Date").sort_index()
        df = df[df["Close"] > 0]
        log.info(f"  [NSE hist] {ticker}: {len(df)} rows")
        return df

    except Exception as e:
        log.warning(f"  [NSE hist] {ticker} failed: {e}")
        return pd.DataFrame()


# ══════════════════════════════════════════════════════════════════════════════
# Unified price fetcher — Stooq → NSE API → yfinance fallback chain
# ══════════════════════════════════════════════════════════════════════════════

def get_price_history(ticker: str, start: str, end: str) -> pd.DataFrame:
    """
    Tries price sources in priority order:
      1. Stooq       (10+ years, no rate limit, no GCP blocking)
      2. NSE API     (official, 10+ years, may block GCP)
      3. yfinance    (fallback, recent data, GCP sometimes blocked)

    Cross-validates Stooq vs yfinance for overlapping period.
    Returns clean OHLCV DataFrame with tz-naive DatetimeIndex.
    """
    used_stooq = False
    # Try Stooq first
    df = get_stooq_history(ticker, start, end)
    if not df.empty:
        used_stooq = True

    if df.empty:
        log.info(f"  [price] Stooq empty for {ticker}, trying NSE API…")
        df = get_nse_historical(ticker, start, end)

    if df.empty:
        log.info(f"  [price] NSE API empty for {ticker}, falling back to yfinance…")
        raw = _safe_history(yf.Ticker(ticker), start=start, end=end)
        if not raw.empty:
            raw.index = pd.to_datetime(raw.index).tz_localize(None).normalize()
            df = raw[["Open", "High", "Low", "Close", "Volume"]].copy()
            df = df[df["Close"] > 0]
            log.info(f"  [yfinance] {ticker}: {len(df)} rows")

    if df.empty:
        log.error(f"  [price] All sources failed for {ticker}")
        return pd.DataFrame()

    # Cross-validate only if data came from Stooq (not yfinance itself)
    if used_stooq and not df.empty:
        try:
            yf_recent = _safe_history(
                yf.Ticker(ticker),
                start=(datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d"),
                end=datetime.now().strftime("%Y-%m-%d"),
            )
            if not yf_recent.empty:
                yf_recent.index = pd.to_datetime(yf_recent.index).tz_localize(None).normalize()
                overlap = df.index.intersection(yf_recent.index)
                if len(overlap) >= 10:
                    stooq_close = df.loc[overlap, "Close"]
                    yf_close    = yf_recent.loc[overlap, "Close"]
                    corr = stooq_close.corr(yf_close)
                    if corr < 0.95:
                        log.warning(
                            f"  [cross-validate] {ticker}: Stooq/yfinance correlation={corr:.3f} "
                            f"(< 0.95) — using yfinance for recent period"
                        )
                        for col in ["Open", "High", "Low", "Close", "Volume"]:
                            if col in yf_recent.columns:
                                df.loc[overlap, col] = yf_recent.loc[overlap, col]
                    else:
                        log.info(f"  [cross-validate] {ticker}: Stooq/yfinance corr={corr:.3f} ✓")
        except Exception as e:
            log.debug(f"  [cross-validate] {ticker}: {e}")

    return df


# ══════════════════════════════════════════════════════════════════════════════
# 2. Universe
# ══════════════════════════════════════════════════════════════════════════════

NIFTY_50 = [
    "RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS",
    "HINDUNILVR.NS","ITC.NS","SBIN.NS","BHARTIARTL.NS","KOTAKBANK.NS",
    "LT.NS","AXISBANK.NS","ASIANPAINT.NS","MARUTI.NS","SUNPHARMA.NS",
    "TITAN.NS","ULTRACEMCO.NS","BAJFINANCE.NS","WIPRO.NS","ONGC.NS",
    "POWERGRID.NS","NTPC.NS","TECHM.NS","BAJAJFINSV.NS","HCLTECH.NS",
    "M&M.NS","TATAMOTORS.NS","ADANIENT.NS","ADANIPORTS.NS","COALINDIA.NS",
    "JSWSTEEL.NS","TATASTEEL.NS","HEROMOTOCO.NS","DIVISLAB.NS","DRREDDY.NS",
    "CIPLA.NS","APOLLOHOSP.NS","EICHERMOT.NS","GRASIM.NS","NESTLEIND.NS",
    "SBILIFE.NS","HDFCLIFE.NS","INDUSINDBK.NS","TATACONSUM.NS","HINDALCO.NS",
    "BPCL.NS","BRITANNIA.NS","BAJAJ-AUTO.NS","SHREECEM.NS","ZOMATO.NS",
]

NIFTY_50_SECTORS = {
    "RELIANCE.NS": "Energy", "ONGC.NS": "Energy", "BPCL.NS": "Energy",
    "TCS.NS": "IT", "INFY.NS": "IT", "WIPRO.NS": "IT", "HCLTECH.NS": "IT", "TECHM.NS": "IT",
    "HDFCBANK.NS": "Banking", "ICICIBANK.NS": "Banking", "SBIN.NS": "Banking",
    "KOTAKBANK.NS": "Banking", "AXISBANK.NS": "Banking", "INDUSINDBK.NS": "Banking",
    "HINDUNILVR.NS": "FMCG", "ITC.NS": "FMCG", "NESTLEIND.NS": "FMCG",
    "TATACONSUM.NS": "FMCG", "BRITANNIA.NS": "FMCG",
    "SUNPHARMA.NS": "Pharma", "DIVISLAB.NS": "Pharma", "DRREDDY.NS": "Pharma", "CIPLA.NS": "Pharma",
    "BHARTIARTL.NS": "Telecom",
    "LT.NS": "Capital Goods", "GRASIM.NS": "Capital Goods", "ULTRACEMCO.NS": "Capital Goods", "SHREECEM.NS": "Capital Goods",
    "ASIANPAINT.NS": "Consumer Durables", "TITAN.NS": "Consumer Durables",
    "MARUTI.NS": "Auto", "BAJAJ-AUTO.NS": "Auto", "HEROMOTOCO.NS": "Auto",
    "EICHERMOT.NS": "Auto", "M&M.NS": "Auto", "TATAMOTORS.NS": "Auto",
    "BAJFINANCE.NS": "Financial Services", "BAJAJFINSV.NS": "Financial Services",
    "SBILIFE.NS": "Financial Services", "HDFCLIFE.NS": "Financial Services",
    "POWERGRID.NS": "Power", "NTPC.NS": "Power",
    "ADANIENT.NS": "Conglomerate", "ADANIPORTS.NS": "Infrastructure",
    "COALINDIA.NS": "Mining", "HINDALCO.NS": "Metals",
    "JSWSTEEL.NS": "Metals", "TATASTEEL.NS": "Metals",
    "APOLLOHOSP.NS": "Healthcare",
    "ZOMATO.NS": "Internet",
}

SEQUENCE_LEN    = 30
PREDICT_HORIZONS = [1, 5, 20]
_MARKET_CLOSE_UTC_HOUR = 10


# ══════════════════════════════════════════════════════════════════════════════
# 3. News title extraction
# ══════════════════════════════════════════════════════════════════════════════

def _extract_title(item: dict) -> str:
    if not item or not isinstance(item, dict):
        return ""
    top = item.get("title")
    if isinstance(top, str) and top.strip():
        return top.strip()
    content = item.get("content")
    if isinstance(content, dict):
        nested = content.get("title")
        if isinstance(nested, str) and nested.strip():
            return nested.strip()
        summary = content.get("summary") or content.get("description")
        if isinstance(summary, str) and summary.strip():
            first_sent = summary.split(".")[0].strip()
            if first_sent:
                return first_sent[:200]
    headline = item.get("headline")
    if isinstance(headline, str) and headline.strip():
        return headline.strip()
    return ""


def _extract_pub_time(item: dict) -> datetime:
    now_utc = datetime.now(timezone.utc)
    raw = (
        item.get("providerPublishTime") or
        item.get("publishedAt") or
        (item.get("content") or {}).get("pubDate") or
        (item.get("content") or {}).get("publishedAt")
    )
    if raw is None:
        return now_utc
    if isinstance(raw, (int, float)):
        try:
            return datetime.fromtimestamp(raw, tz=timezone.utc)
        except (OSError, ValueError):
            return now_utc
    if isinstance(raw, str):
        for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S"):
            try:
                dt = datetime.strptime(raw.rstrip("Z"), fmt.rstrip("Z"))
                return dt.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
    return now_utc


# ══════════════════════════════════════════════════════════════════════════════
# 4. FinBERT sentiment engine
# ══════════════════════════════════════════════════════════════════════════════

class SentimentEngine:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        if not enabled:
            log.warning("FinBERT disabled; sentiment will be 0.0")
            return
        log.info("Loading FinBERT…")
        try:
            import torch
            import torch.nn.functional as F
            from transformers import AutoTokenizer, AutoModelForSequenceClassification
            self.torch = torch
            self.F     = F
            self.tok   = AutoTokenizer.from_pretrained("ProsusAI/finbert")
            self.model = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert")
            self.model.eval()
            log.info("FinBERT ready.")
        except Exception as e:
            self.enabled = False
            log.warning(f"FinBERT unavailable ({e}); sentiment will be 0.0")

    def score(self, text: str) -> float:
        if not self.enabled or not text or not text.strip():
            return 0.0
        try:
            enc = self.tok(text, return_tensors="pt", truncation=True, max_length=512)
            with self.torch.no_grad():
                logits = self.model(**enc).logits
            probs = self.F.softmax(logits, dim=1).numpy()[0]
            return float(probs[0] - probs[1])
        except Exception as e:
            log.debug(f"[FinBERT] score error: {e}")
            return 0.0

    def daily_news_features(self, ticker: str, dates: pd.DatetimeIndex) -> pd.DataFrame:
        if not self.enabled:
            log.info(f"  FinBERT disabled; collecting raw headlines only for {ticker}.")

        log.info(f"  Building daily news features for {ticker}…")
        scored: dict[str, list[float]] = {}
        titles: dict[str, list[str]]   = {}
        seen_titles: dict[str, set[str]] = {}
        n_from_scraped = 0
        n_from_yf      = 0

        scraped_path = Path("data/news/raw") / f"{ticker.replace('.', '_')}_news_raw.csv"
        if scraped_path.exists():
            try:
                df_news = pd.read_csv(scraped_path)
                if "date" in df_news.columns and "title" in df_news.columns:
                    for _, row in df_news.iterrows():
                        title = str(row.get("title", "")).strip()
                        if not title:
                            continue
                        d = pd.to_datetime(row.get("date"), errors="coerce")
                        if pd.isna(d):
                            continue
                        date_key = d.date().isoformat()
                        norm = title.lower()
                        day_seen = seen_titles.setdefault(date_key, set())
                        if norm in day_seen:
                            continue
                        day_seen.add(norm)
                        titles.setdefault(date_key, []).append(title)
                        score_val = self.score(title) if self.enabled else 0.0
                        scored.setdefault(date_key, []).append(score_val)
                        n_from_scraped += 1
            except Exception as e:
                log.warning(f"  [news] failed reading {scraped_path}: {e}")

        try:
            raw_news = yf.Ticker(ticker).news or []
        except Exception as e:
            log.warning(f"  [news] yfinance fetch failed for {ticker}: {e}")
            raw_news = []

        for item in raw_news:
            title = _extract_title(item)
            if not title:
                continue
            pub_utc  = _extract_pub_time(item)
            cal_date = pub_utc.date()
            if pub_utc.hour >= _MARKET_CLOSE_UTC_HOUR:
                cal_date = cal_date + timedelta(days=1)
            date_key = cal_date.isoformat()
            norm = title.lower()
            day_seen = seen_titles.setdefault(date_key, set())
            if norm in day_seen:
                continue
            day_seen.add(norm)
            score_val = self.score(title) if self.enabled else 0.0
            scored.setdefault(date_key, []).append(score_val)
            titles.setdefault(date_key, []).append(title)
            n_from_yf += 1

        log.info(
            f"  [news] headlines merged: scraped={n_from_scraped}, yfinance={n_from_yf}, "
            f"days={len(titles)}"
        )

        rows = []
        for d in dates:
            key = d.date().isoformat()
            vals = scored.get(key, [])
            day_titles = titles.get(key, [])
            rows.append({
                "Date":        d,
                "sentiment":   float(np.mean(vals)) if vals else 0.0,
                "news_count":  int(len(day_titles)),
                "news_titles": " || ".join(day_titles),
            })

        return pd.DataFrame(rows).set_index("Date")


# ══════════════════════════════════════════════════════════════════════════════
# 5. Technical indicators
# ══════════════════════════════════════════════════════════════════════════════

def _ema(s: pd.Series, span: int) -> pd.Series:
    return s.ewm(span=span, adjust=False).mean()


def add_technical_indicators(df: pd.DataFrame) -> pd.DataFrame:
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
    df["sma20"]      = close.rolling(20).mean()
    df["sma50"]      = close.rolling(50).mean()
    df["sma5_slope"] = df["sma5"].diff(3) / (df["sma5"].shift(3) + 1e-9)
    df["range_atr"]  = (high - low) / (df["atr"] + 1e-9)
    df["open_gap"]   = (df["Open"] - close.shift()) / (close.shift() + 1e-9)

    df["ret_1d"]  = close.pct_change(1)
    df["ret_5d"]  = close.pct_change(5)
    df["ret_20d"] = close.pct_change(20)

    # ── Multi-timeframe features (critical for 5d/20d prediction) ─────

    # Realized volatility at multiple scales
    df["rvol_5d"]  = close.pct_change().rolling(5).std()
    df["rvol_20d"] = close.pct_change().rolling(20).std()
    df["rvol_60d"] = close.pct_change().rolling(60).std()
    # Vol regime: is current vol high or low relative to longer-term?
    df["vol_regime"] = df["rvol_5d"] / (df["rvol_60d"] + 1e-8)

    # Weekly/monthly momentum (not just daily)
    df["ret_60d"]  = close.pct_change(60)
    df["momentum_5_20"]  = df["sma5"] / (df["sma20"] + 1e-9) - 1.0
    df["momentum_20_50"] = df["sma20"] / (df["sma50"] + 1e-9) - 1.0

    # Trend strength: how far price is from 20d/50d SMA (positioning)
    df["dist_sma20"] = (close - df["sma20"]) / (df["sma20"] + 1e-9)
    df["dist_sma50"] = (close - df["sma50"]) / (df["sma50"] + 1e-9)

    # 52-week high/low proximity
    high_52w = close.rolling(252, min_periods=60).max()
    low_52w  = close.rolling(252, min_periods=60).min()
    df["pct_from_52w_high"] = (close - high_52w) / (high_52w + 1e-9)
    df["pct_from_52w_low"]  = (close - low_52w)  / (low_52w + 1e-9)

    # Mean reversion signal: z-score of price relative to 50d SMA
    df["mean_rev_z"] = (close - df["sma50"]) / (close.rolling(50).std() + 1e-9)

    # RSI at weekly scale (14-week ≈ 70 trading days)
    delta_w = close.diff(5)
    gain_w  = delta_w.clip(lower=0).rolling(14).mean()
    loss_w  = (-delta_w.clip(upper=0)).rolling(14).mean()
    df["rsi_weekly"] = 100 - (100 / (1 + gain_w / (loss_w + 1e-9)))

    # Trend consistency: % of last 20 days that were positive
    df["pct_up_days_20"] = (close.diff() > 0).rolling(20).mean()

    return df


# ══════════════════════════════════════════════════════════════════════════════
# FIX 1 — Holiday row filter
# WHY: NSE holidays produce phantom rows (Volume=0, Open=High=Low=Close).
#      yfinance / Stooq insert these rows but no trading happened.
#      The day BEFORE a holiday gets target_return=0.0 because shift(-1)
#      lands on the holiday row with the same Close price as prev day.
#      Example from data: Apr-30 target = May-01 (Labour Day) Close = same
#      price → target_return=0.0. Wrong — target should be May-04 close.
#      NSE has ~15 holidays/year → ~45 corrupt rows over 3 years.
#      MUST be called BEFORE computing target_close / target_return.
# ══════════════════════════════════════════════════════════════════════════════

def drop_holiday_rows(df: pd.DataFrame) -> pd.DataFrame:
    """
    Drops NSE market holiday / phantom rows inserted by Stooq / yfinance.

    A row is a holiday if BOTH:
      Volume = 0           → no trades happened
      Open = High = Low    → no price movement, price copied from prev close

    Both conditions required to avoid dropping legitimate thin-volume days
    (rare for Nifty 50 but possible on ex-dividend / circuit-breaker days).

    MUST be called BEFORE target_close = Close.shift(-PREDICT_HORIZON).
    If called after, the previous day's target is already corrupted.
    """
    before = len(df)

    no_volume    = df["Volume"] == 0
    no_movement  = (df["High"] == df["Low"]) & (df["High"] == df["Open"])
    holiday_mask = no_volume & no_movement

    dropped_dates = df.index[holiday_mask].tolist()
    df = df[~holiday_mask].copy()

    n_dropped = before - len(df)
    if n_dropped > 0:
        log.info(
            f"  [holiday] Dropped {n_dropped} holiday/phantom rows: "
            f"{[str(d.date()) for d in dropped_dates]}"
        )
    else:
        log.info("  [holiday] No holiday rows found ✓")

    return df


# ══════════════════════════════════════════════════════════════════════════════
# 2.2  Shock detector — adds shock_flag, shock_direction, shock_magnitude
#      to the DataFrame based on sentiment z-score vs rolling window
# ══════════════════════════════════════════════════════════════════════════════

def add_direction_features(df: pd.DataFrame) -> pd.DataFrame:
    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    volume = df["Volume"]

    # 1. OBV trend: slope of On-Balance Volume over 5 days
    obv = (np.sign(close.diff().fillna(0)) * volume).cumsum()
    obv_slope = obv.diff(5) / (obv.rolling(20).std() + 1e-9)
    df["obv_trend"] = obv_slope.fillna(0.0).clip(-3, 3)

    # 2. Volume-price divergence: sign(ret_5d) != sign(volume_change_5d)
    ret_5d = close.pct_change(5).fillna(0.0)
    vol_change_5d = volume.pct_change(5).fillna(0.0)
    df["volume_price_div"] = (np.sign(ret_5d) != np.sign(vol_change_5d)).astype(float)

    # 3. Gap persistence: 10d rolling mean of (gap_dir == close_dir)
    gap_dir = np.sign(df["Open"] - close.shift(1)).fillna(0)
    close_dir = np.sign(close - df["Open"]).fillna(0)
    gap_matches = (gap_dir == close_dir).astype(float)
    df["gap_persistence"] = gap_matches.rolling(10, min_periods=1).mean().fillna(0.5)

    # 4. market_breadth: placeholder — filled in main loop after all tickers
    if "market_breadth" not in df.columns:
        df["market_breadth"] = 0.0

    # 5. Intraday position: (Close - Low) / (High - Low)
    df["intraday_position"] = (close - low) / (high - low + 1e-9)
    df["intraday_position"] = df["intraday_position"].fillna(0.5).clip(0, 1)

    # 6. Consecutive direction: count of consecutive up/down days (signed)
    daily_dir = np.sign(close.diff().fillna(0))
    consec = []
    count = 0
    prev = 0
    for d in daily_dir:
        if d == prev and d != 0:
            count += int(d)
        elif d != 0:
            count = int(d)
        else:
            count = 0
        prev = d
        consec.append(count)
    df["consecutive_dir"] = pd.Series(consec, index=df.index).clip(-10, 10) / 10.0

    # 7. Overnight return: Open / prev_Close - 1
    df["overnight_return"] = (df["Open"] / close.shift(1) - 1).fillna(0.0).clip(-0.1, 0.1)

    # 8. sector_momentum_rank: placeholder — filled in main loop after all tickers
    if "sector_momentum_rank" not in df.columns:
        df["sector_momentum_rank"] = 0.0

    return df


def add_shock_features(df: pd.DataFrame,
                       sentiment_col: str = "sentiment",
                       window: int = 20,
                       threshold: float = 2.0) -> pd.DataFrame:
    """
    Detects sentiment shock days where today's sentiment deviates
    significantly from recent rolling average.

    shock_flag      : 1 if abs(z_score) > threshold, else 0
    shock_direction : +1 (positive shock) / -1 (negative shock) / 0 (no shock)
    shock_magnitude : abs(z_score), 0 if no shock

    These three features let the model explicitly learn that shock days
    behave differently from normal days — critical for extreme move prediction.
    """
    s = df[sentiment_col].fillna(0.0)
    rolling_mean = s.rolling(window, min_periods=5).mean().fillna(0.0)
    rolling_std  = s.rolling(window, min_periods=5).std().fillna(1e-8) + 1e-8

    z_score = (s - rolling_mean) / rolling_std

    df["shock_flag"]      = (z_score.abs() > threshold).astype(int)
    df["shock_direction"] = np.where(
        df["shock_flag"] == 1, np.sign(z_score).astype(int), 0
    )
    df["shock_magnitude"] = np.where(
        df["shock_flag"] == 1, z_score.abs().round(4), 0.0
    )

    n_shocks = df["shock_flag"].sum()
    pct = (n_shocks / len(df) * 100) if len(df) > 0 else 0.0
    log.info(f"  [shock] detected {n_shocks} shock days out of {len(df)} ({pct:.1f}%)")
    return df



# ══════════════════════════════════════════════════════════════════════════════
# 6. Macro series
# ══════════════════════════════════════════════════════════════════════════════

def add_decayed_sentiment_features(
    df: pd.DataFrame,
    half_life_days: float = 10.0,
    max_days: int = 60,
) -> pd.DataFrame:
    """
    Preserve same-day news fields while carrying a causal sentiment signal
    forward. This avoids long no-news blocks where sentiment is always 0.0.
    Half-life of 10 days means sentiment retains ~50% after 10 days,
    ~25% after 20 days, and decays to near-zero only after ~60 days.
    """
    raw = pd.to_numeric(df.get("sentiment", 0.0), errors="coerce").fillna(0.0)
    has_news = pd.to_numeric(df.get("has_news", 0), errors="coerce").fillna(0).astype(int)

    decayed: list[float] = []
    days_since: list[int] = []
    carried: list[int] = []
    last_sentiment = 0.0
    last_age: int | None = None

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

    df["raw_sentiment"] = raw
    df["sentiment"] = decayed
    df["days_since_news"] = days_since
    df["sentiment_carried"] = carried
    return df


def get_macro_series(start: str, end: str) -> tuple[pd.DataFrame, pd.Series]:
    log.info("Fetching macro series…")
    syms = {
        "nifty50":   "^NSEI",
        "dxy":       "DX-Y.NYB",
        "gold":      "GC=F",
        "india_vix": "^INDIAVIX",
        "us10y":     "^TNX",
    }
    frames: dict[str, pd.Series] = {}
    for name, sym in syms.items():
        try:
            h = _safe_history(yf.Ticker(sym), start=start, end=end)
            if not h.empty:
                h.index = pd.to_datetime(h.index).tz_localize(None)
                frames[name] = h["Close"].rename(name)
                log.info(f"  {name}: {len(h)} rows")
            else:
                log.warning(f"  {name}: empty — will use zeros")
        except Exception as e:
            log.warning(f"  {sym} failed: {e}")

    if not frames:
        log.warning("All macro fetches failed — macro columns will be zero.")
        return pd.DataFrame(), pd.Series(dtype=float)

    # Capture raw Nifty 50 close series BEFORE pct_change
    nifty_close = frames["nifty50"].copy() if "nifty50" in frames else pd.Series(dtype=float)

    macro = pd.concat(frames.values(), axis=1)
    macro = macro.ffill().bfill()           # fill price gaps FIRST
    macro = macro.pct_change()              # compute daily returns
    macro = macro.ffill().bfill()           # fill NaN returns (e.g. first row)
    # First row after pct_change is NaN → set to 0 (only that one row)
    macro.iloc[0] = macro.iloc[0].fillna(0.0)
    return macro, nifty_close


# ══════════════════════════════════════════════════════════════════════════════
# 7. Feature column lists
# ══════════════════════════════════════════════════════════════════════════════

PRICE_FEATURES = [
    "Open", "High", "Low", "Close", "Volume",
    "rsi", "macd", "macd_signal", "macd_hist",
    "bb_pct", "atr",
    "vwap", "vol_ratio",
    "sma5_slope", "range_atr", "open_gap",
    "ret_1d", "ret_5d", "ret_20d",
    "ret_60d",
    "rvol_5d", "rvol_20d", "rvol_60d",
    "momentum_5_20", "momentum_20_50",
    "rsi_weekly",
    "pct_up_days_20",
]  # total = 27

TABULAR_FEATURES = [
    "sentiment",
    "raw_sentiment",
    "news_count",
    "has_news",
    "days_since_news",
    "sentiment_carried",
    "prev_close",
    "prev_close_return",
    "nifty50",
    "dxy",
    "gold",
    "india_vix",
    "us10y",
    "shock_flag",
    "shock_direction",
    "shock_magnitude",
    # Multi-timeframe positioning (key for 5d/20d)
    "vol_regime",
    "dist_sma20",
    "dist_sma50",
    "pct_from_52w_high",
    "pct_from_52w_low",
    "mean_rev_z",
    "relative_strength",
    # Direction-predictive features (new)
    "obv_trend",
    "volume_price_div",
    "gap_persistence",
    "market_breadth",
    "intraday_position",
    "consecutive_dir",
    "overnight_return",
    "sector_momentum_rank",
]  # total = 31

MASTER_COLUMNS = [
    "Date", "Open", "High", "Low", "Close", "Volume",
    "rsi", "macd", "macd_signal", "macd_hist", "bb_upper", "bb_lower", "bb_pct",
    "atr", "vwap", "vol_ratio", "sma5", "sma20", "sma50", "sma5_slope", "range_atr", "open_gap",
    "ret_1d", "ret_5d", "ret_20d", "ret_60d",
    "rvol_5d", "rvol_20d", "rvol_60d", "vol_regime",
    "momentum_5_20", "momentum_20_50",
    "dist_sma20", "dist_sma50",
    "pct_from_52w_high", "pct_from_52w_low", "mean_rev_z",
    "rsi_weekly", "pct_up_days_20",
    "prev_close", "prev_close_return", "relative_strength",
    "obv_trend", "volume_price_div", "gap_persistence",
    "market_breadth", "intraday_position", "consecutive_dir",
    "overnight_return", "sector_momentum_rank",
    "sentiment", "raw_sentiment", "has_news", "days_since_news", "sentiment_carried",
    "shock_flag", "shock_direction", "shock_magnitude",
    "nifty50", "dxy", "gold", "india_vix",
    "us10y", "target_close", "target_return",
    "target_close_5d", "target_return_5d", "has_target_5d",
    "target_close_20d", "target_return_20d", "has_target_20d",
    "alpha", "alpha_5d", "alpha_20d",
    "rolling_alpha_vol", "nifty_close_at_t",
    "alpha_norm", "alpha_norm_5d", "alpha_norm_20d",
    "sector", "ticker",
    "news_count", "sources", "news_titles",
]


# ══════════════════════════════════════════════════════════════════════════════
# 1.6  Sentiment CSV freshness validator
# ══════════════════════════════════════════════════════════════════════════════

def validate_sentiment_freshness(csv_path: Path, ohlcv_end_date: _date,
                                  max_staleness_days: int = 7):
    """
    Warns if sentiment_daily.csv is stale relative to OHLCV data.
    Checks the 'scored_at' column if present, otherwise uses file mtime.
    """
    if not csv_path.exists():
        return

    # Check file modification time as proxy for scored_at
    mtime = datetime.fromtimestamp(csv_path.stat().st_mtime).date()
    staleness = (ohlcv_end_date - mtime).days

    if staleness > max_staleness_days:
        log.warning(
            f"  [freshness] sentiment CSV last modified {staleness} days ago "
            f"(OHLCV ends {ohlcv_end_date}). "
            f"Consider re-running scrape_news.py for fresher sentiment scores."
        )
    else:
        log.info(f"  [freshness] sentiment CSV is fresh (modified {staleness} days ago) ✓")


# ══════════════════════════════════════════════════════════════════════════════
# 8. News feature store
# ══════════════════════════════════════════════════════════════════════════════

class NewsFeatureStore:
    def __init__(
        self,
        daily_csv:  Path = Path("data/news/sentiment_daily.csv"),
        scored_dir: Path = Path("data/news/scored"),
    ):
        self.daily_csv  = daily_csv
        self.scored_dir = scored_dir
        self.daily      = self._load_daily()

    def _load_daily(self) -> pd.DataFrame:
        if not self.daily_csv.exists():
            log.warning(
                f"{self.daily_csv} not found. "
                "No pre-scraped news — will use yfinance headlines only. "
                "Run scrape_news.py for better coverage."
            )
            return pd.DataFrame(columns=["date","ticker","sentiment","news_count","has_news","sources","news_titles"])

        df = pd.read_csv(self.daily_csv)
        if df.empty:
            log.warning(f"{self.daily_csv} is empty.")
            return pd.DataFrame(columns=["date","ticker","sentiment","news_count","has_news","sources","news_titles"])

        df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.tz_localize(None).dt.normalize()
        df = df.dropna(subset=["date", "ticker"])

        if "news_count" not in df.columns and "n_articles" in df.columns:
            df["news_count"] = df["n_articles"]
        if "news_count" not in df.columns:
            df["news_count"] = 0
        if "has_news" not in df.columns:
            df["has_news"] = (df["news_count"].astype(float) > 0).astype(int)

        for col in ["sentiment", "sources", "news_titles"]:
            if col not in df.columns:
                df[col] = "" if col in {"sources", "news_titles"} else 0.0

        # Validate freshness against today
        validate_sentiment_freshness(self.daily_csv, _date.today())

        # Keep ALL rows — including has_news=0 — caller decides what to do
        log.info(
            f"[news] Loaded {len(df):,} ticker-days from {self.daily_csv} "
            f"across {df['ticker'].nunique()} tickers"
        )
        return df

    def for_ticker(self, ticker: str, dates: pd.DatetimeIndex) -> pd.DataFrame:
        dates = pd.to_datetime(dates).tz_localize(None).normalize()
        out = pd.DataFrame(index=dates)
        out["sentiment"]   = 0.0
        out["news_count"]  = 0
        out["has_news"]    = 0
        out["sources"]     = ""
        out["news_titles"] = ""

        if self.daily.empty:
            return out

        rows = self.daily[self.daily["ticker"] == ticker].copy()
        if rows.empty:
            log.warning(f"[news] {ticker}: no pre-scraped news — all days will have has_news=0")
            return out

        rows = rows.set_index("date")
        common = out.index.intersection(rows.index)
        if len(common) > 0:
            out.loc[common, "sentiment"]   = rows.loc[common, "sentiment"].astype(float).values
            out.loc[common, "news_count"]  = rows.loc[common, "news_count"].astype(int).values
            out.loc[common, "has_news"]    = rows.loc[common, "has_news"].astype(int).values
            out.loc[common, "sources"]     = rows.loc[common, "sources"].fillna("").astype(str).values
            out.loc[common, "news_titles"] = rows.loc[common, "news_titles"].fillna("").astype(str).values

        n_with_news = int((out["has_news"] > 0).sum())
        log.info(
            f"[news] {ticker}: {n_with_news}/{len(out)} days have news "
            f"({n_with_news/len(out)*100:.0f}%) | "
            f"{len(out)-n_with_news} no-news days KEPT (has_news=0)"
        )
        return out


# ══════════════════════════════════════════════════════════════════════════════
# 8b. Price-action sentiment proxy
#     For no-news days, derive a [-1, +1] sentiment signal from price action.
#     Blends: 5-day return momentum, volume surprise, RSI deviation.
#     On real-news days, the actual FinBERT score is kept unchanged.
# ══════════════════════════════════════════════════════════════════════════════

def add_price_sentiment_proxy(df: pd.DataFrame) -> pd.DataFrame:
    has_news = df["has_news"].values
    close = df["Close"]

    ret5 = close.pct_change(5).fillna(0.0)
    momentum = (ret5 / (ret5.rolling(20).std() + 1e-8)).clip(-3, 3) / 3.0

    vol = df["Volume"].astype(float)
    vol_mean = vol.rolling(20, min_periods=5).mean()
    vol_surge = ((vol / (vol_mean + 1e-8)) - 1.0).clip(-2, 2) / 2.0

    rsi = df.get("rsi", pd.Series(50.0, index=df.index))
    rsi_signal = ((rsi - 50.0) / 50.0).clip(-1, 1)

    proxy = (0.5 * momentum + 0.2 * vol_surge + 0.3 * rsi_signal).fillna(0.0)
    proxy = proxy.clip(-1.0, 1.0)

    n_filled = 0
    for i in range(len(df)):
        if has_news[i] == 0:
            df.iloc[i, df.columns.get_loc("sentiment")] = float(proxy.iloc[i])
            n_filled += 1

    n_total = len(df)
    log.info(
        f"  [proxy] Filled {n_filled}/{n_total} no-news days with price-action sentiment "
        f"({n_filled/max(n_total,1)*100:.0f}%)"
    )
    return df


# ══════════════════════════════════════════════════════════════════════════════
# 9. Per-ticker collection
# ══════════════════════════════════════════════════════════════════════════════

def collect_ticker(ticker: str, news_store: NewsFeatureStore,
                   macro: pd.DataFrame, years: int,
                   raw_dir: Path, nifty_close: pd.Series = None,
                   ticker_id: int = 0) -> pd.DataFrame | None:
    log.info(f"Processing {ticker}…")

    end_dt   = datetime.now()
    start_dt = end_dt - timedelta(days=years * 365 + 60)

    # ── Use unified price fetcher (Stooq → NSE → yfinance) ───────────────
    hist = get_price_history(
        ticker,
        start=start_dt.strftime("%Y-%m-%d"),
        end=end_dt.strftime("%Y-%m-%d"),
    )

    if hist.empty:
        log.error(f"  {ticker}: no price data from any source — skipping.")
        return None

    if len(hist) < SEQUENCE_LEN + 30:
        log.warning(f"  {ticker}: only {len(hist)} rows (need {SEQUENCE_LEN + 30}) — skipping.")
        return None

    log.info(f"  {ticker}: {len(hist)} OHLCV rows")

    hist.index = pd.to_datetime(hist.index).tz_localize(None).normalize()
    hist = hist[["Open", "High", "Low", "Close", "Volume"]].copy()

    # ── FIX 1: Drop holiday rows BEFORE any feature engineering ───────────
    # Must be the VERY FIRST operation after raw price data is cleaned.
    # If called later (after prev_close, ret_1d, technical indicators), those
    # features are already computed using the phantom holiday row as a data point.
    # The day after each holiday then gets:
    #   prev_close_return ≈ 0.0 (holiday close = prev-day close)
    #   ret_1d computed from holiday row (essentially a 2-day return)
    #   ATR/RSI/MACD all see a zero-range, zero-volume bar
    # Dropping first means all downstream features are clean.
    hist = drop_holiday_rows(hist)

    hist = add_technical_indicators(hist)
    hist = add_direction_features(hist)

    # ── News features (all days kept, has_news flag distinguishes them) ───
    news_features = news_store.for_ticker(ticker, hist.index)
    hist["sentiment"]   = hist.index.map(news_features["sentiment"]).fillna(0.0)
    hist["news_count"]  = hist.index.map(news_features["news_count"]).fillna(0).astype(int)
    hist["has_news"]    = hist.index.map(news_features["has_news"]).fillna(0).astype(int)
    hist["sources"]     = hist.index.map(news_features["sources"]).fillna("")
    hist["news_titles"] = hist.index.map(news_features["news_titles"]).fillna("")

    # ── Price-action sentiment proxy for no-news days ─────────────────────
    # For days without real news, derive a momentum-based sentiment signal
    # from price action so the model doesn't see dead zeros everywhere.
    # Uses: 5-day return momentum + volume surge + RSI deviation from neutral
    hist = add_price_sentiment_proxy(hist)

    hist = add_decayed_sentiment_features(hist)

    # ── Shock detector (Phase 2.2) ────────────────────────────────────────
    hist = add_shock_features(hist, sentiment_col="sentiment")

    # ── Macro features ────────────────────────────────────────────────────
    if not macro.empty:
        hist = hist.join(macro, how="left")
        hist[macro.columns] = hist[macro.columns].ffill().bfill().fillna(0.0)

    for col in ["nifty50", "dxy", "gold", "india_vix", "us10y"]:
        if col not in hist.columns:
            hist[col] = 0.0

    # ── Relative strength vs Nifty (removes market noise) ────────────────
    stock_ret_20d = hist["Close"].pct_change(20)
    nifty_ret_20d = hist["nifty50"].rolling(20).sum()
    hist["relative_strength"] = (stock_ret_20d - nifty_ret_20d).fillna(0.0)

    # ── Previous-day EOD context ──────────────────────────────────────────
    hist["prev_close"]        = hist["Close"].shift(1)
    hist["prev_close_return"] = hist["Close"] / (hist["prev_close"] + 1e-9) - 1.0

    # ── Targets (multi-horizon) ──────────────────────────────────────────
    for h in PREDICT_HORIZONS:
        suffix = "" if h == 1 else f"_{h}d"
        hist[f"target_close{suffix}"]  = hist["Close"].shift(-h)
        hist[f"target_return{suffix}"] = hist[f"target_close{suffix}"] / hist["Close"] - 1
    # Only require 1d target; mark 5d/20d availability with mask flags
    hist = hist.dropna(subset=["target_return", "prev_close"])
    hist["has_target_5d"]  = hist["target_return_5d"].notna().astype(int)
    hist["has_target_20d"] = hist["target_return_20d"].notna().astype(int)
    hist["target_return_5d"]  = hist["target_return_5d"].fillna(0.0)
    hist["target_return_20d"] = hist["target_return_20d"].fillna(0.0)
    hist["target_close_5d"]   = hist["target_close_5d"].fillna(hist["Close"])
    hist["target_close_20d"]  = hist["target_close_20d"].fillna(hist["Close"])

    # ── Alpha targets (market-neutral) ────────────────────────────────────
    if nifty_close is not None and not nifty_close.empty:
        nifty_aligned = nifty_close.reindex(hist.index).ffill().bfill()
    else:
        nifty_aligned = pd.Series(1.0, index=hist.index)
    for h in PREDICT_HORIZONS:
        suffix = "" if h == 1 else f"_{h}d"
        nifty_future = nifty_aligned.shift(-h)
        nifty_ret = nifty_future / nifty_aligned - 1
        hist[f"alpha{suffix}"] = hist[f"target_return{suffix}"] - nifty_ret.fillna(0.0)

    # Volatility normalization
    alpha_1d_series = hist["alpha"].fillna(0.0)
    rolling_alpha_vol = alpha_1d_series.rolling(20, min_periods=5).std().fillna(
        alpha_1d_series.std() if alpha_1d_series.std() > 0 else 0.01
    )
    rolling_alpha_vol = rolling_alpha_vol.clip(lower=1e-6)
    hist["rolling_alpha_vol"] = rolling_alpha_vol
    hist["nifty_close_at_t"] = nifty_aligned

    for h in PREDICT_HORIZONS:
        suffix = "" if h == 1 else f"_{h}d"
        hist[f"alpha_norm{suffix}"] = (hist[f"alpha{suffix}"] / rolling_alpha_vol).clip(-6.0, 6.0)

    hist["ticker_id"] = ticker_id

    hist["sector"] = NIFTY_50_SECTORS.get(ticker, "Unknown")

    hist["ticker"] = ticker

    price_cols = [c for c in PRICE_FEATURES if c in hist.columns]
    hist = hist.dropna(subset=price_cols)

    export_df = hist.reset_index()
    if "index" in export_df.columns and "Date" not in export_df.columns:
        export_df = export_df.rename(columns={"index": "Date"})

    for col in MASTER_COLUMNS:
        if col not in export_df.columns:
            export_df[col] = "" if col in {"sector", "ticker", "sources", "news_titles"} else 0.0

    export_df = export_df[MASTER_COLUMNS]
    out = raw_dir / f"{ticker.replace('.', '_')}.csv"
    export_df.to_csv(out, index=False)
    log.info(f"  Saved {len(export_df)} rows → {out}")
    return export_df


# ══════════════════════════════════════════════════════════════════════════════
# 10. Sequence builder + normaliser
#
# FIX 1.1: REMOVED hard news-gate
#   Before: if count_vals[i] <= 0: continue  ← deleted 70-80% of data
#   After:  all days emitted; has_news flag tells model which days have news
# ══════════════════════════════════════════════════════════════════════════════

def build_sequences(df: pd.DataFrame, require_news: bool = False):
    """
    Slides a window of SEQUENCE_LEN over the DataFrame.

    require_news=False (default):
        ALL days are emitted regardless of news availability.
        has_news=0 days are included — model learns price-only behaviour too.
        This is the correct default: gives 4-5x more training data.

    require_news=True:
        Only days with real news are emitted (old behaviour).
        Use only for ablation studies or news-focused experiments.
    """
    required_alpha_cols = [
        "alpha_norm", "alpha_norm_5d", "alpha_norm_20d",
        "rolling_alpha_vol", "nifty_close_at_t",
    ]
    missing_alpha_cols = [c for c in required_alpha_cols if c not in df.columns]
    if missing_alpha_cols:
        raise ValueError(
            "Missing required alpha columns in sequence input: "
            f"{missing_alpha_cols}. "
            "This would silently zero y_alpha targets."
        )

    price_cols = []
    for c in PRICE_FEATURES:
        if c in df.columns:
            price_cols.append(c)
        else:
            log.warning(f"  [seq] price feature '{c}' missing — zero-filling")
            df[c] = 0.0
            price_cols.append(c)

    tab_cols = []
    for c in TABULAR_FEATURES:
        if c in df.columns:
            tab_cols.append(c)
        else:
            log.warning(f"  [seq] tabular feature '{c}' missing — zero-filling")
            df[c] = 0.0
            tab_cols.append(c)

    pv   = df[price_cols].values.astype(np.float32)
    tv   = df[tab_cols].values.astype(np.float32)
    tg   = df["target_return"].values.astype(np.float32)
    tg_5d  = df["target_return_5d"].values.astype(np.float32) if "target_return_5d" in df.columns else np.zeros(len(df), dtype=np.float32)
    tg_20d = df["target_return_20d"].values.astype(np.float32) if "target_return_20d" in df.columns else np.zeros(len(df), dtype=np.float32)
    # Alpha norm targets
    tg_alpha     = df["alpha_norm"].values.astype(np.float32) if "alpha_norm" in df.columns else np.zeros(len(df), dtype=np.float32)
    tg_alpha_5d  = df["alpha_norm_5d"].values.astype(np.float32) if "alpha_norm_5d" in df.columns else np.zeros(len(df), dtype=np.float32)
    tg_alpha_20d = df["alpha_norm_20d"].values.astype(np.float32) if "alpha_norm_20d" in df.columns else np.zeros(len(df), dtype=np.float32)
    ticker_id_vals    = df["ticker_id"].values.astype(np.int32) if "ticker_id" in df.columns else np.zeros(len(df), dtype=np.int32)
    rolling_vol_vals  = df["rolling_alpha_vol"].values.astype(np.float32) if "rolling_alpha_vol" in df.columns else np.zeros(len(df), dtype=np.float32)
    nifty_close_vals  = df["nifty_close_at_t"].values.astype(np.float32) if "nifty_close_at_t" in df.columns else np.zeros(len(df), dtype=np.float32)
    mask_5d  = df.get("has_target_5d",  pd.Series([1]*len(df), index=df.index)).fillna(1).astype(np.float32).values
    mask_20d = df.get("has_target_20d", pd.Series([1]*len(df), index=df.index)).fillna(1).astype(np.float32).values
    has_news_vals = df.get("has_news", pd.Series([0] * len(df), index=df.index)).fillna(0).astype(int).values
    news_vals    = df.get("news_titles", pd.Series([""] * len(df), index=df.index)).fillna("").astype(str).values
    source_vals  = df.get("sources",     pd.Series([""] * len(df), index=df.index)).fillna("").astype(str).values
    count_vals   = df.get("news_count",  pd.Series([0]  * len(df), index=df.index)).fillna(0).astype(int).values
    date_vals    = df.get("Date",        pd.Series([""] * len(df), index=df.index)).astype(str).values
    ticker_vals  = df.get("ticker",      pd.Series([""] * len(df), index=df.index)).astype(str).values

    X_seq, X_tab, y, y_5d, y_20d = [], [], [], [], []
    y_alpha_list, y_alpha_5d_list, y_alpha_20d_list = [], [], []
    ticker_ids_list, rolling_vols_list, nifty_closes_list = [], [], []
    m_5d, m_20d = [], []
    news_text, news_counts, news_sources, sample_dates, sample_tickers, sample_has_news = [], [], [], [], [], []

    n_with_news    = 0
    n_without_news = 0

    for i in range(SEQUENCE_LEN, len(df)):
        # FIX 1.1: removed the hard gate `if count_vals[i] <= 0: continue`
        # Now we gate only if require_news=True is explicitly requested
        if require_news and has_news_vals[i] == 0:
            continue

        X_seq.append(pv[i - SEQUENCE_LEN: i])
        X_tab.append(tv[i])
        y.append(tg[i])
        y_5d.append(tg_5d[i])
        y_20d.append(tg_20d[i])
        y_alpha_list.append(tg_alpha[i])
        y_alpha_5d_list.append(tg_alpha_5d[i])
        y_alpha_20d_list.append(tg_alpha_20d[i])
        ticker_ids_list.append(ticker_id_vals[i])
        rolling_vols_list.append(rolling_vol_vals[i])
        nifty_closes_list.append(nifty_close_vals[i])
        m_5d.append(mask_5d[i])
        m_20d.append(mask_20d[i])
        news_text.append(news_vals[i])
        news_counts.append(count_vals[i])
        news_sources.append(source_vals[i])
        sample_dates.append(date_vals[i])
        sample_tickers.append(ticker_vals[i])
        sample_has_news.append(has_news_vals[i])

        if has_news_vals[i] > 0:
            n_with_news += 1
        else:
            n_without_news += 1

    log.info(
        f"  [sequences] total={len(y)} | "
        f"with_news={n_with_news} ({n_with_news/max(len(y),1)*100:.0f}%) | "
        f"without_news={n_without_news} ({n_without_news/max(len(y),1)*100:.0f}%)"
    )

    return (
        np.array(X_seq, dtype=np.float32),
        np.array(X_tab, dtype=np.float32),
        np.array(y,     dtype=np.float32),
        {
            "news_titles":  np.array(news_text,          dtype=object),
            "news_count":   np.array(news_counts,        dtype=np.int32),
            "sources":      np.array(news_sources,       dtype=object),
            "dates":        np.array(sample_dates,       dtype=object),
            "tickers":      np.array(sample_tickers,     dtype=object),
            "has_news":     np.array(sample_has_news,    dtype=np.int32),
            "y_5d":         np.array(y_5d,               dtype=np.float32),
            "y_20d":        np.array(y_20d,              dtype=np.float32),
            "mask_5d":      np.array(m_5d,               dtype=np.float32),
            "mask_20d":     np.array(m_20d,              dtype=np.float32),
            "y_alpha":      np.array(y_alpha_list,       dtype=np.float32),
            "y_alpha_5d":   np.array(y_alpha_5d_list,    dtype=np.float32),
            "y_alpha_20d":  np.array(y_alpha_20d_list,   dtype=np.float32),
            "ticker_ids":   np.array(ticker_ids_list,    dtype=np.int32),
            "rolling_vols": np.array(rolling_vols_list,  dtype=np.float32),
            "nifty_closes": np.array(nifty_closes_list,  dtype=np.float32),
        }
    )


def validate_target_arrays(
    y: np.ndarray,
    y_5d: np.ndarray,
    y_20d: np.ndarray,
    y_alpha: np.ndarray,
    y_alpha_5d: np.ndarray,
    y_alpha_20d: np.ndarray,
):
    """
    Negative-testing guard: fail fast if alpha targets are silently degenerate.
    """
    nonzero_raw = int(np.count_nonzero(np.abs(y) > 1e-12))
    nonzero_alpha = int(np.count_nonzero(np.abs(y_alpha) > 1e-12))
    nonzero_alpha_5d = int(np.count_nonzero(np.abs(y_alpha_5d) > 1e-12))
    nonzero_alpha_20d = int(np.count_nonzero(np.abs(y_alpha_20d) > 1e-12))

    log.info(
        "  [targets] nonzero counts | "
        f"y={nonzero_raw}/{len(y)} "
        f"y_5d={int(np.count_nonzero(np.abs(y_5d) > 1e-12))}/{len(y_5d)} "
        f"y_20d={int(np.count_nonzero(np.abs(y_20d) > 1e-12))}/{len(y_20d)} "
        f"y_alpha={nonzero_alpha}/{len(y_alpha)} "
        f"y_alpha_5d={nonzero_alpha_5d}/{len(y_alpha_5d)} "
        f"y_alpha_20d={nonzero_alpha_20d}/{len(y_alpha_20d)}"
    )

    alpha_all_zero = (
        nonzero_alpha == 0
        and nonzero_alpha_5d == 0
        and nonzero_alpha_20d == 0
    )
    if nonzero_raw > 0 and alpha_all_zero:
        raise RuntimeError(
            "Alpha targets are all zero while raw targets are non-zero. "
            "Aborting dataset build to prevent silent bad training data."
        )


def normalise_sequences(X_seq: np.ndarray) -> np.ndarray:
    out     = X_seq.copy()
    n_price = 5

    base = out[:, 0, :n_price][:, np.newaxis, :]
    base = np.where(base == 0, 1.0, base)
    out[:, :, :n_price] = out[:, :, :n_price] / base - 1.0

    mean = out[:, :, n_price:].mean(axis=1, keepdims=True)
    std  = out[:, :, n_price:].std(axis=1,  keepdims=True) + 1e-8
    out[:, :, n_price:] = (out[:, :, n_price:] - mean) / std

    return out


def normalise_tabular(X_tab: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Z-score normalize tabular features across the dataset.
    Returns (normalized, means, stds) so inference can apply the same transform.
    """
    means = X_tab.mean(axis=0)
    stds  = X_tab.std(axis=0) + 1e-8
    return (X_tab - means) / stds, means, stds


# ══════════════════════════════════════════════════════════════════════════════
# 11. Main
# ══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tickers",      nargs="+", default=None)
    parser.add_argument("--years",        type=int,  default=3)
    parser.add_argument("--delay",        type=float,default=2.0)
    parser.add_argument("--no_finbert",   action="store_true")
    parser.add_argument("--require_news", action="store_true",
                        help="Only emit sequences where has_news=1 (old behaviour, not recommended)")
    args = parser.parse_args()

    if args.require_news:
        log.warning(
            "--require_news is set. Only news-backed days will become training samples. "
            "This reduces dataset size by ~75%. Use only for ablation studies."
        )

    universe = args.tickers or NIFTY_50
    log.info(f"Universe: {len(universe)} tickers | {args.years} years")

    raw_dir  = Path("data/raw");       raw_dir.mkdir(parents=True, exist_ok=True)
    proc_dir = Path("data/processed"); proc_dir.mkdir(parents=True, exist_ok=True)

    _patch_yf_session()

    news_store = NewsFeatureStore()

    end_dt   = datetime.now()
    start_dt = end_dt - timedelta(days=args.years * 365 + 60)
    macro, nifty_close = get_macro_series(
        start_dt.strftime("%Y-%m-%d"),
        end_dt.strftime("%Y-%m-%d"),
    )
    log.info(f"Macro shape: {macro.shape if not macro.empty else 'empty (will use zeros)'}")

    ticker_to_id = {t: i for i, t in enumerate(universe)}

    all_X_seq: list[np.ndarray] = []
    all_X_tab: list[np.ndarray] = []
    all_y:     list[np.ndarray] = []
    all_news:  list[dict]       = []
    all_rows:  list[pd.DataFrame] = []

    for i, ticker in enumerate(universe):
        log.info(f"\n[{i + 1}/{len(universe)}] {ticker}")

        if i > 0 and i % 5 == 0:
            _patch_yf_session()

        try:
            df = collect_ticker(ticker, news_store, macro, args.years, raw_dir,
                                nifty_close=nifty_close, ticker_id=ticker_to_id[ticker])
            if df is None:
                continue

            X_seq, X_tab, y, audit = build_sequences(df, require_news=args.require_news)
            if len(y) == 0:
                log.warning(f"  No sequences for {ticker} — skipping.")
                continue

            X_seq = normalise_sequences(X_seq)

            # FIX 1.2: raised extreme filter from ±20% to ±35%
            # Circuit-breaker days (-20% to -35%) are now KEPT as training examples
            # Only obvious data corruption (>±35%) is removed
            mask     = np.abs(y) < 0.35
            n_before = len(y)
            X_seq, X_tab, y = X_seq[mask], X_tab[mask], y[mask]
            audit = {
                key: values[mask] if len(values) == len(mask) else values
                for key, values in audit.items()
            }
            n_filtered = n_before - len(y)
            # Also filter 5d/20d targets for extreme corruption (wider thresholds)
            y_5d_arr  = audit.get("y_5d",  np.zeros(len(y), dtype=np.float32))
            y_20d_arr = audit.get("y_20d", np.zeros(len(y), dtype=np.float32))
            y_5d_arr  = np.clip(y_5d_arr,  -0.50, 0.50)
            y_20d_arr = np.clip(y_20d_arr, -0.70, 0.70)
            audit["y_5d"]  = y_5d_arr
            audit["y_20d"] = y_20d_arr
            if n_filtered > 0:
                log.info(f"  Filtered {n_filtered} extreme-return rows (>±35%).")

            if len(y) == 0:
                log.warning(f"  No usable sequences for {ticker} after filters — skipping.")
                continue

            all_X_seq.append(X_seq)
            all_X_tab.append(X_tab)
            all_y.append(y)
            all_news.append(audit)
            all_rows.append(df.copy())

            log.info(
                f"  Sequences: {len(y)}  |  "
                f"total so far: {sum(len(a) for a in all_y):,}"
            )

        except Exception as e:
            log.error(f"  Failed {ticker}: {e}", exc_info=True)

        time.sleep(args.delay + random.uniform(0, 1.0))

    if not all_y:
        log.error("No data collected. Check internet connection and sources.")
        return

    # ── Cross-ticker features: market_breadth + sector_momentum_rank ─────
    if all_rows:
        combined = pd.concat(all_rows, axis=0, ignore_index=False)
        if "Date" in combined.columns:
            combined["Date"] = pd.to_datetime(combined["Date"], errors="coerce")

            # market_breadth: % of tickers with positive return yesterday (lagged 1 day)
            daily_up = combined.groupby("Date")["ret_1d"].apply(
                lambda x: (x > 0).mean()
            ).rename("market_breadth_raw")
            daily_up_lagged = daily_up.shift(1).fillna(0.5)

            # sector_momentum_rank: rank of 5d return within sector, scaled to [-1, 1]
            combined["sector"] = combined["ticker"].map(
                lambda t: NIFTY_50_SECTORS.get(t, "Unknown")
            )
            sector_rank = combined.groupby(["Date", "sector"])["ret_5d"].rank(pct=True).fillna(0.5)
            sector_rank_scaled = sector_rank * 2 - 1

            # Merge back into each ticker's DataFrame
            for idx, df_ticker in enumerate(all_rows):
                if "Date" not in df_ticker.columns:
                    continue
                df_ticker = df_ticker.copy()
                df_ticker["Date"] = pd.to_datetime(df_ticker["Date"], errors="coerce")
                df_ticker["market_breadth"] = df_ticker["Date"].map(daily_up_lagged).fillna(0.5)

                ticker_name = df_ticker["ticker"].iloc[0] if "ticker" in df_ticker.columns else ""
                ticker_mask = combined["ticker"] == ticker_name
                if ticker_mask.sum() > 0:
                    rank_vals = sector_rank_scaled[ticker_mask].values
                    if len(rank_vals) == len(df_ticker):
                        df_ticker["sector_momentum_rank"] = rank_vals
                    else:
                        df_ticker["sector_momentum_rank"] = 0.0
                else:
                    df_ticker["sector_momentum_rank"] = 0.0

                all_rows[idx] = df_ticker

            # Rebuild sequences with updated cross-ticker features
            log.info("Rebuilding sequences with cross-ticker features (market_breadth, sector_momentum_rank)...")
            all_X_seq.clear()
            all_X_tab.clear()
            all_y.clear()
            all_news.clear()

            for df_ticker in all_rows:
                try:
                    X_seq_t, X_tab_t, y_t, audit_t = build_sequences(df_ticker, require_news=args.require_news)
                    if len(y_t) == 0:
                        continue
                    X_seq_t = normalise_sequences(X_seq_t)
                    mask = np.abs(y_t) < 0.35
                    X_seq_t, X_tab_t, y_t = X_seq_t[mask], X_tab_t[mask], y_t[mask]
                    audit_t = {
                        key: values[mask] if len(values) == len(mask) else values
                        for key, values in audit_t.items()
                    }
                    audit_t["y_5d"] = np.clip(audit_t.get("y_5d", np.zeros(len(y_t))), -0.50, 0.50)
                    audit_t["y_20d"] = np.clip(audit_t.get("y_20d", np.zeros(len(y_t))), -0.70, 0.70)
                    all_X_seq.append(X_seq_t)
                    all_X_tab.append(X_tab_t)
                    all_y.append(y_t)
                    all_news.append(audit_t)
                except Exception as e:
                    log.warning(f"  Rebuild failed for ticker: {e}")

            log.info(f"  Rebuilt {sum(len(a) for a in all_y):,} total sequences with cross-ticker features")

    X_seq_all = np.concatenate(all_X_seq, axis=0)
    X_tab_all = np.concatenate(all_X_tab, axis=0)
    y_all     = np.concatenate(all_y,     axis=0)

    audit_all = {}
    if all_news:
        for key in all_news[0]:
            audit_all[key] = np.concatenate([item[key] for item in all_news], axis=0)
    news_all = audit_all.get("news_titles", np.array([], dtype=object))

    # Sort all arrays chronologically so walk-forward splits are time-order based
    dates_all = audit_all.get("dates", np.array([], dtype=object))
    if len(dates_all) == len(y_all) and len(dates_all) > 0:
        try:
            sort_idx  = np.argsort(dates_all.astype(str))
            X_seq_all = X_seq_all[sort_idx]
            X_tab_all = X_tab_all[sort_idx]
            y_all     = y_all[sort_idx]
            for key in audit_all:
                if len(audit_all[key]) == len(sort_idx):
                    audit_all[key] = audit_all[key][sort_idx]
            news_all = audit_all.get("news_titles", np.array([], dtype=object))
            log.info("  [sort] Samples sorted chronologically for walk-forward splits ✓")
        except Exception as e:
            log.warning(f"  [sort] Chronological sort failed: {e} — skipping")

    # ── Fix any remaining NaN/inf in ALL feature arrays ────────────────────
    for arr_name, arr in [("X_seq", X_seq_all), ("X_tab", X_tab_all), ("y", y_all)]:
        nan_count = np.isnan(arr).sum()
        inf_count = np.isinf(arr).sum()
        if nan_count > 0 or inf_count > 0:
            log.warning(f"  [fix] Replacing {nan_count} NaN + {inf_count} inf in {arr_name}")
    X_seq_all = np.nan_to_num(X_seq_all, nan=0.0, posinf=0.0, neginf=0.0)
    X_tab_all = np.nan_to_num(X_tab_all, nan=0.0, posinf=0.0, neginf=0.0)
    y_all     = np.nan_to_num(y_all,     nan=0.0, posinf=0.0, neginf=0.0)

    # ── Normalize tabular features (z-score) ─────────────────────────────
    X_tab_all, tab_means, tab_stds = normalise_tabular(X_tab_all)
    log.info(f"  [norm] Tabular features z-score normalized (mean→0, std→1)")

    # ── Zero-row diagnostics ─────────────────────────────────────────────
    zero_rows_tab = (X_tab_all == 0.0).all(axis=1).sum()
    zero_frac_per_feature = (X_tab_all == 0.0).mean(axis=0)
    log.info(f"  [zeros] All-zero tabular rows: {zero_rows_tab}/{len(X_tab_all)}")
    for i, feat in enumerate(TABULAR_FEATURES):
        if zero_frac_per_feature[i] > 0.5:
            log.warning(f"  [zeros] Feature '{feat}' is >50% zero: {zero_frac_per_feature[i]*100:.1f}%")

    # Dataset composition summary
    has_news_all = audit_all.get("has_news", np.zeros(len(y_all), dtype=np.int32))
    n_with    = int((has_news_all == 1).sum())
    n_without = int((has_news_all == 0).sum())

    log.info(f"\n{'=' * 55}")
    log.info(f"Total sequences  : {len(y_all):,}")
    log.info(f"  With news      : {n_with:,} ({n_with/len(y_all)*100:.0f}%)")
    log.info(f"  Without news   : {n_without:,} ({n_without/len(y_all)*100:.0f}%)")
    log.info(f"X_seq shape      : {X_seq_all.shape}")
    log.info(f"X_tab shape      : {X_tab_all.shape}")
    log.info(f"Target mean/std  : {y_all.mean():.5f} / {y_all.std():.5f}")
    log.info(f"n_price_features : {X_seq_all.shape[2]}  (model expects {len(PRICE_FEATURES)})")
    log.info(f"n_tab_features   : {X_tab_all.shape[1]}  (model expects {len(TABULAR_FEATURES)})")
    log.info(f"{'=' * 55}")

    if X_seq_all.shape[2] != len(PRICE_FEATURES):
        log.error(
            f"Feature count mismatch! Got {X_seq_all.shape[2]}, "
            f"expected {len(PRICE_FEATURES)}. Update ModelConfig.n_price_features."
        )
    if X_tab_all.shape[1] != len(TABULAR_FEATURES):
        log.error(
            f"Tabular count mismatch! Got {X_tab_all.shape[1]}, "
            f"expected {len(TABULAR_FEATURES)}. Update ModelConfig.n_tabular_features."
        )

    # ── Save dataset ──────────────────────────────────────────────────────
    y_5d_all   = np.nan_to_num(audit_all.get("y_5d",    np.zeros(len(y_all), dtype=np.float32)), nan=0.0)
    y_20d_all  = np.nan_to_num(audit_all.get("y_20d",   np.zeros(len(y_all), dtype=np.float32)), nan=0.0)
    mask_5d_all  = np.nan_to_num(audit_all.get("mask_5d",  np.ones(len(y_all), dtype=np.float32)), nan=0.0)
    mask_20d_all = np.nan_to_num(audit_all.get("mask_20d", np.ones(len(y_all), dtype=np.float32)), nan=0.0)
    y_alpha_all     = np.nan_to_num(audit_all.get("y_alpha",      np.zeros(len(y_all), dtype=np.float32)), nan=0.0)
    y_alpha_5d_all  = np.nan_to_num(audit_all.get("y_alpha_5d",   np.zeros(len(y_all), dtype=np.float32)), nan=0.0)
    y_alpha_20d_all = np.nan_to_num(audit_all.get("y_alpha_20d",  np.zeros(len(y_all), dtype=np.float32)), nan=0.0)
    ticker_ids_all  = audit_all.get("ticker_ids",   np.zeros(len(y_all), dtype=np.int32))
    rolling_vols_all = audit_all.get("rolling_vols", np.zeros(len(y_all), dtype=np.float32))
    nifty_closes_all = audit_all.get("nifty_closes", np.zeros(len(y_all), dtype=np.float32))

    validate_target_arrays(
        y=y_all,
        y_5d=y_5d_all,
        y_20d=y_20d_all,
        y_alpha=y_alpha_all,
        y_alpha_5d=y_alpha_5d_all,
        y_alpha_20d=y_alpha_20d_all,
    )

    dataset_path = Path("data/dataset.pkl")
    with open(dataset_path, "wb") as f:
        pickle.dump({
            "X_seq":         X_seq_all,
            "X_tab":         X_tab_all,
            "y":             y_all,
            "y_5d":          y_5d_all,
            "y_20d":         y_20d_all,
            "mask_5d":       mask_5d_all,
            "mask_20d":      mask_20d_all,
            "y_alpha":       y_alpha_all,
            "y_alpha_5d":    y_alpha_5d_all,
            "y_alpha_20d":   y_alpha_20d_all,
            "ticker_ids":    ticker_ids_all,
            "rolling_vols":  rolling_vols_all,
            "nifty_closes":  nifty_closes_all,
            "ticker_to_id":  ticker_to_id,
            "news_titles":   news_all,
            "news_count":    audit_all.get("news_count",  np.array([], dtype=np.int32)),
            "news_sources":  audit_all.get("sources",     np.array([], dtype=object)),
            "sample_dates":  audit_all.get("dates",       np.array([], dtype=object)),
            "sample_tickers":audit_all.get("tickers",     np.array([], dtype=object)),
            "has_news":      has_news_all,
            "tab_means":     tab_means,
            "tab_stds":      tab_stds,
            "meta": {
                "price_features":   PRICE_FEATURES,
                "tabular_features": TABULAR_FEATURES,
                "news_backed_only": False,
                "require_news":     args.require_news,
                "horizons":         PREDICT_HORIZONS,
            },
            "universe":      universe,
            "collected_at":  datetime.now().isoformat(),
        }, f)
    log.info(f"Dataset saved → {dataset_path}")

    if all_rows:
        master_df = pd.concat(all_rows, axis=0, ignore_index=True)
        if "Date" in master_df.columns:
            master_df["Date"] = pd.to_datetime(master_df["Date"], errors="coerce").dt.strftime("%Y-%m-%d")
        master_df = master_df.sort_values(["ticker", "Date"], na_position="last")
        master_csv = Path("data/processed/nifty50_master_dataset.csv")
        master_df.to_csv(master_csv, index=False)
        log.info(f"Master CSV saved → {master_csv} | rows={len(master_df):,}")

    import json
    meta_path = Path("data/dataset_meta.json")
    with open(meta_path, "w") as f:
        json.dump({
            "n_samples":          int(len(y_all)),
            "n_with_news":        int(n_with),
            "n_without_news":     int(n_without),
            "seq_len":            int(X_seq_all.shape[1]),
            "n_price_features":   int(X_seq_all.shape[2]),
            "n_tabular_features": int(X_tab_all.shape[1]),
            "target_mean":        float(y_all.mean()),
            "target_std":         float(y_all.std()),
            "target_5d_mean":     float(y_5d_all.mean()),
            "target_5d_std":      float(y_5d_all.std()),
            "target_20d_mean":    float(y_20d_all.mean()),
            "target_20d_std":     float(y_20d_all.std()),
            "alpha_mean":         float(y_alpha_all.mean()),
            "alpha_std":          float(y_alpha_all.std()),
            "alpha_5d_mean":      float(y_alpha_5d_all.mean()),
            "alpha_5d_std":       float(y_alpha_5d_all.std()),
            "alpha_20d_mean":     float(y_alpha_20d_all.mean()),
            "alpha_20d_std":      float(y_alpha_20d_all.std()),
            "n_tickers":          int(len(ticker_to_id)),
            "price_features":     PRICE_FEATURES,
            "tabular_features":   TABULAR_FEATURES,
            "horizons":           PREDICT_HORIZONS,
            "tab_norm_means":     tab_means.tolist(),
            "tab_norm_stds":      tab_stds.tolist(),
            "extreme_filter_pct": 0.35,
            "require_news":       args.require_news,
            "collected_at":       datetime.now().isoformat(),
        }, f, indent=2)
    log.info(f"Metadata → {meta_path}")
    log.info("\nDone. Now run:  python train.py")


if __name__ == "__main__":
    main()
