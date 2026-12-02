from datetime import datetime, timezone

import requests as req_lib
import yfinance as yf
from fastapi import APIRouter

from api.config import AI_ENGINE_URL
from api.market import compute_buy_sell_pressure, fetch_live_index

router = APIRouter()

# ═══════════════════════════════════════════════════════════════════════════════
#  MARKET ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/api/market-status")
def get_market_status():
    try:
        res = req_lib.get(f"{AI_ENGINE_URL}/api/market-status", timeout=10)
        if res.status_code == 200:
            return res.json()
    except Exception:
        pass
    return [
        fetch_live_index("^NSEI",    "NIFTY 50"),
        fetch_live_index("^BSESN",   "SENSEX"),
        fetch_live_index("^NSEBANK", "BANK NIFTY"),
    ]


NIFTY50_TICKERS = [
    "RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS",
    "HINDUNILVR.NS","ITC.NS","SBIN.NS","BHARTIARTL.NS","KOTAKBANK.NS",
    "LT.NS","BAJFINANCE.NS","HCLTECH.NS","ASIANPAINT.NS","AXISBANK.NS",
    "MARUTI.NS","SUNPHARMA.NS","TITAN.NS","ULTRACEMCO.NS","WIPRO.NS",
    "NESTLEIND.NS","POWERGRID.NS","NTPC.NS","ONGC.NS","ADANIENT.NS",
    "JSWSTEEL.NS","TATASTEEL.NS","M&M.NS","TECHM.NS","DIVISLAB.NS",
    "DRREDDY.NS","CIPLA.NS","EICHERMOT.NS","HEROMOTOCO.NS","BAJAJFINSV.NS",
    "TATACONSUM.NS","COALINDIA.NS","BRITANNIA.NS","INDUSINDBK.NS","SBILIFE.NS",
    "APOLLOHOSP.NS","HDFCLIFE.NS","GRASIM.NS","HINDALCO.NS",
    "BPCL.NS","UPL.NS","SHREECEM.NS","BAJAJ-AUTO.NS",
]

_overview_cache: dict = {"data": None, "ts": None}
_OVERVIEW_TTL = 120

@router.get("/api/market-overview")
def get_market_overview():
    now = datetime.now(timezone.utc)
    if (
        _overview_cache["data"] is not None
        and _overview_cache["ts"] is not None
        and (now - _overview_cache["ts"]).total_seconds() < _OVERVIEW_TTL
    ):
        return _overview_cache["data"]
    try:
        movers = []
        batch  = yf.Tickers(" ".join(NIFTY50_TICKERS))
        for sym in NIFTY50_TICKERS:
            try:
                fi    = batch.tickers[sym].fast_info
                price = float(getattr(fi, "last_price",      0) or 0)
                prev  = float(getattr(fi, "previous_close", price) or price)
                vol   = int(getattr(fi,   "three_month_average_volume", 0) or 0)
                if prev == 0 or price == 0:
                    continue
                movers.append({
                    "ticker":     sym,
                    "name":       sym.replace(".NS","").replace(".BO",""),
                    "price":      round(price, 2),
                    "change_pct": round((price - prev) / prev * 100, 2),
                    "volume":     vol,
                })
            except Exception:
                continue
        movers.sort(key=lambda x: x["change_pct"], reverse=True)
        result = {
            "gainers": movers[:5],
            "losers":  movers[-5:][::-1],
            "as_of":   now.isoformat(),
        }
        _overview_cache["data"] = result
        _overview_cache["ts"]   = now
        return result
    except Exception as e:
        print(f"[MarketOverview] error: {e}")
        return {"gainers": [], "losers": [], "as_of": now.isoformat()}


@router.get("/api/pressure/{ticker:path}")
def get_buy_sell_pressure(ticker: str):
    return compute_buy_sell_pressure(ticker)
