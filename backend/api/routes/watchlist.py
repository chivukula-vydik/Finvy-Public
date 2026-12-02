from datetime import datetime, timezone

import requests as req_lib
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.config import AI_ENGINE_URL
from api.db import Stock, TickerFactors, User, Watchlist, get_db
from api.market import compute_risk_metrics, get_live_price
from api.security import require_owner

router = APIRouter()

# ═══════════════════════════════════════════════════════════════════════════════
#  WATCHLIST
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/api/watchlist/{email}", dependencies=[Depends(require_owner)])
def get_watchlist(email: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    items = db.query(Watchlist).filter(Watchlist.user_id == user.id).all()
    result = []
    for w in items:
        price = get_live_price(w.ticker, 0.0)
        metrics = compute_risk_metrics(w.ticker)
        factors = db.query(TickerFactors).filter(
            TickerFactors.user_id == user.id, TickerFactors.ticker == w.ticker,
        ).first()
        result.append({
            "id": w.id,
            "ticker": w.ticker,
            "added_at": w.added_at.isoformat() if w.added_at else None,
            "live_price": price,
            "rsi": metrics.get("rsi"),
            "day_change_pct": metrics.get("day_change_pct"),
            "has_factors": factors is not None,
        })
    return result


class WatchlistAdd(BaseModel):
    ticker: str


@router.post("/api/watchlist/{email}", dependencies=[Depends(require_owner)])
def add_to_watchlist(email: str, body: WatchlistAdd, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    ticker = body.ticker.upper()
    if not ticker.endswith(".NS"):
        ticker = ticker + ".NS"
    existing = db.query(Watchlist).filter(
        Watchlist.user_id == user.id, Watchlist.ticker == ticker,
    ).first()
    if existing:
        raise HTTPException(400, f"{ticker} is already in your watchlist")
    in_portfolio = db.query(Stock).filter(
        Stock.owner_id == user.id, Stock.ticker == ticker,
    ).first()
    if in_portfolio:
        raise HTTPException(400, f"{ticker} is already in your portfolio")
    price = get_live_price(ticker, 0.0)
    if price == 0.0:
        raise HTTPException(400, f"Could not find price for {ticker} — check the symbol")
    w = Watchlist(user_id=user.id, ticker=ticker)
    db.add(w)
    db.commit()
    return {"id": w.id, "ticker": w.ticker, "live_price": price}


@router.delete("/api/watchlist/{email}/{ticker:path}", dependencies=[Depends(require_owner)])
def remove_from_watchlist(email: str, ticker: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    w = db.query(Watchlist).filter(
        Watchlist.user_id == user.id, Watchlist.ticker == ticker,
    ).first()
    if not w:
        raise HTTPException(404, "Ticker not in watchlist")
    db.delete(w)
    db.commit()
    return {"removed": ticker}


_watchlist_analysis_cache: dict = {}

@router.post("/api/watchlist/{email}/analyze/{ticker:path}", dependencies=[Depends(require_owner)])
def analyze_watchlist_ticker(email: str, ticker: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    norm = ticker.upper()
    if not norm.endswith(".NS"):
        norm += ".NS"
    w = db.query(Watchlist).filter(Watchlist.user_id == user.id, Watchlist.ticker == norm).first()
    if not w:
        raise HTTPException(404, "Ticker not in watchlist")

    cache_key = f"{user.id}:{norm}"
    cached = _watchlist_analysis_cache.get(cache_key)
    if cached:
        elapsed = (datetime.now(timezone.utc) - cached["analyzed_at"]).total_seconds()
        if elapsed < 30 * 60:
            remaining = int(30 * 60 - elapsed)
            return {**cached, "cooldown_remaining": remaining}

    try:
        res = req_lib.post(f"{AI_ENGINE_URL}/api/analyze", json={"ticker": norm}, timeout=60)
        data = res.json()
        if isinstance(data, list) and data:
            row = data[0]
            unc = row.get("uncertainty_pct")
            ai_conf = round(max(0.0, min(1.0, 1.0 - float(unc) / 10.0)), 3) if unc is not None else None
            result = {
                "ticker": norm,
                "sentiment_score": row.get("sentiment_score", 0.0),
                "news_summary": row.get("news_summary_text", ""),
                "prediction_signal": row.get("prediction_signal"),
                "ai_confidence": ai_conf,
                "target_price": row.get("lstm_prediction_level3"),
                "return_pct": row.get("prediction_return_pct"),
                "pred_upper": row.get("prediction_upper"),
                "pred_lower": row.get("prediction_lower"),
                "pred_price_5d": row.get("pred_price_5d"),
                "pred_return_5d": row.get("pred_return_5d"),
                "pred_signal_5d": row.get("pred_signal_5d"),
                "analyzed_at": datetime.now(timezone.utc),
                "cooldown_remaining": 30 * 60,
            }
            _watchlist_analysis_cache[cache_key] = result
            return result
        return {"ticker": norm, "error": "No data returned from AI engine"}
    except Exception as e:
        raise HTTPException(500, f"AI Engine error: {e}")
