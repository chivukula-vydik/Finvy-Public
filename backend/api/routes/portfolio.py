import json
from datetime import date as _date
from datetime import datetime, timezone

import requests as req_lib
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from api.config import AI_ENGINE_URL
from api.db import ConditionalOrder, Profile, Stock, TradingConfig, User, get_db
from api.market import (
    _HORIZON_LABEL,
    _derive_horizon_predictions,
    _run_ingestion,
    _run_model_prediction,
    _score_text_with_finbert,
    compute_risk_metrics,
    get_comparison_data,
    get_history,
    get_live_price,
    get_prev_close,
    resolve_horizons,
)
from api.schemas import InsiderInfoInput, StockAdd, StockBuyMore, StockSell
from api.security import require_owner
from api.trading import _sell_from_holding

router = APIRouter()

# ═══════════════════════════════════════════════════════════════════════════════
#  PORTFOLIO ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/api/portfolio/{email}", dependencies=[Depends(require_owner)])
def get_portfolio(email: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        return []

    profile    = db.query(Profile).filter(Profile.user_id == user.id).first()
    user_style = json.loads(profile.style or "[]") if profile else []
    horizons   = resolve_horizons(user_style)   # ← NOW A LIST

    now, data = datetime.now(timezone.utc), []
    for s in user.stocks:
        try:
            curr       = get_live_price(s.ticker, s.buy_price)
            prev_close = get_prev_close(s.ticker)
            risk       = compute_risk_metrics(s.ticker)
            headlines  = json.loads(s.news_headlines or "[]")
            COOLDOWN   = 30 * 60
            la_utc, sr, ca = None, 0, True
            if s.last_analyzed_at:
                ld = s.last_analyzed_at
                if ld.tzinfo is None:
                    ld = ld.replace(tzinfo=timezone.utc)
                la_utc  = ld.isoformat()
                elapsed = (now - ld).total_seconds()
                if elapsed < COOLDOWN:
                    ca, sr = False, int(COOLDOWN - elapsed)

            # ── Build the user's relevant horizon predictions ────────────
            all_preds           = _derive_horizon_predictions(s, curr)
            horizon_predictions = [
                {"horizon": h, "label": _HORIZON_LABEL[h], **all_preds[h]}
                for h in horizons
                if h in all_preds and all_preds[h].get("price") is not None
            ]
            primary   = horizon_predictions[0] if horizon_predictions else None
            primary_h = horizons[0] if horizons else "1d"

            data.append({
                "id":              s.id,
                "ticker":          s.ticker,
                "qty":             s.qty,
                "buyPrice":        s.buy_price,
                "buyDate":         s.buy_date.isoformat() if s.buy_date else None,
                "currentPrice":    curr,
                "prevClose":       prev_close,
                "forecastPrice":   round(curr * (1 + s.sentiment_score * 0.05), 2),
                "sentimentScore":  s.sentiment_score,
                "newsReason":      s.news_reason,
                "newsHeadlines":   headlines,
                "aiReasonLog":     f"FinBERT score: {s.sentiment_score}",
                "reviewDate":      datetime.now().strftime('%Y-%m-%d'),
                "isProfit":        curr >= s.buy_price,
                "history":         get_history(s.ticker),
                "comparisonData":  get_comparison_data(s.ticker),
                "canAnalyze":      ca,
                "secondsRemaining": sr,
                "lastAnalyzedAt":  la_utc,
                "beta":            risk["beta"],
                "rsi":             risk["rsi"],
                "sharpe_proxy":    risk["sharpe_proxy"],
                "ai_confidence":   risk["ai_confidence"],
                "volume_buy_pct":  risk["volume_buy_pct"],

                # ── NEW: multi-horizon prediction array ───────────────────
                "preferred_horizons":    horizons,
                "horizon_predictions":   horizon_predictions,
                "primary_horizon":       primary_h,
                "primary_horizon_label": _HORIZON_LABEL[primary_h],

                # ── Legacy fields (populated from primary horizon) ────────
                "preferred_horizon":      primary_h,
                "horizon_label":          _HORIZON_LABEL[primary_h],
                "lstm_prediction_level3": primary["price"]           if primary else None,
                "prediction_return_pct":  primary["return_pct"]      if primary else None,
                "prediction_upper":       primary["upper"]            if primary else None,
                "prediction_lower":       primary["lower"]            if primary else None,
                "prediction_signal":      primary["signal"]           if primary else None,
                "uncertainty_pct":        primary["uncertainty_pct"]  if primary else None,
            })
        except Exception as e:
            print(f"Portfolio error for {s.ticker}: {e}")
    return data


@router.post("/api/portfolio/{email}/add", dependencies=[Depends(require_owner)])
def add_stock(email: str, stock: StockAdd, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, detail=f"User '{email}' not found.")
    if stock.qty <= 0:
        raise HTTPException(400, detail="Quantity must be a positive integer.")
    if not (stock.buy_price > 0):
        raise HTTPException(400, detail="Buy price must be greater than 0.")
    pd_date = None
    if stock.buy_date:
        try:
            pd_date = _date.fromisoformat(stock.buy_date)
        except ValueError:
            pass
    existing = db.query(Stock).filter(
        Stock.owner_id == user.id,
        Stock.ticker   == stock.ticker.upper()
    ).first()
    if existing:
        total_qty      = existing.qty + stock.qty
        new_avg        = (existing.buy_price * existing.qty + stock.buy_price * stock.qty) / total_qty
        existing.qty       = total_qty
        existing.buy_price = round(new_avg, 4)
        if pd_date:
            existing.buy_date = pd_date
        db.commit()
        return {"status": "merged", "id": existing.id}
    ns = Stock(
        ticker=stock.ticker.upper(), qty=stock.qty,
        buy_price=stock.buy_price, buy_date=pd_date,
        owner_id=user.id,
    )
    db.add(ns)
    try:
        db.commit()
        db.refresh(ns)
    except Exception:
        db.rollback()
        raise HTTPException(500, "Database error while saving stock.")
    return {"status": "ok", "id": ns.id}


@router.post("/api/portfolio/{email}/buy-more", dependencies=[Depends(require_owner)])
def buy_more_stock(email: str, stock: StockBuyMore, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, detail=f"User '{email}' not found.")
    if stock.qty <= 0:
        raise HTTPException(400, detail="Quantity must be a positive integer.")
    if not (stock.buy_price > 0):
        raise HTTPException(400, detail="Buy price must be greater than 0.")
    pd_date = None
    if stock.buy_date:
        try:
            pd_date = _date.fromisoformat(stock.buy_date)
        except ValueError:
            pass
    existing = db.query(Stock).filter(
        Stock.owner_id == user.id,
        Stock.ticker   == stock.ticker.upper()
    ).first()
    if existing:
        total_qty      = existing.qty + stock.qty
        new_avg        = (existing.buy_price * existing.qty + stock.buy_price * stock.qty) / total_qty
        existing.qty       = total_qty
        existing.buy_price = round(new_avg, 4)
        db.add(ConditionalOrder(
            user_id=user.id, ticker=stock.ticker.upper(), order_type="market_buy",
            trigger_price=stock.buy_price, qty=stock.qty, status="triggered",
            created_via="manual", triggered_at=datetime.now(timezone.utc),
            trigger_price_actual=stock.buy_price, notes=f"Manual buy @ ₹{stock.buy_price}",
        ))
        db.commit()
        return {"status": "bought_more", "id": existing.id, "new_qty": total_qty, "new_avg_price": round(new_avg, 4)}
    ns = Stock(
        ticker=stock.ticker.upper(), qty=stock.qty,
        buy_price=stock.buy_price, buy_date=pd_date,
        owner_id=user.id,
    )
    db.add(ns)
    db.add(ConditionalOrder(
        user_id=user.id, ticker=stock.ticker.upper(), order_type="market_buy",
        trigger_price=stock.buy_price, qty=stock.qty, status="triggered",
        created_via="manual", triggered_at=datetime.now(timezone.utc),
        trigger_price_actual=stock.buy_price, notes=f"Manual buy @ ₹{stock.buy_price}",
    ))
    try:
        db.commit()
        db.refresh(ns)
    except Exception:
        db.rollback()
        raise HTTPException(500, "Database error while saving stock.")
    return {"status": "created", "id": ns.id}


@router.post("/api/portfolio/{email}/sell", dependencies=[Depends(require_owner)])
def sell_stock(email: str, body: StockSell, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, detail=f"User '{email}' not found.")
    if body.qty <= 0:
        raise HTTPException(400, detail="Sell quantity must be a positive integer.")
    if not (body.sell_price > 0):
        raise HTTPException(400, detail="Sell price must be greater than 0.")
    existing = db.query(Stock).filter(
        Stock.owner_id == user.id,
        Stock.ticker   == body.ticker.upper()
    ).first()
    if not existing:
        raise HTTPException(404, detail=f"You don't hold {body.ticker.upper()}.")
    if body.qty > existing.qty:
        raise HTTPException(400, detail=f"You only hold {existing.qty} units of {body.ticker.upper()}.")
    pnl_per_share = round(body.sell_price - existing.buy_price, 4)
    total_pnl     = round(pnl_per_share * body.qty, 2)
    db.add(ConditionalOrder(
        user_id=user.id, ticker=body.ticker.upper(), order_type="market_sell",
        trigger_price=body.sell_price, qty=body.qty, status="triggered",
        created_via="manual", triggered_at=datetime.now(timezone.utc),
        trigger_price_actual=body.sell_price, pnl=total_pnl,
        notes=f"Manual sell @ ₹{body.sell_price}",
    ))
    fully = body.qty == existing.qty
    remaining = existing.qty - body.qty
    funded = _sell_from_holding(db, existing, body.qty)
    credited = 0.0
    if funded:
        tc = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
        if tc:
            credited = round(body.sell_price * funded, 4)
            tc.virtual_cash = round(tc.virtual_cash + credited, 4)
    db.commit()
    out = {"status": "fully_sold" if fully else "partially_sold", "ticker": body.ticker.upper(),
           "qty_sold": body.qty, "pnl_per_share": pnl_per_share, "total_pnl": total_pnl,
           "wallet_credited": credited}
    if not fully:
        out["remaining_qty"] = remaining
    return out


@router.delete("/api/portfolio/{email}/remove/{stock_id}", dependencies=[Depends(require_owner)])
def remove_stock(email: str, stock_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    s = db.query(Stock).filter(Stock.id == stock_id, Stock.owner_id == user.id).first()
    if not s:
        raise HTTPException(404, "Stock not found")
    db.delete(s)
    db.commit()
    return {"status": "ok", "deleted_id": stock_id}


@router.post("/api/portfolio/{email}/analyze/{stock_id}", dependencies=[Depends(require_owner)])
def run_analysis(
    email:            str,
    stock_id:         int,
    background_tasks: BackgroundTasks,
    db:               Session = Depends(get_db),
):
    s = db.query(Stock).filter(Stock.id == stock_id, Stock.owner.has(User.email == email)).first()
    if not s:
        raise HTTPException(404, "Stock not found")
    COOLDOWN = 30 * 60
    if s.last_analyzed_at:
        ld = s.last_analyzed_at
        if ld.tzinfo is None:
            ld = ld.replace(tzinfo=timezone.utc)
        elapsed = (datetime.now(timezone.utc) - ld).total_seconds()
        if elapsed < COOLDOWN:
            rem = int(COOLDOWN - elapsed)
            raise HTTPException(429, f"Cooldown active. Try again in {rem // 60}m {rem % 60}s.")
    try:
        res  = req_lib.post(f"{AI_ENGINE_URL}/api/analyze", json={"ticker": s.ticker}, timeout=60)
        data = res.json()
        if isinstance(data, list) and data:
            row                = data[0]
            s.sentiment_score  = row.get('sentiment_score', 0.0)
            s.news_reason      = row.get('news_summary_text', '')
            s.news_headlines   = json.dumps(row.get('news_headlines', []))
            s.last_analyzed_at = datetime.now(timezone.utc)
            # ── Persist prediction columns (1d) ───────────────────────────
            s.lstm_prediction_level3 = row.get('lstm_prediction_level3')
            s.prediction_return_pct  = row.get('prediction_return_pct')
            s.prediction_upper       = row.get('prediction_upper')
            s.prediction_lower       = row.get('prediction_lower')
            s.prediction_signal      = row.get('prediction_signal')
            s.uncertainty_pct        = row.get('uncertainty_pct')
            # ── Persist prediction columns (5d) ───────────────────────────
            s.pred_price_5d          = row.get('pred_price_5d')
            s.pred_return_5d         = row.get('pred_return_5d')
            s.pred_upper_5d          = row.get('pred_upper_5d')
            s.pred_lower_5d          = row.get('pred_lower_5d')
            s.pred_signal_5d         = row.get('pred_signal_5d')
            s.uncertainty_5d         = row.get('uncertainty_5d')
            db.commit()
            background_tasks.add_task(
                _run_ingestion, s.ticker, compute_risk_metrics(s.ticker)
            )
            unc  = row.get('uncertainty_pct')
            lstm = {k: row.get(k) for k in [
                "lstm_prediction_level3", "prediction_return_pct",
                "prediction_upper", "prediction_lower",
                "prediction_signal", "uncertainty_pct",
            ]}
            if unc is not None:
                lstm["ai_confidence"] = round(max(0.0, min(1.0, 1.0 - float(unc) / 10.0)), 3)
            return {"status": "success", **lstm}
        return {"status": "success"}
    except HTTPException:
        raise
    except Exception as e:
        print(f"AI Engine error: {e}")
        return {"status": "error", "detail": str(e)}


# ═══════════════════════════════════════════════════════════════════════════════
#  INSIDER / PERSONAL-NEWS PREDICTION
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/portfolio/{email}/insider-prediction/{stock_id}", dependencies=[Depends(require_owner)])
def insider_prediction(
    email:    str,
    stock_id: int,
    body:     InsiderInfoInput,
    db:       Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")

    s = db.query(Stock).filter(
        Stock.id       == stock_id,
        Stock.owner_id == user.id,
    ).first()
    if not s:
        raise HTTPException(404, "Stock not found in your portfolio")

    news_text = body.news_text.strip()
    if len(news_text) < 5:
        raise HTTPException(400, "Please describe what you know (at least 5 characters)")

    weight        = max(0.0, min(1.0, float(body.user_weight)))
    current_price = get_live_price(s.ticker, s.buy_price)

    user_sentiment, sentiment_label, finbert_confidence, scored_by = _score_text_with_finbert(news_text)

    predictions, used_model = _run_model_prediction(
        ticker             = s.ticker,
        news_text          = news_text,
        current_price      = current_price,
        user_sentiment     = user_sentiment,
        user_weight        = weight,
        finbert_confidence = finbert_confidence,
    )

    return {
        "ticker":             s.ticker,
        "current_price":      current_price,
        "news_text":          news_text,
        "sentiment_score":    round(user_sentiment, 4),
        "sentiment_label":    sentiment_label,
        "finbert_confidence": round(finbert_confidence, 3),
        "scored_by":          scored_by,
        "user_weight":        weight,
        "predictions":        predictions,
        "model_available":    used_model,
    }
