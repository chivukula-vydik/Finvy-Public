import math
from datetime import date as _date
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import requests as req_lib
import yfinance as yf

from api.config import AI_ENGINE_URL, GEMINI_API_KEY
from api.db import Stock
from api.integrations import (
    RAG_AVAILABLE,
    cache_bm25,
    chunk_articles,
    ingest_ticker,
    upsert_documents,
)

# ═══════════════════════════════════════════════════════════════════════════════
#  HORIZON RESOLVER
# ═══════════════════════════════════════════════════════════════════════════════

_STYLE_TO_HORIZON: dict[str, str] = {
    "Intraday":   "1d",
    "Options":    "1d",
    "Swing":      "5d",
    "Positional": "5d",
    "Long-term":  "5d",
}
_HORIZON_LABEL: dict[str, str] = {
    "1d":  "EOD",
    "5d":  "1 Week",
}
_HORIZON_ORDER   = ["1d", "5d"]
_DEFAULT_HORIZON = "1d"


def resolve_horizons(style: list[str]) -> list[str]:
    return _HORIZON_ORDER


# ═══════════════════════════════════════════════════════════════════════════════
#  MARKET HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def get_live_price(ticker: str, fallback: float) -> float:
    try:
        fi = yf.Ticker(ticker).fast_info
        if hasattr(fi, 'last_price') and fi.last_price:
            return round(float(fi.last_price), 2)
    except Exception:
        pass
    try:
        hist = yf.Ticker(ticker).history(period="2d", interval="1d")
        if not hist.empty:
            return round(float(hist['Close'].iloc[-1]), 2)
    except Exception:
        pass
    return fallback


def get_prev_close(ticker: str):
    try:
        hist  = yf.Ticker(ticker).history(period="5d", interval="1d")
        if hist.empty:
            return None
        today     = _date.today()
        completed = hist[hist.index.date < today]
        if completed.empty:
            completed = hist
        return round(float(completed['Close'].iloc[-1]), 2)
    except Exception:
        return None


def get_history(ticker: str):
    try:
        hist = yf.Ticker(ticker).history(period="1mo", interval="1d")
        if hist.empty:
            return []
        return [{"date": idx.strftime('%d %b'), "price": round(row['Close'], 2)}
                for idx, row in hist.iterrows()]
    except Exception:
        return []


def get_comparison_data(ticker: str):
    try:
        end   = datetime.now(timezone.utc)
        start = end - timedelta(days=30)
        sh = yf.Ticker(ticker).history(start=start, end=end, interval="1d")
        nh = yf.Ticker("^NSEI").history(start=start, end=end, interval="1d")
        if sh.empty or nh.empty:
            return []
        sp = ((sh['Close'] / sh['Close'].iloc[0]) - 1) * 100
        mp = ((nh['Close'] / nh['Close'].iloc[0]) - 1) * 100
        combined = pd.DataFrame({'stockVal': sp, 'marketVal': mp}).dropna()
        return [{"date": d.strftime('%d %b'), "stockVal": round(r['stockVal'], 2),
                 "marketVal": round(r['marketVal'], 2)} for d, r in combined.iterrows()]
    except Exception:
        return []


def fetch_live_index(sym: str, name: str):
    try:
        hist = yf.Ticker(sym).history(period="1d", interval="5m")
        if hist.empty:
            hist = yf.Ticker(sym).history(period="5d", interval="60m")
        if not hist.empty:
            cur = round(hist['Close'].iloc[-1], 2)
            op  = round(hist['Open'].iloc[0], 2)
            chg = round(((cur - op) / op) * 100, 2)
            return {"name": name, "value": cur, "change": f"{'+' if chg >= 0 else ''}{chg}%",
                    "data": [round(x, 2) for x in hist['Close'].tolist()[-10:]]}
    except Exception:
        pass
    return {"name": name, "value": 0, "change": "0.00%", "data": []}


def compute_buy_sell_pressure(ticker: str) -> dict:
    fallback = {"buy_pct": 50.0, "sell_pct": 50.0, "signal": "balanced",
                "vwap": None, "current_price": None, "components": None, "method": "fallback"}
    try:
        t     = yf.Ticker(ticker)
        intra = t.history(period="1d", interval="5m")
        if intra.empty:
            intra = t.history(period="5d", interval="5m").tail(78)
        if intra.empty or len(intra) < 3:
            return fallback
        close, open_, high, low, volume = (
            intra["Close"], intra["Open"], intra["High"], intra["Low"], intra["Volume"]
        )
        total_vol = float(volume.sum())
        s1 = (
            (float(volume[close > open_].sum()) + float(volume[close == open_].sum()) * 0.5)
            / total_vol * 100.0
        ) if total_vol > 0 else 50.0
        typical = (high + low + close) / 3.0
        vwap    = (typical * volume).cumsum() / volume.cumsum().replace(0, 1e-9)
        cur, cv = float(close.iloc[-1]), float(vwap.iloc[-1])
        s2 = max(10.0, min(90.0, 50.0 + (cur - cv) / cv * 1250.0)) if cv > 0 else 50.0
        dhi, dlo = float(high.max()), float(low.min())
        s3 = (cur - dlo) / (dhi - dlo) * 100.0 if dhi > dlo else 50.0
        buy_pct = round(max(10.0, min(90.0, s1 * .50 + s2 * .30 + s3 * .20)), 1)
        return {
            "buy_pct": buy_pct, "sell_pct": round(100.0 - buy_pct, 1),
            "signal": "buy_dominance" if buy_pct > 58 else "sell_dominance" if buy_pct < 42 else "balanced",
            "vwap": round(cv, 2), "current_price": round(cur, 2),
            "components": {
                "candle_direction_pct": round(s1, 1),
                "vwap_signal":          round(s2, 1),
                "range_position_pct":   round(s3, 1),
            },
            "method": "vwap+candle+range",
        }
    except Exception:
        return fallback


def compute_risk_metrics(ticker: str) -> dict:
    result = {"beta": 0.0, "rsi": 50.0, "sharpe_proxy": 0.0,
              "ai_confidence": 0.0, "volume_buy_pct": None,
              "sentiment_strength": 0.0, "rsi_conviction": 0.0,
              "prediction_certainty": 0.0, "volume_pressure": 0.0}
    try:
        end = datetime.now(timezone.utc)
        sh  = yf.Ticker(ticker).history(
            start=end - timedelta(days=90), end=end, interval="1d", auto_adjust=True
        )
        nh  = yf.Ticker("^NSEI").history(
            start=end - timedelta(days=90), end=end, interval="1d", auto_adjust=True
        )
        if sh.empty or len(sh) < 20:
            return result
        close = sh['Close']
        ret_s = close.pct_change().dropna()
        if not nh.empty:
            aligned = pd.concat([ret_s, nh['Close'].pct_change().dropna()], axis=1).dropna()
            if len(aligned) > 10:
                aligned.columns = ['s', 'm']
                cov = np.cov(aligned['s'], aligned['m'])
                result["beta"] = round(float(cov[0, 1] / (cov[1, 1] + 1e-12)), 3)

        delta = close.diff()
        rs    = (
            delta.clip(lower=0).rolling(14).mean()
            / (-delta.clip(upper=0)).rolling(14).mean().replace(0, 1e-9)
        )
        rsi = 100 - (100 / (1 + rs))
        if not rsi.empty and not np.isnan(rsi.iloc[-1]):
            result["rsi"] = round(float(rsi.iloc[-1]), 2)

        r21 = ret_s.iloc[-21:]
        if len(r21) > 5:
            result["sharpe_proxy"] = round(
                float(r21.mean() / (r21.std() + 1e-9)) * (252 ** .5), 3
            )

        buy_vol_raw = float((sh['Close'].iloc[-20:] > sh['Open'].iloc[-20:]).sum() / 20) * 100
        result["volume_buy_pct"] = round(buy_vol_raw, 1)

        # Composite AI Confidence (4 signals, each 0-1)
        pred_return = r21.mean() * 5 if len(r21) > 5 else 0.0
        prediction_certainty = max(0.0, min(1.0, 1.0 - abs(float(pred_return)) * 10))

        sentiment_strength = 0.0  # updated when RAG sentiment is available

        rsi_val = result["rsi"]
        rsi_conviction = min(abs(rsi_val - 50) / 30.0, 1.0)

        avg_buy_vol = 50.0
        volume_pressure = min(buy_vol_raw / (avg_buy_vol * 1.5), 1.0)

        result["prediction_certainty"] = round(prediction_certainty, 3)
        result["sentiment_strength"] = round(sentiment_strength, 3)
        result["rsi_conviction"] = round(rsi_conviction, 3)
        result["volume_pressure"] = round(volume_pressure, 3)

        composite = (0.30 * prediction_certainty
                     + 0.25 * sentiment_strength
                     + 0.25 * rsi_conviction
                     + 0.20 * volume_pressure) * 100
        result["ai_confidence"] = round(composite, 1)

    except Exception:
        pass
    return result


def _run_ingestion(ticker: str, risk: dict):
    if not RAG_AVAILABLE:
        return
    try:
        articles = ingest_ticker(ticker)
        documents = chunk_articles(articles, ticker, risk=risk)
        if not documents:
            return
        upsert_documents(documents, ticker)
        cache_bm25(ticker, documents)
    except Exception as e:
        print(f"[RAG] Ingestion failed for {ticker}: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
#  MULTI-HORIZON PREDICTION HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _derive_horizon_predictions(stock: Stock, current_price: float) -> dict:
    """Build horizon predictions (1d + 5d/1-week) from stored model outputs.
    Falls back to sqrt-time scaling only if 5d was not stored.
    If no LSTM analysis has been run, returns sentiment-based estimates.
    """
    if stock.lstm_prediction_level3 is None:
        ret_1d  = round((stock.sentiment_score or 0.0) * 5.0, 3)
        unc_1d  = 2.2
        p1      = round(current_price * (1 + ret_1d / 100), 2)
        out = {
            "1d": {
                "price":           p1,
                "return_pct":      ret_1d,
                "upper":           round(p1 * (1 + unc_1d / 100), 2),
                "lower":           round(p1 * (1 - unc_1d / 100), 2),
                "signal":          "bullish" if ret_1d > 0.2 else "bearish" if ret_1d < -0.2 else "neutral",
                "uncertainty_pct": unc_1d,
            }
        }
        ret_h = round(ret_1d * 5, 3)
        unc_h = round(unc_1d * (5 ** 0.5), 2)
        ph    = round(current_price * (1 + ret_h / 100), 2)
        band  = unc_h / 100
        out["5d"] = {
            "price":           ph,
            "return_pct":      ret_h,
            "upper":           round(ph * (1 + band), 2),
            "lower":           round(ph * (1 - band), 2),
            "signal":          "bullish" if ret_h > 0.2 else "bearish" if ret_h < -0.2 else "neutral",
            "uncertainty_pct": unc_h,
        }
        return out

    ret_1d = stock.prediction_return_pct or 0.0
    unc_1d = stock.uncertainty_pct       or 2.2

    out = {
        "1d": {
            "price":           stock.lstm_prediction_level3,
            "return_pct":      ret_1d,
            "upper":           stock.prediction_upper,
            "lower":           stock.prediction_lower,
            "signal":          stock.prediction_signal,
            "uncertainty_pct": unc_1d,
        }
    }

    if stock.pred_price_5d is not None:
        out["5d"] = {
            "price":           stock.pred_price_5d,
            "return_pct":      stock.pred_return_5d,
            "upper":           stock.pred_upper_5d,
            "lower":           stock.pred_lower_5d,
            "signal":          stock.pred_signal_5d,
            "uncertainty_pct": stock.uncertainty_5d,
        }
    else:
        ret_h   = round(ret_1d * 5, 3)
        unc_h   = round(unc_1d * (5 ** 0.5), 2)
        price_h = round(current_price * (1 + ret_h / 100), 2)
        band    = unc_h / 100
        out["5d"] = {
            "price":           price_h,
            "return_pct":      ret_h,
            "upper":           round(price_h * (1 + band), 2),
            "lower":           round(price_h * (1 - band), 2),
            "signal":          "bullish" if ret_h > 0.2 else "bearish" if ret_h < -0.2 else "neutral",
            "uncertainty_pct": unc_h,
        }
    return out


# ═══════════════════════════════════════════════════════════════════════════════
#  INSIDER PREDICTION HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _score_text_with_finbert(text: str) -> tuple[float, str, float, str]:
    import json as _j
    import re as _re

    _GEMINI_PROMPT = (
        "You are a financial sentiment analyser for Indian stock markets.\n"
        "Analyse the sentiment of the user text below and return ONLY a JSON object "
        "(no markdown, no explanation) with exactly these three keys:\n"
        '  "label": one of "Positive", "Negative", or "Neutral"\n'
        '  "score": float -1.0 (very negative) to 1.0 (very positive)\n'
        '  "confidence": float 0.0 to 1.0\n\n'
        "Examples:\n"
        '  "TCS bought OpenAI" → {"label":"Positive","score":0.75,"confidence":0.9}\n'
        '  "company posted heavy losses" → {"label":"Negative","score":-0.8,"confidence":0.92}\n'
        '  "quarterly results announced" → {"label":"Neutral","score":0.0,"confidence":0.7}\n\n'
        f"Text: {text[:1000]}\n\nJSON:"
    )

    def _parse_gemini_reply(raw: str) -> tuple[float, str, float] | None:
        # strip markdown fences
        clean = raw.strip("` \n")
        if clean.lower().startswith("json"):
            clean = clean[4:].strip()
        # try direct parse, then regex extraction
        for attempt in (clean, None):
            try:
                d = _j.loads(attempt) if attempt else None
                if d is None:
                    m = _re.search(r'\{[^{}]*"label"[^{}]*\}', raw, _re.DOTALL)
                    if not m:
                        return None
                    d = _j.loads(m.group())
                label = str(d.get("label", "Neutral")).strip().capitalize()
                if label not in ("Positive", "Negative", "Neutral"):
                    label = "Neutral"
                score = max(-1.0, min(1.0, float(d.get("score", 0.0))))
                conf  = max(0.0,  min(1.0, float(d.get("confidence", 0.75))))
                return score, label, conf
            except Exception:
                continue
        return None

    # ── Gemini: try each model independently, never let one failure kill rest ──
    if GEMINI_API_KEY:
        for _model in ("gemini-2.5-flash",):
            try:
                res = req_lib.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{_model}:generateContent?key={GEMINI_API_KEY}",
                    json={"contents": [{"parts": [{"text": _GEMINI_PROMPT}]}]},
                    timeout=15,
                )
                if res.status_code == 429:
                    print(f"[InsiderPred] {_model} quota exhausted, trying next")
                    continue
                if res.status_code != 200:
                    print(f"[InsiderPred] {_model} HTTP {res.status_code}, trying next")
                    continue

                parts = res.json()["candidates"][0]["content"]["parts"]
                # skip thinking tokens (Gemini 2.5 Flash emits thought=True parts)
                text_parts = [p["text"] for p in parts if not p.get("thought", False)]
                reply = (text_parts[-1] if text_parts else parts[-1]["text"]).strip()

                result = _parse_gemini_reply(reply)
                if result:
                    print(f"[InsiderPred] {_model} → {result[1]} ({result[0]:+.3f}, conf={result[2]:.2f})")
                    return result[0], result[1], result[2], _model
                print(f"[InsiderPred] {_model} unparseable reply: {reply[:120]}, trying next")
            except Exception as e:
                print(f"[InsiderPred] {_model} exception: {e}, trying next")

    # ── Keyword heuristic: absolute last resort ───────────────────────────────
    print("[InsiderPred] All Gemini models failed — using keyword heuristic")
    text_lower = text.lower()
    positive_kw = [
        "won", "win", "profit", "growth", "deal", "contract", "buyback",
        "dividend", "upgrade", "strong", "beat", "record", "expansion",
        "partnership", "acquisition", "acquired", "acquire", "acquiring",
        "bought", "buy", "purchase", "purchased", "merger", "merged",
        "takeover", "order", "approval", "launch", "outperform", "guidance",
        "positive", "bullish", "rally", "revenue", "surge", "boom",
        "recover", "rebound", "breakthrough", "milestone", "invest",
        "increase", "gain", "rise", "jump", "high", "best", "success",
        "award", "innovative", "diversify", "turnaround", "robust",
        "momentum", "capex", "ipo", "listing", "bonus", "split",
        "allotment", "promoter buying", "stake increase",
        "good", "great", "excellent", "better", "improve", "improved",
    ]
    negative_kw = [
        "loss", "sell", "fraud", "probe", "downgrade", "miss", "weak",
        "debt", "default", "penalty", "resigned", "cut", "layoff",
        "decline", "lawsuit", "investigation", "bearish", "fall",
        "reduce", "exit", "negative", "warning", "risk",
        "corruption", "corrupt", "scam", "scandal", "bribe", "bribery",
        "allegation", "accused", "arrest", "raid", "seize", "seized",
        "cbi", "ed probe", "enforcement", "money laundering", "blacklist",
        "ban", "suspend", "suspended", "revoke", "cancelled", "cancel",
        "fine", "write-off", "writeoff", "impairment", "npa",
        "bankruptcy", "insolvency", "liquidat", "winding up",
        "bad debt", "non-performing", "overdue", "delayed", "delay",
        "miss target", "profit warning", "revenue miss", "guidance cut",
        "promoter selling", "promoter sold", "stake sale", "pledged",
        "margin call", "short selling", "overvalued", "bubble",
        "poor", "disappoint", "disappointing", "worst", "low", "drop",
        "slump", "crash", "tank", "plunge", "trouble", "crisis",
        "controversy", "disputed", "questioned", "concern",
    ]
    pos = sum(1 for w in positive_kw if w in text_lower)
    neg = sum(1 for w in negative_kw if w in text_lower)
    if pos > neg:
        return min(1.0, 0.3 + pos * 0.12), "Positive", 0.55, "keyword-heuristic"
    if neg > pos:
        return max(-1.0, -0.3 - neg * 0.12), "Negative", 0.55, "keyword-heuristic"
    return 0.0, "Neutral", 0.45, "keyword-heuristic"


def _run_model_prediction(
    ticker: str,
    news_text: str,
    current_price: float,
    user_sentiment: float,
    user_weight: float,
    finbert_confidence: float,
) -> tuple[dict[str, dict], bool]:
    """Returns (predictions, used_model). Tries the trained model in the AI
    engine (live features + user news); falls back to a closed-form estimate."""
    try:
        res = req_lib.post(
            f"{AI_ENGINE_URL}/api/insider-predict",
            json={"ticker": ticker, "news_text": news_text, "user_weight": user_weight},
            timeout=90,
        )
        if res.ok:
            result = res.json()
            out = {}
            horizon_labels = {"1d": "EOD", "5d": "1 Week"}
            for h_label, h_data in result.items():
                h_key = h_label
                if h_key not in horizon_labels:
                    continue
                base  = h_data["base_case"]
                worst = h_data["worst_case"]
                best  = h_data["best_case"]
                decay = h_data.get("horizon_decay_factor", 1.0)
                w_app = h_data.get("user_weight_applied", round(user_weight * decay * 100, 1))
                out[h_key] = {
                    "label":          horizon_labels.get(h_key, h_key),
                    "price":          base["price"],
                    "return_pct":     base["return_pct"],
                    "upper":          best["price"],
                    "lower":          worst["price"],
                    "signal":         h_data["signal"],
                    "decay_factor":   round(decay, 3),
                    "weight_applied": w_app,
                }
            if out:
                return out, True
        print(f"[InsiderPred] AI engine returned {res.status_code}, using math fallback")
    except Exception as e:
        print(f"[InsiderPred] Model inference failed, using math fallback: {e}")

    lambda_decay   = 0.05
    horizon_days   = {"1d": 1, "5d": 5}
    horizon_labels = {"1d": "EOD", "5d": "1 Week"}
    out = {}
    for h_key, h_days in horizon_days.items():
        decay      = math.exp(-lambda_decay * h_days)
        raw_adj    = user_sentiment * user_weight * decay
        capped_adj = max(-0.40, min(0.40, raw_adj))
        pred_price = round(current_price * (1 + capped_adj), 2)
        return_pct = round(capped_adj * 100, 3)
        band       = 0.015 + (1 - finbert_confidence) * 0.01
        upper      = round(pred_price * (1 + band), 2)
        lower      = round(pred_price * (1 - band), 2)
        signal     = (
            "bullish" if capped_adj > 0.002
            else "bearish" if capped_adj < -0.002
            else "neutral"
        )
        out[h_key] = {
            "label":          horizon_labels[h_key],
            "price":          pred_price,
            "return_pct":     return_pct,
            "upper":          upper,
            "lower":          lower,
            "signal":         signal,
            "decay_factor":   round(decay, 3),
            "weight_applied": round(user_weight * decay * 100, 1),
        }
    return out, False
