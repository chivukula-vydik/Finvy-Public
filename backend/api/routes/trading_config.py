import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from api.db import TickerFactors, TradingConfig, User, get_db
from api.schemas import TickerFactorsUpdate, TradingConfigCreate, WalletUpdate
from api.security import require_owner

router = APIRouter()

# ═══════════════════════════════════════════════════════════════════════════════
#  TRADING CONFIG & WALLET ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/api/trading-config/{email}", dependencies=[Depends(require_owner)])
def get_trading_config(email: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    cfg = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
    if not cfg:
        return {"is_configured": False, "virtual_cash": 0.0, "initial_cash": 0.0,
                "authorized_tickers": [], "max_concurrent_trades": 0,
                "terms_accepted_at": None, "last_review_at": None}
    return {
        "is_configured": cfg.is_configured,
        "virtual_cash": cfg.virtual_cash,
        "initial_cash": cfg.initial_cash,
        "authorized_tickers": json.loads(cfg.authorized_tickers),
        "max_concurrent_trades": cfg.max_concurrent_trades,
        "terms_accepted_at": cfg.terms_accepted_at.isoformat() if cfg.terms_accepted_at else None,
        "last_review_at": cfg.last_review_at.isoformat() if cfg.last_review_at else None,
    }


@router.post("/api/trading-config/{email}/setup", dependencies=[Depends(require_owner)])
def setup_trading_config(email: str, body: TradingConfigCreate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    if body.virtual_cash <= 0:
        raise HTTPException(400, "virtual_cash must be greater than 0")
    if body.max_concurrent_trades <= 0:
        raise HTTPException(400, "max_concurrent_trades must be greater than 0")
    now = datetime.now(timezone.utc)
    cfg = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
    if cfg:
        cfg.virtual_cash = body.virtual_cash
        cfg.initial_cash = body.virtual_cash
        cfg.max_concurrent_trades = body.max_concurrent_trades
        cfg.is_configured = True
        cfg.terms_accepted_at = now
        cfg.last_review_at = now
    else:
        cfg = TradingConfig(
            user_id=user.id,
            virtual_cash=body.virtual_cash,
            initial_cash=body.virtual_cash,
            max_concurrent_trades=body.max_concurrent_trades,
            is_configured=True,
            terms_accepted_at=now,
            last_review_at=now,
        )
        db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return {
        "is_configured": cfg.is_configured,
        "virtual_cash": cfg.virtual_cash,
        "initial_cash": cfg.initial_cash,
        "authorized_tickers": json.loads(cfg.authorized_tickers),
        "max_concurrent_trades": cfg.max_concurrent_trades,
        "terms_accepted_at": cfg.terms_accepted_at.isoformat() if cfg.terms_accepted_at else None,
        "last_review_at": cfg.last_review_at.isoformat() if cfg.last_review_at else None,
    }


@router.get("/api/trading-config/{email}/factors/{ticker:path}", dependencies=[Depends(require_owner)])
def get_ticker_factors(email: str, ticker: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    factors = db.query(TickerFactors).filter(
        TickerFactors.user_id == user.id,
        TickerFactors.ticker == ticker,
    ).first()
    if not factors:
        return {"ticker": ticker, "configured": False}
    return {
        "ticker": factors.ticker,
        "configured": True,
        "rsi_buy_below": factors.rsi_buy_below,
        "rsi_sell_above": factors.rsi_sell_above,
        "limit_buy_price": factors.limit_buy_price,
        "limit_sell_price": factors.limit_sell_price,
        "min_sentiment_score": factors.min_sentiment_score,
        "min_ai_confidence": factors.min_ai_confidence,
        "take_profit_pct": factors.take_profit_pct,
        "stop_loss_pct": factors.stop_loss_pct,
        "trailing_stop_pct": factors.trailing_stop_pct,
        "capital_mode": factors.capital_mode,
        "capital_pct": factors.capital_pct,
        "capital_fixed": factors.capital_fixed,
        "fixed_qty": factors.fixed_qty,
    }


@router.put("/api/trading-config/{email}/factors/{ticker:path}", dependencies=[Depends(require_owner)])
def update_ticker_factors(email: str, ticker: str, body: TickerFactorsUpdate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    cfg = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
    if not cfg or not cfg.is_configured:
        raise HTTPException(400, "Trading config not set up")
    factors = db.query(TickerFactors).filter(
        TickerFactors.user_id == user.id,
        TickerFactors.ticker == ticker,
    ).first()
    field_data = body.model_dump(exclude_unset=True)
    if factors:
        for k, v in field_data.items():
            setattr(factors, k, v)
    else:
        factors = TickerFactors(user_id=user.id, ticker=ticker, **field_data)
        db.add(factors)
    db.commit()
    db.refresh(factors)
    return {
        "ticker": factors.ticker,
        "configured": True,
        "rsi_buy_below": factors.rsi_buy_below,
        "rsi_sell_above": factors.rsi_sell_above,
        "limit_buy_price": factors.limit_buy_price,
        "limit_sell_price": factors.limit_sell_price,
        "min_sentiment_score": factors.min_sentiment_score,
        "min_ai_confidence": factors.min_ai_confidence,
        "take_profit_pct": factors.take_profit_pct,
        "stop_loss_pct": factors.stop_loss_pct,
        "trailing_stop_pct": factors.trailing_stop_pct,
        "capital_mode": factors.capital_mode,
        "capital_pct": factors.capital_pct,
        "capital_fixed": factors.capital_fixed,
        "fixed_qty": factors.fixed_qty,
    }


@router.get("/api/wallet/{email}", dependencies=[Depends(require_owner)])
def get_wallet(email: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    cfg = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
    if not cfg:
        return {"virtual_cash": 0.0, "initial_cash": 0.0, "is_configured": False}
    return {
        "virtual_cash": cfg.virtual_cash,
        "initial_cash": cfg.initial_cash,
        "is_configured": cfg.is_configured,
    }


@router.put("/api/wallet/{email}", dependencies=[Depends(require_owner)])
def update_wallet(email: str, body: WalletUpdate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    if body.amount < 0:
        raise HTTPException(400, "amount must be >= 0")
    cfg = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
    if not cfg:
        raise HTTPException(404, "Trading config not found")
    cfg.virtual_cash = body.amount
    db.commit()
    return {"virtual_cash": cfg.virtual_cash, "initial_cash": cfg.initial_cash, "is_configured": cfg.is_configured}


@router.post("/api/trading-config/{email}/dismiss-review", dependencies=[Depends(require_owner)])
def dismiss_review(email: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    cfg = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
    if not cfg:
        raise HTTPException(404, "Trading config not found")
    cfg.last_review_at = datetime.now(timezone.utc)
    db.commit()
    return {"last_review_at": cfg.last_review_at.isoformat()}
