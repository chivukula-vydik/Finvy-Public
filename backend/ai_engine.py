"""
ai_engine.py  —  Finvy AI Engine (Flask, port 5000)
==============================================
Data source audit & fixes:
  - Market indices  → yfinance only (no scraping, always live, bot-safe)
  - NSE PE / MCap   → NSE unofficial JSON API with full browser-cookie session
                       + random UA rotation + retry logic  (bot-safe for GCP)
  - CPI inflation   → 3-source waterfall: RBI DBIE JSON → MoSPI text scrape
                       → inflation.eu scrape → hardcoded fallback
  - News headlines  → yfinance (no scraping, no bot risk)
  - FinBERT scoring → local model, no network risk
  - Gemini summary  → Vertex AI SDK, no scraping
  - LSTM prediction → finvy_final.pt via inference.py
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import torch
import torch.nn.functional as F
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import yfinance as yf
from datetime import datetime, timezone, timedelta
import pandas as pd
import requests
from bs4 import BeautifulSoup
import os
import re
import json
import time
import random

app = Flask(__name__)
CORS(app, resources={
    r"/api/*": {
        "origins": ["*"],
        "methods": ["POST", "GET", "OPTIONS"],
        "allow_headers": ["Content-Type"]
    }
})

# ── Bot-safe browser UA pool ──────────────────────────────────────────────────
_UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36 Edg/123.0.0.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

def _rand_ua():
    return random.choice(_UA_POOL)


# ── Lazy-load inference bridge ────────────────────────────────────────────────
import sys as _sys
import os as _os
_MODEL_DIR = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "FINVY MODEL 2.0 - Copy")
if _MODEL_DIR not in _sys.path:
    _sys.path.insert(0, _MODEL_DIR)

_finvy = None

def _get_finvy():
    global _finvy
    if _finvy is None:
        try:
            from Inference import FinvyInference
            _finvy = FinvyInference(
                model_path=_os.path.join(_MODEL_DIR, "models", "finvy_final.pt")
            )
            print("[LSTM] Inference bridge loaded.")
        except Exception as e:
            print(f"[LSTM] Failed to load inference bridge: {e}")
    return _finvy


class StockBrain:
    def __init__(self):
        print("Initializing AI Engine (FinBERT)...")
        try:
            self.device    = torch.device("cpu")
            self.tokenizer = AutoTokenizer.from_pretrained("ProsusAI/finbert")
            self.model     = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert")
            self.model.to(self.device)
            self.ai_ready  = True
            print("AI Model Loaded.")
        except Exception as e:
            print(f"AI Model Failed: {e}")
            self.ai_ready = False

    # ══════════════════════════════════════════════════════════════════════════
    # 1. MARKET INDICES
    # ══════════════════════════════════════════════════════════════════════════
    def fetch_live_index(self, yf_symbol: str, display_name: str) -> dict:
        empty = {"name": display_name, "value": 0, "change": "0.00%", "data": []}
        try:
            t  = yf.Ticker(yf_symbol)
            fi = t.fast_info

            current = round(float(fi.last_price), 2)

            try:
                open_p = round(float(fi.open), 2)
            except Exception:
                open_p = None

            hist = t.history(period="1d", interval="5m")
            if hist.empty:
                hist = t.history(period="5d", interval="60m")

            if open_p is None and not hist.empty:
                open_p = round(float(hist["Open"].iloc[0]), 2)

            change_pct = round(((current - open_p) / open_p) * 100, 2) if open_p else 0.0
            sign       = "+" if change_pct >= 0 else ""
            sparkline  = [round(x, 2) for x in hist["Close"].tolist()[-20:]] if not hist.empty else []

            return {
                "name":   display_name,
                "value":  current,
                "change": f"{sign}{change_pct}%",
                "data":   sparkline,
            }
        except Exception as e:
            print(f"[INDEX] {display_name} ({yf_symbol}) failed: {e}")
            return empty

    def get_market_status(self) -> list:
        return [
            self.fetch_live_index("^NSEI",    "NIFTY 50"),
            self.fetch_live_index("^BSESN",   "SENSEX"),
            self.fetch_live_index("^NSEBANK", "BANK NIFTY"),
        ]

    # ══════════════════════════════════════════════════════════════════════════
    # 2. CPI INFLATION
    # ══════════════════════════════════════════════════════════════════════════
    def get_live_inflation_rate(self) -> float:

        for api_url in [
            "https://dbie.rbi.org.in/api/v1/publicdata/series/series_id/WPI_CPI_GCPI/period/M/datatype/JSON",
            "https://dbie.rbi.org.in/api/v1/publications/series/CPIINF/",
        ]:
            try:
                r = requests.get(api_url,
                                 headers={"User-Agent": _rand_ua(), "Accept": "application/json"},
                                 timeout=10)
                if r.status_code == 200:
                    payload = r.json()
                    records = (payload.get("data", {}).get("records") or
                               payload.get("records") or
                               payload.get("dataSet") or [])
                    if records:
                        latest = records[-1]
                        raw = (latest.get("value") or latest.get("val") or
                               latest.get("OBS_VALUE") or latest.get("data_value"))
                        if raw is not None:
                            val = float(str(raw).replace(",", ""))
                            if 0 < val < 30:
                                print(f"[CPI] RBI DBIE: {val}%")
                                return val
            except Exception as e:
                print(f"[CPI] RBI DBIE failed: {e}")

        try:
            r = requests.get(
                "https://mospi.gov.in/consumer-price-index",
                headers={
                    "User-Agent":      _rand_ua(),
                    "Accept-Language": "en-IN,en;q=0.9",
                    "Referer":         "https://www.google.com/",
                },
                timeout=10
            )
            if r.status_code == 200:
                text = BeautifulSoup(r.text, "html.parser").get_text(" ", strip=True)
                for pattern in [
                    r'(?:CPI|CPI-C|Combined)[^\d]{0,50}(\d{1,2}\.\d{1,2})\s*%',
                    r'(\d{1,2}\.\d{1,2})\s*%\s*(?:CPI|inflation)',
                    r'(?:inflation|Inflation)\s+(?:rate|Rate)[^\d]{0,30}(\d{1,2}\.\d{1,2})',
                ]:
                    m = re.search(pattern, text)
                    if m:
                        val = float(m.group(1))
                        if 0 < val < 30:
                            print(f"[CPI] MoSPI: {val}%")
                            return val
        except Exception as e:
            print(f"[CPI] MoSPI failed: {e}")

        try:
            r = requests.get(
                "https://www.inflation.eu/en/inflation-rates/india/historic-inflation/cpi-inflation-india.aspx",
                headers={"User-Agent": _rand_ua(), "Referer": "https://www.google.com/"},
                timeout=10
            )
            if r.status_code == 200:
                soup = BeautifulSoup(r.text, "html.parser")
                for td in soup.find_all("td"):
                    txt = td.get_text(strip=True).replace(",", ".")
                    if txt.endswith("%"):
                        try:
                            val = float(txt.replace("%", ""))
                            if 0 < val < 30:
                                print(f"[CPI] inflation.eu: {val}%")
                                return val
                        except ValueError:
                            continue
        except Exception as e:
            print(f"[CPI] inflation.eu failed: {e}")

        FALLBACK = 3.61
        print(f"[CPI] Hardcoded fallback: {FALLBACK}%")
        return FALLBACK

    # ══════════════════════════════════════════════════════════════════════════
    # 3. NSE PE + MARKET CAP
    # ══════════════════════════════════════════════════════════════════════════
    def get_nse_fundamentals(self, symbol: str) -> dict:
        result = {"pe_ratio": None, "market_cap_fmt": "N/A", "market_cap_raw": None}
        sym = symbol.upper()

        for attempt in range(2):
            try:
                ua = _rand_ua()
                session = requests.Session()

                session.get("https://www.nseindia.com", headers={
                    "User-Agent":      ua,
                    "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-IN,en-GB;q=0.9,en;q=0.8",
                    "Accept-Encoding": "gzip, deflate, br",
                    "Connection":      "keep-alive",
                }, timeout=10)
                time.sleep(random.uniform(1.2, 2.0))

                session.get(
                    f"https://www.nseindia.com/get-quotes/equity?symbol={sym}",
                    headers={
                        "User-Agent":      ua,
                        "Accept":          "text/html,application/xhtml+xml,*/*;q=0.8",
                        "Accept-Language": "en-IN,en-GB;q=0.9,en;q=0.8",
                        "Referer":         "https://www.nseindia.com",
                        "Connection":      "keep-alive",
                    },
                    timeout=10
                )
                time.sleep(random.uniform(0.6, 1.2))

                resp = session.get(
                    f"https://www.nseindia.com/api/quote-equity?symbol={sym}",
                    headers={
                        "User-Agent":       ua,
                        "Accept":           "application/json, text/plain, */*",
                        "Accept-Language":  "en-IN,en-GB;q=0.9,en;q=0.8",
                        "Referer":          f"https://www.nseindia.com/get-quotes/equity?symbol={sym}",
                        "X-Requested-With": "XMLHttpRequest",
                        "Connection":       "keep-alive",
                    },
                    timeout=10
                )

                if resp.status_code != 200:
                    print(f"[NSE] attempt {attempt+1}: HTTP {resp.status_code} for {sym}")
                    time.sleep(2)
                    continue

                data = resp.json()

                pe_raw = (
                    data.get("metadata",     {}).get("pdSymbolPe") or
                    data.get("securityInfo", {}).get("symbolPe")   or
                    data.get("industryInfo", {}).get("pe")
                )
                if pe_raw:
                    try:
                        result["pe_ratio"] = round(float(str(pe_raw).replace(",", "")), 2)
                    except ValueError:
                        pass

                mcap_raw = (
                    data.get("metadata", {}).get("marketCap") or
                    data.get("priceInfo", {}).get("marketCap")
                )
                if mcap_raw:
                    try:
                        val = float(str(mcap_raw).replace(",", ""))
                        result["market_cap_raw"] = val
                        result["market_cap_fmt"] = self.format_market_cap_inr(val)
                    except ValueError:
                        pass

                print(f"[NSE] {sym}: PE={result['pe_ratio']}, MCap={result['market_cap_fmt']}")
                return result

            except Exception as e:
                print(f"[NSE] attempt {attempt+1} exception for {sym}: {e}")
                time.sleep(2)

        print(f"[NSE] all attempts failed for {sym} — falling back to yfinance")
        return result

    # ══════════════════════════════════════════════════════════════════════════
    # 4. FORMATTERS
    # ══════════════════════════════════════════════════════════════════════════
    def format_market_cap(self, num) -> str:
        if not num: return "N/A"
        if num >= 1e12: return f"${num / 1e12:.2f}T"
        if num >= 1e9:  return f"${num / 1e9:.2f}B"
        if num >= 1e6:  return f"${num / 1e6:.2f}M"
        return str(num)

    def format_market_cap_inr(self, crore_val) -> str:
        if not crore_val: return "N/A"
        if crore_val >= 1_00_000: return f"₹{crore_val / 1_00_000:.2f}L Cr"
        if crore_val >= 1_000:    return f"₹{crore_val / 1_000:.2f}K Cr"
        return f"₹{crore_val:.0f} Cr"

    # ══════════════════════════════════════════════════════════════════════════
    # 5. FINBERT SENTIMENT
    # ══════════════════════════════════════════════════════════════════════════
    def get_sentiment(self, text: str) -> float:
        if not self.ai_ready or not text:
            return 0.0
        try:
            inputs = self.tokenizer(text, return_tensors="pt", padding=True,
                                    truncation=True, max_length=512)
            with torch.no_grad():
                outputs = self.model(**inputs)
            probs = F.softmax(outputs.logits, dim=1).detach().numpy()[0]
            return float(probs[0] - probs[1])
        except Exception:
            return 0.0

    # ══════════════════════════════════════════════════════════════════════════
    # 6. GEMINI PROSE SUMMARY
    # ══════════════════════════════════════════════════════════════════════════
    def generate_news_summary(self, ticker: str, headlines: list,
                               sentiment_label: str, stock_info: dict) -> str:
        if not headlines:
            return "No significant news found for today."

        headlines_text = "\n".join(
            f"{i+1}. [{'+ bullish' if h['score'] > 0.05 else '- bearish' if h['score'] < -0.05 else '~ neutral'}] {h['title']}"
            for i, h in enumerate(headlines)
        )
        sector = stock_info.get("sector", "the market")
        pe     = stock_info.get("forwardPE") or stock_info.get("trailingPE") or "N/A"
        mcap   = self.format_market_cap(stock_info.get("marketCap"))

        prompt = f"""You are a sharp financial analyst writing a brief for an active trader's dashboard.

Stock: {ticker} | Sector: {sector} | P/E: {pe} | Market Cap: {mcap}
Overall sentiment across all headlines today: {sentiment_label}

All of today's news headlines (sentiment tagged):
{headlines_text}

Using ALL the headlines above, write exactly 3 sentences:
- Sentence 1: What is the dominant theme or catalyst driving this stock today?
- Sentence 2: Are there conflicting signals or risks visible across the news?
- Sentence 3: One clear trader takeaway — what should they watch for?

Be specific, reference actual details from the headlines. No generic filler. Write only the paragraph, nothing else."""

        try:
            import vertexai
            from vertexai.generative_models import GenerativeModel
            vertexai.init(project="YOUR_GCP_PROJECT_ID", location="us-central1")
            model    = GenerativeModel("gemini-1.5-flash")
            response = model.generate_content(
                prompt,
                generation_config={"max_output_tokens": 200, "temperature": 0.2}
            )
            return response.text.strip()
        except Exception as e:
            print(f"[Gemini] failed: {e}")
            bullish = [h for h in headlines if h["score"] > 0.05]
            bearish = [h for h in headlines if h["score"] < -0.05]
            fb = f"{ticker} has {len(headlines)} news items today showing {sentiment_label} sentiment. "
            if bullish: fb += f"Positive signal: {bullish[0]['title']}. "
            if bearish: fb += f"Risk to watch: {bearish[0]['title']}."
            return fb.strip()

    # ══════════════════════════════════════════════════════════════════════════
    # 7. NEWS FETCHING (NewsAPI + yfinance fallback)
    # ══════════════════════════════════════════════════════════════════════════
    def _fetch_news(self, ticker: str, bare_symbol: str, info: dict) -> list:
        now = datetime.now(timezone.utc)
        results = []

        api_key = os.environ.get("NEWS_API_KEY")
        if api_key:
            company_name = info.get("longName") or info.get("shortName") or bare_symbol
            short_name = company_name.split(" Limited")[0].split(" Ltd")[0].strip()
            from_date = (now - timedelta(days=1)).strftime("%Y-%m-%d")
            try:
                resp = requests.get(
                    "https://newsapi.org/v2/everything",
                    params={
                        "q": f'"{short_name}" AND (stock OR shares OR NSE OR earnings OR revenue)',
                        "from": from_date,
                        "sortBy": "publishedAt",
                        "language": "en",
                        "pageSize": 100,
                        "apiKey": api_key,
                    },
                    timeout=15,
                )
                data = resp.json()
                if data.get("status") == "ok":
                    for item in data.get("articles", []):
                        title = item.get("title") or ""
                        if title == "[Removed]":
                            continue
                        pub = item.get("publishedAt") or now.isoformat()
                        try:
                            pub_time = datetime.fromisoformat(pub.replace("Z", "+00:00"))
                        except Exception:
                            pub_time = now
                        results.append({
                            "title": title,
                            "corrected_time": pub_time,
                            "source": item.get("source", {}).get("name", "NewsAPI"),
                        })
                    print(f"[News] NewsAPI: {len(results)} headlines for {bare_symbol}")
            except Exception as e:
                print(f"[News] NewsAPI failed: {e}")

        yf_news = yf.Ticker(ticker).news or []
        for item in yf_news:
            title = item.get("title") or (item.get("content") or {}).get("title")
            if not title:
                continue
            raw_time = item.get("providerPublishTime") or int(now.timestamp())
            pub_time = datetime.fromtimestamp(raw_time, tz=timezone.utc)
            results.append({
                "title": title,
                "corrected_time": pub_time,
                "source": item.get("publisher", "Yahoo Finance"),
            })
        print(f"[News] Total: {len(results)} headlines for {bare_symbol}")

        seen_titles = set()
        deduped = []
        for item in results:
            key = item["title"].lower().strip()[:80]
            if key not in seen_titles:
                seen_titles.add(key)
                deduped.append(item)
        return deduped

    # ══════════════════════════════════════════════════════════════════════════
    # 8. MAIN ANALYSIS ENTRY POINT
    # ══════════════════════════════════════════════════════════════════════════
    def analyze_ticker_full(self, ticker: str) -> list:
        if not self.ai_ready:
            return []

        live_cpi = self.get_live_inflation_rate()

        stock = yf.Ticker(ticker)
        try:
            info = stock.info
            fast = stock.fast_info
        except Exception:
            info, fast = {}, None

        bare_symbol = ticker.replace(".NS", "").replace(".BO", "")
        is_indian   = ".NS" in ticker or ".BO" in ticker
        nse_data    = self.get_nse_fundamentals(bare_symbol) if is_indian else {}

        pe_ratio = (nse_data.get("pe_ratio") or
                    info.get("forwardPE")     or
                    info.get("trailingPE"))

        market_cap_display = (
            nse_data["market_cap_fmt"]
            if nse_data.get("market_cap_fmt") and nse_data["market_cap_fmt"] != "N/A"
            else self.format_market_cap(info.get("marketCap"))
        )

        now    = datetime.now(timezone.utc)

        valid_news = self._fetch_news(ticker, bare_symbol, info)

        base = {
            "ticker":             ticker,
            "news_date":          now.strftime("%Y-%m-%d %H:%M"),
            "pe_ratio":           pe_ratio,
            "market_cap":         market_cap_display,
            "cpi_inflation_rate": live_cpi,
            "wcat_category":      info.get("sector", "N/A"),
            "user_comment_text":  "System Generated",
            "social_sentiment_s_social": 0.0,
            "lstm_prediction_level3":    None,
        }

        if not valid_news:
            return [{**base, "news_headlines": [], "sentiment_score": 0.0,
                     "current_price": 0.0, "ending_price": 0.0,
                     "news_summary_text": f"No news found for {ticker} today.",
                     "xai_output": "No data."}]

        scored_headlines = []
        for item in valid_news:
            title = item.get("title")
            if not title:
                continue
            scored_headlines.append({
                "title": title,
                "score": round(self.get_sentiment(title), 4),
                "date":  item["corrected_time"].strftime("%d %b, %H:%M"),
            })

        if not scored_headlines:
            return [{**base, "news_headlines": [], "sentiment_score": 0.0,
                     "current_price": 0.0, "ending_price": 0.0,
                     "news_summary_text": "Headlines found but could not be scored.",
                     "xai_output": "Scoring failed."}]

        avg_score       = sum(h["score"] for h in scored_headlines) / len(scored_headlines)
        sentiment_label = "bullish" if avg_score > 0.1 else "bearish" if avg_score < -0.1 else "neutral"

        try:
            current_p = round(float(fast.last_price), 2) if (fast and hasattr(fast, "last_price")) else info.get("currentPrice", 0.0)
        except Exception:
            current_p = 0.0

        summary = self.generate_news_summary(ticker, scored_headlines, sentiment_label, info)

        # ── LSTM prediction ───────────────────────────────────────────────
        finvy = _get_finvy()
        lstm_result = None
        if finvy is not None:
            try:
                raw = finvy.predict(ticker=ticker)
                h1  = raw.get("1d", {})
                h5  = raw.get("5d", {})
                h20 = raw.get("20d", {})
                lstm_result = {
                    "prediction_available": True,
                    # 1d
                    "predicted_price":  h1.get("base_case",  {}).get("price"),
                    "predicted_return": h1.get("base_case",  {}).get("return_pct"),
                    "price_upper":      h1.get("best_case",  {}).get("price"),
                    "price_lower":      h1.get("worst_case", {}).get("price"),
                    "signal":           h1.get("signal", "neutral"),
                    "uncertainty_pct":  h1.get("interval_width_pct", 2.2),
                    # 5d
                    "pred_price_5d":   h5.get("base_case",  {}).get("price"),
                    "pred_return_5d":  h5.get("base_case",  {}).get("return_pct"),
                    "pred_upper_5d":   h5.get("best_case",  {}).get("price"),
                    "pred_lower_5d":   h5.get("worst_case", {}).get("price"),
                    "pred_signal_5d":  h5.get("signal", "neutral"),
                    "uncertainty_5d":  h5.get("interval_width_pct", 3.5),
                    # 20d
                    "pred_price_20d":  h20.get("base_case",  {}).get("price"),
                    "pred_return_20d": h20.get("base_case",  {}).get("return_pct"),
                    "pred_upper_20d":  h20.get("best_case",  {}).get("price"),
                    "pred_lower_20d":  h20.get("worst_case", {}).get("price"),
                    "pred_signal_20d": h20.get("signal", "neutral"),
                    "uncertainty_20d": h20.get("interval_width_pct", 7.0),
                }
            except Exception as e:
                print(f"[LSTM] predict failed: {e}")

        # Populate LSTM fields into base
        if lstm_result and lstm_result.get("prediction_available", True):
            base["lstm_prediction_level3"] = lstm_result.get("predicted_price")
            base["prediction_return_pct"]  = lstm_result.get("predicted_return")
            base["prediction_upper"]       = lstm_result.get("price_upper")
            base["prediction_lower"]       = lstm_result.get("price_lower")
            base["prediction_signal"]      = lstm_result.get("signal")
            base["uncertainty_pct"]        = lstm_result.get("uncertainty_pct")
            # 5d model output
            base["pred_price_5d"]          = lstm_result.get("pred_price_5d")
            base["pred_return_5d"]         = lstm_result.get("pred_return_5d")
            base["pred_upper_5d"]          = lstm_result.get("pred_upper_5d")
            base["pred_lower_5d"]          = lstm_result.get("pred_lower_5d")
            base["pred_signal_5d"]         = lstm_result.get("pred_signal_5d")
            base["uncertainty_5d"]         = lstm_result.get("uncertainty_5d")
            # 20d model output
            base["pred_price_20d"]         = lstm_result.get("pred_price_20d")
            base["pred_return_20d"]        = lstm_result.get("pred_return_20d")
            base["pred_upper_20d"]         = lstm_result.get("pred_upper_20d")
            base["pred_lower_20d"]         = lstm_result.get("pred_lower_20d")
            base["pred_signal_20d"]        = lstm_result.get("pred_signal_20d")
            base["uncertainty_20d"]        = lstm_result.get("uncertainty_20d")
        elif lstm_result:
            base["prediction_signal"] = "NO_NEWS"
            base["prediction_reason"] = lstm_result.get("reason", "no_same_day_news")

        return [{**base,
                 "news_summary_text":  summary,
                 "news_headlines":     scored_headlines,
                 "sentiment_score":    round(avg_score, 4),
                 "current_price":      current_p,
                 "ending_price":       current_p,
                 "xai_output":         f"FinBERT avg: {round(avg_score, 3)} across {len(scored_headlines)} headlines.",
                 "social_sentiment_s_social": round(avg_score * 0.75, 4),
                 "wcat_category":      info.get("sector", "Financial Services"),
                 "user_comment_text":  "System Generated Insight",
                 }]


brain = StockBrain()


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/api/analyze", methods=["POST"])
def analyze():
    ticker_input = request.json.get("ticker")
    if not ticker_input:
        return jsonify({"error": "Ticker required"}), 400
    data = brain.analyze_ticker_full(ticker_input)
    if data:
        pd.DataFrame(data).to_csv(f"data_{ticker_input}.csv", index=False)
    return jsonify(data)


@app.route("/api/market-status", methods=["GET"])
def market_status():
    return jsonify(brain.get_market_status())


@app.route("/api/insider-predict", methods=["POST"])
def insider_predict():
    """
    Runs the trained model on live features for `ticker` with the user's news
    injected. main.py falls back to a closed-form estimate if this fails.
    """
    payload   = request.json or {}
    ticker    = (payload.get("ticker") or "").strip()
    news_text = (payload.get("news_text") or "").strip()
    weight    = max(0.0, min(1.0, float(payload.get("user_weight", 0.8))))
    if not ticker or not news_text:
        return jsonify({"error": "ticker and news_text required"}), 400

    finvy = _get_finvy()
    if finvy is None:
        return jsonify({"error": "model_not_ready"}), 503
    try:
        raw = finvy.predict(ticker=ticker, user_news=news_text, user_weight=weight)
    except Exception as e:
        print(f"[Insider] predict failed for {ticker}: {e}")
        return jsonify({"error": str(e)}), 500
    return jsonify({h: raw[h] for h in ("1d", "5d") if h in raw})


RLHF_UPDATE_THRESHOLD = 16  # trigger fine-tune every N feedback samples


def _rlhf_finetune_background(finvy):
    try:
        loss = finvy.run_rlhf_update(min_samples=RLHF_UPDATE_THRESHOLD)
        if loss is not None:
            print(f"[RLHF] Fine-tune complete | loss={loss:.6f}")
        else:
            print("[RLHF] Fine-tune skipped — buffer below threshold")
    except Exception as e:
        print(f"[RLHF] Fine-tune error: {e}")


@app.route("/api/rlhf-internal", methods=["POST"])
def rlhf_internal():
    """
    Receives weighted RLHF feedback from main.py, records it,
    and auto-triggers fine-tuning when buffer hits the threshold.
    """
    payload = request.json or {}
    ticker          = payload.get("ticker")
    weighted_reward = float(payload.get("weighted_reward", 0.0))
    direction       = payload.get("direction")
    comment         = payload.get("comment", "")

    if not ticker or direction not in (-1, 0, 1):
        return jsonify({"status": "skipped", "reason": "missing ticker or direction"})

    finvy = _get_finvy()
    if finvy and finvy.model is not None:
        try:
            finvy.record_feedback(
                ticker           = ticker,
                predicted_return = float(payload.get("prediction") or 0.0),
                reward           = weighted_reward,
                direction        = float(direction),
            )
            buf_size = len(finvy.rlhf.buffer)
            print(f"[RLHF-internal] {ticker} | reward={weighted_reward:.4f} | "
                  f"buffer={buf_size}/{RLHF_UPDATE_THRESHOLD}"
                  + (f" | '{comment[:60]}'" if comment else ""))

            # Auto-trigger fine-tune once buffer is full
            if buf_size >= RLHF_UPDATE_THRESHOLD:
                import threading
                threading.Thread(
                    target=_rlhf_finetune_background,
                    args=(finvy,),
                    daemon=True,
                ).start()
                return jsonify({"status": "ok", "weighted_reward": weighted_reward,
                                "rlhf_update": "triggered"})

            return jsonify({"status": "ok", "weighted_reward": weighted_reward,
                            "buffer": buf_size, "threshold": RLHF_UPDATE_THRESHOLD})
        except Exception as e:
            print(f"[RLHF-internal] error: {e}")
            return jsonify({"status": "error", "detail": str(e)}), 500

    return jsonify({"status": "model_not_ready"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)