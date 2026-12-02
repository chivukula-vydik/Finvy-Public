from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, HTTPException, Depends, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from sqlalchemy import create_engine, Column, Integer, String, Float, ForeignKey, Text, DateTime, Date, Boolean, text
from sqlalchemy.orm import sessionmaker, Session, relationship, DeclarativeBase
import yfinance as yf
import numpy as np
import requests as req_lib
import pandas as pd
import json
import random
import os
import hashlib
import hmac
import secrets
import time
import httpx
import smtplib
import math
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta, timezone, date as _date
from urllib.parse import urlencode, quote
from pydantic import BaseModel
from typing import Optional, List
import threading
import asyncio


class InsufficientFunds(Exception):
    pass


# ── RAG imports (graceful fallback) ──────────────────────────────────────────
try:
    from rag.article_scraper import ingest_ticker
    from rag.chunker         import chunk_articles
    from rag.qdrant_store    import upsert_documents, get_collection_stats, is_qdrant_cloud_reachable
    from rag.retriever       import cache_bm25
    from rag.chat_engine     import chat as rag_chat
    RAG_AVAILABLE = True
    print("[RAG] All modules loaded successfully.")
except ImportError as e:
    RAG_AVAILABLE = False
    print(f"[RAG] Modules not available yet — RAG endpoints will return 503: {e}")

try:
    from rag.agent import agent_chat, init_agent as _init_agent
    AGENT_AVAILABLE = True
    print("[Agent] LangGraph agent loaded successfully.")
except ImportError as e:
    AGENT_AVAILABLE = False
    print(f"[Agent] LangGraph agent not available: {e}")

# ── Model path (the trained model itself runs in the AI engine) ─────────────
_MODEL_DIR = os.path.join(os.path.dirname(__file__), "FINVY MODEL 2.0 - Copy")


app = FastAPI()


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        os.getenv("FRONTEND_URL", "http://localhost:5173"),
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Gemini config ────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# ── Google OAuth config ───────────────────────────────────────────────────────
GOOGLE_CLIENT_ID     = os.getenv("GOOGLE_CLIENT_ID",     "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI  = os.getenv(
    "GOOGLE_REDIRECT_URI",
    "http://localhost/api/auth/google/callback",
)
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")
AI_ENGINE_URL = os.getenv("AI_ENGINE_URL", "http://127.0.0.1:5000")

_STATE_SECRET = os.getenv("STATE_SECRET", os.getenv("SESSION_SECRET", "finvy-state-secret-change-in-prod"))


def _make_state() -> str:
    nonce = secrets.token_urlsafe(16)
    ts    = str(int(time.time()))
    sig   = hmac.new(_STATE_SECRET.encode(), f"{nonce}:{ts}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{nonce}.{ts}.{sig}"


def _verify_state(state: str) -> bool:
    try:
        nonce, ts, sig = state.split(".")
        if int(time.time()) - int(ts) > 600:
            return False
        expected = hmac.new(_STATE_SECRET.encode(), f"{nonce}:{ts}".encode(), hashlib.sha256).hexdigest()[:24]
        return hmac.compare_digest(expected, sig)
    except Exception:
        return False


# ── Database ──────────────────────────────────────────────────────────────────
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./finvy.db")
engine       = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__  = "users"
    id             = Column(Integer, primary_key=True, index=True)
    email          = Column(String,  unique=True, index=True)
    password       = Column(String,  nullable=True)
    google_id      = Column(String,  unique=True, nullable=True, index=True)
    avatar_url     = Column(String,  nullable=True)
    display_name   = Column(String,  nullable=True)
    auth_provider  = Column(String,  default="email")
    stocks         = relationship("Stock",   back_populates="owner")
    profile        = relationship("Profile", back_populates="user", uselist=False)


class Profile(Base):
    __tablename__  = "profiles"
    id             = Column(Integer,  primary_key=True, index=True)
    user_id        = Column(Integer,  ForeignKey("users.id"), unique=True)
    full_name      = Column(String,   nullable=True)
    phone          = Column(String,   nullable=True)
    phone_verified = Column(String,   nullable=True)
    dob            = Column(String,   nullable=True)
    city           = Column(String,   nullable=True)
    experience     = Column(String,   nullable=True)
    style          = Column(Text,     default="[]")
    risk           = Column(Integer,  default=40)
    goal           = Column(Text,     default="[]")
    capital        = Column(String,   nullable=True)
    avatar_url     = Column(String,   nullable=True)
    bio            = Column(Text,     nullable=True)
    created_at     = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at     = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                            onupdate=lambda: datetime.now(timezone.utc))
    user           = relationship("User", back_populates="profile")


class Stock(Base):
    __tablename__    = "stocks"
    id               = Column(Integer,  primary_key=True, index=True)
    ticker           = Column(String)
    qty              = Column(Integer)
    # Shares the virtual wallet paid for. Sells credit the wallet only for
    # these, so holdings added by hand can't mint virtual cash.
    wallet_qty       = Column(Integer,  default=0)
    buy_price        = Column(Float)
    buy_date         = Column(Date,     nullable=True)
    owner_id         = Column(Integer,  ForeignKey("users.id"))
    sentiment_score  = Column(Float,    default=0.0)
    news_reason      = Column(String,   default="Pending...")
    news_headlines   = Column(Text,     default="[]")
    last_analyzed_at = Column(DateTime, nullable=True, default=None)
    # ── Prediction columns (populated by analyze endpoint) ────────────────
    lstm_prediction_level3 = Column(Float,  nullable=True, default=None)
    prediction_return_pct  = Column(Float,  nullable=True, default=None)
    prediction_upper       = Column(Float,  nullable=True, default=None)
    prediction_lower       = Column(Float,  nullable=True, default=None)
    prediction_signal      = Column(String, nullable=True, default=None)
    uncertainty_pct        = Column(Float,  nullable=True, default=None)
    # ── 5-day horizon (model's own output) ────────────────────────────────
    pred_price_5d          = Column(Float,  nullable=True, default=None)
    pred_return_5d         = Column(Float,  nullable=True, default=None)
    pred_upper_5d          = Column(Float,  nullable=True, default=None)
    pred_lower_5d          = Column(Float,  nullable=True, default=None)
    pred_signal_5d         = Column(String, nullable=True, default=None)
    uncertainty_5d         = Column(Float,  nullable=True, default=None)
    # ── 20-day horizon (model's own output) ───────────────────────────────
    pred_price_20d         = Column(Float,  nullable=True, default=None)
    pred_return_20d        = Column(Float,  nullable=True, default=None)
    pred_upper_20d         = Column(Float,  nullable=True, default=None)
    pred_lower_20d         = Column(Float,  nullable=True, default=None)
    pred_signal_20d        = Column(String, nullable=True, default=None)
    uncertainty_20d        = Column(Float,  nullable=True, default=None)
    owner                  = relationship("User", back_populates="stocks")


class ConditionalOrder(Base):
    __tablename__  = "conditional_orders"
    id             = Column(Integer,  primary_key=True, index=True)
    user_id        = Column(Integer,  ForeignKey("users.id"), index=True)
    ticker         = Column(String,   nullable=False)
    order_type     = Column(String,   nullable=False)  # limit_buy, stop_loss, target_sell
    trigger_price  = Column(Float,    nullable=False)
    qty            = Column(Integer,  nullable=False)
    status         = Column(String,   default="active")  # active, triggered, cancelled, expired
    paired_id      = Column(Integer,  nullable=True)  # for OCO bracket: the sibling order
    notes          = Column(Text,     nullable=True)
    created_via    = Column(String,   default="manual")  # manual, chat
    created_at     = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    triggered_at   = Column(DateTime, nullable=True)
    trigger_price_actual = Column(Float, nullable=True)
    pnl            = Column(Float,    nullable=True)
    user           = relationship("User")


class TradingConfig(Base):
    __tablename__  = "trading_configs"
    id             = Column(Integer, primary_key=True, index=True)
    user_id        = Column(Integer, ForeignKey("users.id"), unique=True, index=True)
    virtual_cash   = Column(Float, default=0.0)
    initial_cash   = Column(Float, default=0.0)
    authorized_tickers = Column(Text, default="[]")
    max_concurrent_trades = Column(Integer, default=0)
    is_configured  = Column(Boolean, default=False)
    terms_accepted_at = Column(DateTime, nullable=True)
    last_review_at = Column(DateTime, nullable=True)
    user           = relationship("User")


class TickerFactors(Base):
    __tablename__    = "ticker_factors"
    id               = Column(Integer, primary_key=True, index=True)
    user_id          = Column(Integer, ForeignKey("users.id"), index=True)
    ticker           = Column(String, nullable=False)
    rsi_buy_below    = Column(Float, nullable=True)
    rsi_sell_above   = Column(Float, nullable=True)
    limit_buy_price  = Column(Float, nullable=True)
    limit_sell_price = Column(Float, nullable=True)
    min_sentiment_score = Column(Float, nullable=True)
    min_ai_confidence   = Column(Float, nullable=True)
    take_profit_pct  = Column(Float, nullable=True)
    stop_loss_pct    = Column(Float, nullable=True)
    trailing_stop_pct = Column(Float, nullable=True)
    capital_mode     = Column(String, nullable=True)
    capital_pct      = Column(Float, nullable=True)
    capital_fixed    = Column(Float, nullable=True)
    fixed_qty        = Column(Integer, nullable=True)
    user             = relationship("User")


class Watchlist(Base):
    __tablename__  = "watchlist"
    id             = Column(Integer, primary_key=True, index=True)
    user_id        = Column(Integer, ForeignKey("users.id"), index=True)
    ticker         = Column(String, nullable=False)
    added_at       = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    user           = relationship("User")


class SessionModel(Base):
    __tablename__  = "sessions"
    id             = Column(Integer,  primary_key=True, index=True)
    user_id        = Column(Integer,  ForeignKey("users.id"), index=True)
    token_hash     = Column(String,   unique=True, index=True)
    device_name    = Column(String,   default="Unknown")
    ip_address     = Column(String,   default="")
    created_at     = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    last_active_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    is_current     = Column(Boolean,  default=True)
    revoked        = Column(Boolean,  default=False)
    user           = relationship("User")


class UserSettings(Base):
    __tablename__       = "user_settings"
    id                  = Column(Integer, primary_key=True, index=True)
    user_id             = Column(Integer, ForeignKey("users.id"), unique=True, index=True)
    language            = Column(String,  default="en")
    theme               = Column(String,  default="dark")
    currency_format     = Column(String,  default="INR")
    number_format       = Column(String,  default="Indian")
    default_chart_period = Column(String, default="1M")
    notif_email_orders  = Column(Boolean, default=True)
    notif_email_weekly  = Column(Boolean, default=True)
    notif_push_enabled  = Column(Boolean, default=False)
    notif_inapp_enabled = Column(Boolean, default=True)
    user                = relationship("User")


Base.metadata.create_all(engine)

# Migrate existing DB: add 5d/20d columns if they don't exist yet
with engine.connect() as _conn:
    _existing = {row[1] for row in _conn.execute(text("PRAGMA table_info(stocks)"))}
    _new_cols = [
        ("pred_price_5d",  "FLOAT"), ("pred_return_5d",  "FLOAT"),
        ("pred_upper_5d",  "FLOAT"), ("pred_lower_5d",   "FLOAT"),
        ("pred_signal_5d", "VARCHAR"), ("uncertainty_5d", "FLOAT"),
        ("pred_price_20d", "FLOAT"), ("pred_return_20d", "FLOAT"),
        ("pred_upper_20d", "FLOAT"), ("pred_lower_20d",  "FLOAT"),
        ("pred_signal_20d","VARCHAR"), ("uncertainty_20d","FLOAT"),
    ]
    for col, typ in _new_cols:
        if col not in _existing:
            _conn.execute(text(f"ALTER TABLE stocks ADD COLUMN {col} {typ}"))
    if "wallet_qty" not in _existing:
        # Pre-existing holdings keep the old behaviour (fully wallet-backed).
        _conn.execute(text("ALTER TABLE stocks ADD COLUMN wallet_qty INTEGER DEFAULT 0"))
        _conn.execute(text("UPDATE stocks SET wallet_qty = qty"))
    _conn.commit()

with engine.connect() as _conn:
    _tables = {row[0] for row in _conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
    if "trading_configs" not in _tables:
        TradingConfig.__table__.create(engine)
        print("[Migration] Created trading_configs table")
    if "ticker_factors" not in _tables:
        TickerFactors.__table__.create(engine)
        print("[Migration] Created ticker_factors table")
    if "watchlist" not in _tables:
        Watchlist.__table__.create(engine)
        print("[Migration] Created watchlist table")


# ── Initialize LangGraph agent with DB access ────────────────────────────────
if AGENT_AVAILABLE:
    _init_agent(
        db_factory=lambda: SessionLocal(),
        live_price_fn=lambda t, f: get_live_price(t, f),
        risk_fn=lambda t: compute_risk_metrics(t),
    )
    print("[Agent] Initialized with DB + price + risk access.")


# ═══════════════════════════════════════════════════════════════════════════════
#  BACKGROUND ORDER POLLER
# ═══════════════════════════════════════════════════════════════════════════════

_ORDER_CHECK_INTERVAL = 120  # seconds

def _evaluate_triggers(factors: "TickerFactors", price: float, rsi: float, holding: "Stock | None"):
    """Evaluate trigger conditions and return (side, reason) or (None, '')."""
    # Buy triggers
    if factors.limit_buy_price is not None and price <= factors.limit_buy_price:
        return ("buy", f"limit_buy: price {price} <= {factors.limit_buy_price}")
    if factors.rsi_buy_below is not None and rsi <= factors.rsi_buy_below:
        return ("buy", f"rsi_buy: RSI {rsi} <= {factors.rsi_buy_below}")

    # Sell triggers (require an existing holding)
    if holding is not None:
        if factors.limit_sell_price is not None and price >= factors.limit_sell_price:
            return ("sell", f"limit_sell: price {price} >= {factors.limit_sell_price}")
        if factors.rsi_sell_above is not None and rsi >= factors.rsi_sell_above:
            return ("sell", f"rsi_sell: RSI {rsi} >= {factors.rsi_sell_above}")
        if factors.stop_loss_pct is not None:
            sl_trigger = holding.buy_price * (1.0 - factors.stop_loss_pct / 100.0)
            if price <= sl_trigger:
                return ("sell", f"stop_loss: price {price} <= {sl_trigger:.2f}")
        if factors.take_profit_pct is not None:
            tp_trigger = holding.buy_price * (1.0 + factors.take_profit_pct / 100.0)
            if price >= tp_trigger:
                return ("sell", f"take_profit: price {price} >= {tp_trigger:.2f}")

    return (None, "")


def _check_filters(side: str, factors: "TickerFactors", config: "TradingConfig",
                   price: float, qty: int, metrics: dict,
                   holding: "Stock | None", db: "Session") -> tuple:
    """Return (passed: bool, skip_reason: str)."""
    if qty <= 0:
        return (False, "qty=0")

    ai_conf = metrics.get("ai_confidence", 0.0)
    sent    = metrics.get("sentiment_strength", 0.0)

    if factors.min_ai_confidence is not None and ai_conf < factors.min_ai_confidence:
        return (False, f"ai_confidence {ai_conf} < {factors.min_ai_confidence}")
    if factors.min_sentiment_score is not None and sent < factors.min_sentiment_score:
        return (False, f"sentiment {sent} < {factors.min_sentiment_score}")

    if side == "buy":
        cost = price * qty * 1.02  # include 2% buffer for slippage/fees
        if config.virtual_cash < cost:
            return (False, f"insufficient wallet: {config.virtual_cash:.2f} < {cost:.2f}")
        # Check max_concurrent_trades
        if config.max_concurrent_trades > 0:
            held_tickers = db.query(Stock).filter(Stock.owner_id == config.user_id).count()
            if held_tickers >= config.max_concurrent_trades:
                return (False, f"max_concurrent_trades reached: {held_tickers}")
    elif side == "sell":
        if holding is None or holding.qty < qty:
            held = holding.qty if holding else 0
            return (False, f"insufficient holdings: {held} < {qty}")

    return (True, "")


def _calculate_qty(factors: "TickerFactors", price: float, wallet: float) -> int:
    """Calculate trade quantity based on capital mode settings."""
    if factors.fixed_qty is not None and factors.fixed_qty > 0:
        return factors.fixed_qty
    mode = factors.capital_mode or ""
    if mode == "percentage" and factors.capital_pct is not None:
        alloc = wallet * factors.capital_pct / 100.0
        return math.floor(alloc / price) if price > 0 else 0
    if mode == "fixed" and factors.capital_fixed is not None:
        return math.floor(factors.capital_fixed / price) if price > 0 else 0
    return 0


def _buy_into_holding(db: "Session", user_id: int, ticker: str, qty: int, price: float,
                      wallet_funded: bool, buy_date=None) -> "Stock":
    """Add qty to the user's holding (creating it if needed) at a blended average."""
    holding = db.query(Stock).filter(Stock.owner_id == user_id, Stock.ticker == ticker).first()
    if holding:
        total = holding.qty + qty
        holding.buy_price = round((holding.buy_price * holding.qty + price * qty) / total, 4)
        holding.qty = total
        if buy_date:
            holding.buy_date = buy_date
    else:
        holding = Stock(ticker=ticker, qty=qty, wallet_qty=0, buy_price=round(price, 4),
                        buy_date=buy_date or datetime.now(timezone.utc).date(), owner_id=user_id)
        db.add(holding)
    if wallet_funded:
        holding.wallet_qty = (holding.wallet_qty or 0) + qty
    return holding


def _sell_from_holding(db: "Session", holding: "Stock", qty: int) -> int:
    """Remove qty from a holding. Returns how many of the sold shares the
    wallet had paid for; only those may be credited back to the wallet."""
    funded = min(qty, holding.wallet_qty or 0)
    holding.wallet_qty = (holding.wallet_qty or 0) - funded
    if qty >= holding.qty:
        db.delete(holding)
    else:
        holding.qty -= qty
    return funded


def _execute_buy_atomic(db: "Session", config: "TradingConfig", ticker: str, qty: int, price: float):
    """Atomically deduct wallet and add/update stock holding. Raises InsufficientFunds if wallet is short."""
    db.execute(text("BEGIN IMMEDIATE"))
    # Re-read config with lock to get fresh wallet balance
    fresh_config = db.query(TradingConfig).filter(
        TradingConfig.id == config.id
    ).with_for_update().first()
    cost = round(price * qty, 4)
    if fresh_config.virtual_cash < cost:
        db.rollback()
        raise InsufficientFunds(f"Wallet {fresh_config.virtual_cash:.2f} < cost {cost:.2f}")
    fresh_config.virtual_cash = round(fresh_config.virtual_cash - cost, 4)
    _buy_into_holding(db, config.user_id, ticker, qty, price, wallet_funded=True)
    db.add(ConditionalOrder(
        user_id=config.user_id, ticker=ticker, order_type="market_buy",
        trigger_price=price, qty=qty, status="triggered",
        created_via="poller", triggered_at=datetime.now(timezone.utc),
        trigger_price_actual=price, notes=f"Agent auto-buy @ ₹{price}",
    ))
    db.commit()


def _execute_sell_atomic(db: "Session", config: "TradingConfig", ticker: str, qty: int, price: float) -> float:
    """Atomically remove/reduce stock holding and credit wallet. Returns PnL."""
    db.execute(text("BEGIN IMMEDIATE"))
    holding = db.query(Stock).filter(
        Stock.owner_id == config.user_id,
        Stock.ticker == ticker,
    ).with_for_update().first()
    if holding is None or holding.qty < qty:
        db.rollback()
        raise ValueError(f"Insufficient holdings for {ticker}: need {qty}, have {holding.qty if holding else 0}")
    pnl = round((price - holding.buy_price) * qty, 2)
    funded = _sell_from_holding(db, holding, qty)
    fresh_config = db.query(TradingConfig).filter(
        TradingConfig.id == config.id
    ).with_for_update().first()
    fresh_config.virtual_cash = round(fresh_config.virtual_cash + price * funded, 4)
    db.add(ConditionalOrder(
        user_id=config.user_id, ticker=ticker, order_type="market_sell",
        trigger_price=price, qty=qty, status="triggered",
        created_via="poller", triggered_at=datetime.now(timezone.utc),
        trigger_price_actual=price, pnl=pnl,
        notes=f"Agent auto-sell @ ₹{price}",
    ))
    db.commit()
    return pnl


def _check_and_execute_orders():
    time.sleep(10)  # wait for module to finish loading
    while True:
        try:
            now_ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))
            if now_ist.weekday() >= 5:  # Saturday=5, Sunday=6
                time.sleep(_ORDER_CHECK_INTERVAL)
                continue

            db = SessionLocal()

            # ── Part 1: Agentic TradingConfig-driven trades ───────────────────
            configs = db.query(TradingConfig).filter(
                TradingConfig.is_configured == True  # noqa: E712
            ).all()

            for config in configs:
                try:
                    all_factors = db.query(TickerFactors).filter(
                        TickerFactors.user_id == config.user_id,
                    ).all()
                    for factors in all_factors:
                        try:
                            ticker = factors.ticker

                            price = get_live_price(ticker, 0.0)
                            if price == 0.0:
                                continue

                            metrics = compute_risk_metrics(ticker)
                            rsi     = metrics.get("rsi", 50.0)

                            holding = db.query(Stock).filter(
                                Stock.owner_id == config.user_id,
                                Stock.ticker == ticker,
                            ).first()

                            side, reason = _evaluate_triggers(factors, price, rsi, holding)
                            if side is None:
                                continue

                            qty = _calculate_qty(factors, price, config.virtual_cash)
                            if side == "sell" and holding:
                                qty = holding.qty  # sell entire position

                            passed, skip_reason = _check_filters(
                                side, factors, config, price, qty, metrics, holding, db
                            )
                            if not passed:
                                print(f"[OrderBot] Skipping {side} {ticker} for user {config.user_id}: {skip_reason}")
                                continue

                            if side == "buy":
                                _execute_buy_atomic(db, config, ticker, qty, price)
                                wl_item = db.query(Watchlist).filter(
                                    Watchlist.user_id == config.user_id, Watchlist.ticker == ticker,
                                ).first()
                                if wl_item:
                                    db.delete(wl_item)
                                    db.commit()
                                print(f"[OrderBot] AUTO-BUY {qty}x {ticker} @ ₹{price} "
                                      f"for user {config.user_id} | {reason}")
                            elif side == "sell":
                                pnl = _execute_sell_atomic(db, config, ticker, qty, price)
                                print(f"[OrderBot] AUTO-SELL {qty}x {ticker} @ ₹{price} "
                                      f"for user {config.user_id} | PnL: ₹{pnl} | {reason}")

                        except InsufficientFunds as e:
                            print(f"[OrderBot] InsufficientFunds for {ticker} user {config.user_id}: {e}")
                        except Exception as e:
                            print(f"[OrderBot] Error processing agentic trade {ticker} user {config.user_id}: {e}")

                except Exception as e:
                    print(f"[OrderBot] Error processing config for user {config.user_id}: {e}")

            # ── Part 2: Legacy manual ConditionalOrders ───────────────────────
            active_orders = db.query(ConditionalOrder).filter(
                ConditionalOrder.status == "active",
                ConditionalOrder.created_via != "poller",
            ).all()

            for order in active_orders:
                try:
                    price = get_live_price(order.ticker, 0.0)
                    if price == 0.0:
                        continue

                    triggered = False
                    if order.order_type == "stop_loss" and price <= order.trigger_price:
                        triggered = True
                    elif order.order_type == "target_sell" and price >= order.trigger_price:
                        triggered = True
                    elif order.order_type == "limit_buy" and price <= order.trigger_price:
                        triggered = True

                    if not triggered:
                        continue

                    user = db.query(User).filter(User.id == order.user_id).first()
                    if not user:
                        continue

                    # Look up TradingConfig for wallet updates
                    tc = db.query(TradingConfig).filter(
                        TradingConfig.user_id == order.user_id
                    ).first()

                    if order.order_type in ("stop_loss", "target_sell"):
                        holding = db.query(Stock).filter(
                            Stock.owner_id == user.id,
                            Stock.ticker == order.ticker,
                        ).first()
                        if not holding or holding.qty < order.qty:
                            order.status = "cancelled"
                            order.notes = (order.notes or "") + " | Auto-cancelled: insufficient holdings"
                            db.commit()
                            continue

                        pnl_per   = round(price - holding.buy_price, 4)
                        total_pnl = round(pnl_per * order.qty, 2)

                        funded = _sell_from_holding(db, holding, order.qty)

                        # Credit the wallet for the shares it paid for
                        if tc:
                            tc.virtual_cash = round(tc.virtual_cash + price * funded, 4)

                        order.status = "triggered"
                        order.triggered_at = datetime.now(timezone.utc)
                        order.trigger_price_actual = price
                        order.pnl = total_pnl
                        db.commit()

                        print(f"[OrderBot] EXECUTED {order.order_type} #{order.id}: "
                              f"SOLD {order.qty}x {order.ticker} @ ₹{price} | PnL: ₹{total_pnl}")

                        if order.paired_id:
                            sibling = db.query(ConditionalOrder).filter(
                                ConditionalOrder.id == order.paired_id,
                                ConditionalOrder.status == "active",
                            ).first()
                            if sibling:
                                sibling.status = "cancelled"
                                sibling.notes = (sibling.notes or "") + " | OCO cancelled: sibling triggered"
                                db.commit()

                    elif order.order_type == "limit_buy":
                        cost = round(price * order.qty, 4)
                        if tc and tc.virtual_cash < cost:
                            order.status = "cancelled"
                            order.notes = (order.notes or "") + " | Auto-cancelled: insufficient wallet"
                            db.commit()
                            continue
                        _buy_into_holding(db, user.id, order.ticker, order.qty, price,
                                          wallet_funded=tc is not None)
                        if tc:
                            tc.virtual_cash = round(tc.virtual_cash - cost, 4)

                        order.status = "triggered"
                        order.triggered_at = datetime.now(timezone.utc)
                        order.trigger_price_actual = price
                        db.commit()

                        print(f"[OrderBot] EXECUTED limit_buy #{order.id}: "
                              f"BOUGHT {order.qty}x {order.ticker} @ ₹{price}")

                except Exception as e:
                    print(f"[OrderBot] Error processing order #{order.id}: {e}")
                    continue

            db.close()
        except Exception as e:
            print(f"[OrderBot] Poller error: {e}")

        time.sleep(_ORDER_CHECK_INTERVAL)


_order_thread = threading.Thread(target=_check_and_execute_orders, daemon=True)
_order_thread.start()
print(f"[OrderBot] Background poller started (every {_ORDER_CHECK_INTERVAL}s)")


# ── Config ────────────────────────────────────────────────────────────────────
SMTP_HOST    = os.getenv("SMTP_HOST",    "smtp.gmail.com")
SMTP_PORT    = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER    = os.getenv("SMTP_USER",    "")
SMTP_PASS    = os.getenv("SMTP_PASS",    "")
FAST2SMS_KEY = os.getenv("FAST2SMS_KEY", "")

_otp_store:       dict = {}
_phone_otp_store: dict = {}
_otp_verified:    dict = {}  # email -> expiry; lets set-password run once after a verified OTP
_phone_verified:  dict = {}  # 10-digit phone -> expiry; lets profile/verify-phone run once

# Rate limits are per email / phone and survive re-sending a code, so the
# per-code attempt cap can't be reset by requesting a new one.
_OTP_SEND_LIMIT   = 5     # codes per key per window
_OTP_FAIL_LIMIT   = 10    # wrong guesses per key per window, across all codes
_OTP_WINDOW       = timedelta(hours=1)
_OTP_COOLDOWN     = timedelta(seconds=30)
_otp_send_log: dict[str, list[datetime]] = {}
_otp_fail_log: dict[str, list[datetime]] = {}
_otp_lock = threading.Lock()


def _recent(log: dict, key: str) -> list:
    cutoff = datetime.now(timezone.utc) - _OTP_WINDOW
    events = [t for t in log.get(key, []) if t > cutoff]
    log[key] = events
    return events


def _check_otp_send(key: str) -> None:
    with _otp_lock:
        sends = _recent(_otp_send_log, key)
        now = datetime.now(timezone.utc)
        if sends and now - sends[-1] < _OTP_COOLDOWN:
            raise HTTPException(429, "Please wait a few seconds before requesting another code")
        if len(sends) >= _OTP_SEND_LIMIT or len(_recent(_otp_fail_log, key)) >= _OTP_FAIL_LIMIT:
            raise HTTPException(429, "Too many codes requested. Try again in an hour.")
        sends.append(now)


def _record_otp_failure(key: str) -> None:
    with _otp_lock:
        _recent(_otp_fail_log, key).append(datetime.now(timezone.utc))


_LOGIN_FAIL_LIMIT_EMAIL = 10   # failed logins per account per window
_LOGIN_FAIL_LIMIT_IP    = 50   # failed logins per client IP per window
_login_fail_log: dict[str, list[datetime]] = {}


def _check_login_allowed(email_key: str, ip_key: str) -> None:
    with _otp_lock:
        if (len(_recent(_login_fail_log, email_key)) >= _LOGIN_FAIL_LIMIT_EMAIL
                or len(_recent(_login_fail_log, ip_key)) >= _LOGIN_FAIL_LIMIT_IP):
            raise HTTPException(429, "Too many failed sign-in attempts. Try again later or sign in with a one-time code.")


def _record_login_failure(email_key: str, ip_key: str) -> None:
    now = datetime.now(timezone.utc)
    with _otp_lock:
        _recent(_login_fail_log, email_key).append(now)
        _recent(_login_fail_log, ip_key).append(now)


def _normalize_in_phone(raw: str) -> str:
    """'+91 98765-43210', '919876543210', '09876543210' -> '9876543210'."""
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        raise HTTPException(400, "Enter a valid 10-digit Indian mobile number")
    return digits


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _parse_device(ua: str) -> str:
    ua_lower = ua.lower()
    browser = "Unknown"
    if "chrome" in ua_lower and "edg" not in ua_lower:
        browser = "Chrome"
    elif "firefox" in ua_lower:
        browser = "Firefox"
    elif "safari" in ua_lower and "chrome" not in ua_lower:
        browser = "Safari"
    elif "edg" in ua_lower:
        browser = "Edge"
    os_name = "Unknown"
    if "windows" in ua_lower:
        os_name = "Windows"
    elif "macintosh" in ua_lower or "mac os" in ua_lower:
        os_name = "macOS"
    elif "android" in ua_lower:
        os_name = "Android"
    elif "iphone" in ua_lower or "ipad" in ua_lower:
        os_name = "iOS"
    elif "linux" in ua_lower:
        os_name = "Linux"
    return f"{browser}, {os_name}"


def _create_session(user_id: int, request: Request, db: Session) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    ua = request.headers.get("user-agent", "")
    ip = request.client.host if request.client else ""
    session = SessionModel(
        user_id=user_id, token_hash=token_hash,
        device_name=_parse_device(ua), ip_address=ip,
        is_current=True,
    )
    db.add(session)
    db.commit()
    return token


def _ensure_settings(user_id: int, db: Session) -> UserSettings:
    settings = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    if not settings:
        settings = UserSettings(user_id=user_id)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


SESSION_IDLE_TTL = timedelta(days=int(os.getenv("SESSION_IDLE_DAYS", "30")))


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid authorization header")
    token = auth_header[7:]
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    session = db.query(SessionModel).filter(
        SessionModel.token_hash == token_hash,
        SessionModel.revoked == False,
    ).first()
    if not session:
        raise HTTPException(401, "Invalid or expired session")
    now = datetime.now(timezone.utc)
    last = session.last_active_at or session.created_at
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    if last is not None and now - last > SESSION_IDLE_TTL:
        session.revoked = True
        db.commit()
        raise HTTPException(401, "Session expired. Please sign in again.")
    session.last_active_at = now
    db.commit()
    user = db.query(User).filter(User.id == session.user_id).first()
    if not user:
        raise HTTPException(401, "User not found")
    return user


def require_owner(email: str, user: User = Depends(get_current_user)) -> User:
    """Path-level guard: the session's user must own the {email} in the URL."""
    if user.email != email:
        raise HTTPException(403, "Not allowed to access another user's data")
    return user


def _optional_user(request: Request, db: Session) -> "User | None":
    try:
        return get_current_user(request, db)
    except HTTPException:
        return None


# ── Password hashing (stdlib PBKDF2) ─────────────────────────────────────────
_PBKDF2_ITERS = 600_000
_OTP_MAX_ATTEMPTS = 5


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), _PBKDF2_ITERS).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERS}${salt}${digest}"


def _verify_password(password: str, stored: "str | None") -> bool:
    if not stored:
        return False
    if stored.startswith("pbkdf2_sha256$"):
        _, iters, salt, digest = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iters)).hex()
        return hmac.compare_digest(calc, digest)
    return False  # legacy plaintext rows are hashed at startup; anything else is invalid


def _hash_legacy_passwords() -> None:
    """Older databases stored plaintext passwords. Hash them once at startup
    so the login path never has to compare plaintext."""
    db = SessionLocal()
    try:
        legacy = db.query(User).filter(
            User.password.isnot(None), ~User.password.startswith("pbkdf2_sha256$")
        ).all()
        for u in legacy:
            u.password = _hash_password(u.password)
        if legacy:
            db.commit()
            print(f"[Migration] Hashed {len(legacy)} legacy plaintext password(s)")
    finally:
        db.close()


_hash_legacy_passwords()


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
    import re  as _re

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


# ── Email OTP helper ──────────────────────────────────────────────────────────

def _send_otp_email(to_email: str, otp: str):
    if not SMTP_USER or not SMTP_PASS:
        print(f"[OTP] Email:{to_email}  Code:{otp}  (set SMTP_USER/SMTP_PASS for real delivery)")
        return
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"{otp} — Your FINVY Verification Code"
        msg["From"]    = f"FINVY <{SMTP_USER}>"
        msg["To"]      = to_email
        msg.attach(MIMEText(f"Your FINVY code: {otp}\nExpires in 10 minutes.", "plain"))
        msg.attach(MIMEText(f"""
<div style="font-family:system-ui;max-width:480px;margin:0 auto;padding:40px 24px;
            background:#0a0a0f;color:#f0f0f8;border-radius:16px;">
  <h1 style="font-size:32px;font-weight:900;margin:0 0 4px;">FINVY</h1>
  <p style="font-size:15px;color:rgba(255,255,255,.6);margin:24px 0;">
    Your one-time verification code:
  </p>
  <div style="background:rgba(34,211,238,.08);border:1px solid rgba(34,211,238,.25);
              border-radius:12px;padding:24px;text-align:center;margin-bottom:24px;">
    <span style="font-size:42px;font-weight:900;font-family:monospace;
                 letter-spacing:.12em;color:#22d3ee;">{otp}</span>
  </div>
  <p style="font-size:13px;color:rgba(255,255,255,.35);">
    Expires in <strong>10 minutes</strong>.
  </p>
</div>
        """, "html"))
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as s:
            s.ehlo()
            s.starttls()
            s.login(SMTP_USER, SMTP_PASS)
            s.sendmail(SMTP_USER, to_email, msg.as_string())
        print(f"[OTP] ✅ Email sent to {to_email}")
    except smtplib.SMTPAuthenticationError:
        print(f"[OTP] ❌ Gmail auth failed — use App Password. Fallback OTP:{otp}")
    except Exception as e:
        print(f"[OTP] ❌ {e}  Fallback OTP:{otp}")


# ── SMS OTP helper ────────────────────────────────────────────────────────────

def _send_otp_sms(phone: str, otp: str):
    pc = phone.strip().lstrip("+").lstrip("91").lstrip("0").strip()
    if not pc.isdigit() or len(pc) != 10:
        print(f"[SMS] ❌ Invalid number: {phone}")
        return
    if not FAST2SMS_KEY:
        print(f"[SMS] Phone:+91{pc}  OTP:{otp}  (set FAST2SMS_KEY for real delivery)")
        return
    try:
        r = req_lib.post(
            "https://www.fast2sms.com/dev/bulkV2",
            headers={"authorization": FAST2SMS_KEY, "Content-Type": "application/json"},
            json={
                "route":    "q",
                "message":  f"Your FINVY code is {otp}. Valid 10 min. Do not share.",
                "language": "english",
                "flash":    0,
                "numbers":  pc,
            },
            timeout=10,
        )
        d = r.json()
        print(f"[SMS] {'✅' if d.get('return') else '❌'} +91{pc}: {d}")
    except Exception as e:
        print(f"[SMS] ❌ {e}  OTP:{otp}")


# ── Pydantic models ───────────────────────────────────────────────────────────

class StockAdd(BaseModel):
    ticker:    str
    qty:       int
    buy_price: float
    buy_date:  Optional[str] = None

class StockBuyMore(BaseModel):
    ticker:    str
    qty:       int
    buy_price: float
    buy_date:  Optional[str] = None

class StockSell(BaseModel):
    ticker:     str
    qty:        int
    sell_price: float

class RLHFFeedback(BaseModel):
    ticker:          str
    prediction:      Optional[float] = None
    user_feedback:   str
    error_pct:       Optional[float] = 0.0
    comment:         Optional[str]   = None

class ChatMessage(BaseModel):
    query:   str
    history: list[dict] = []

class OTPRequest(BaseModel):
    email: str

class OTPVerify(BaseModel):
    email: str
    otp:   str

class PhoneOTPRequest(BaseModel):
    phone: str

class PhoneOTPVerify(BaseModel):
    phone: str
    otp:   str

class LoginRequest(BaseModel):
    email:    str
    password: str

class SetPassword(BaseModel):
    email:    str
    password: str

class ProfileSave(BaseModel):
    email:      str
    full_name:  Optional[str]       = None
    phone:      Optional[str]       = None
    dob:        Optional[str]       = None
    city:       Optional[str]       = None
    experience: Optional[str]       = None
    style:      Optional[List[str]] = None
    risk:       Optional[int]       = None
    goal:       Optional[List[str]] = None
    capital:    Optional[str]       = None
    bio:        Optional[str]       = None
    avatar_url: Optional[str]       = None

class DeleteAccount(BaseModel):
    email:    str
    password: str

class InsiderInfoInput(BaseModel):
    ticker:      str
    news_text:   str
    user_weight: float = 0.8

class OrderCreate(BaseModel):
    ticker:        str
    order_type:    str   # limit_buy, stop_loss, target_sell
    trigger_price: float
    qty:           int
    paired_order:  Optional[dict] = None  # for bracket/OCO: {trigger_price, order_type, qty}
    notes:         Optional[str]  = None
    created_via:   str = "manual"

class ChatOrderRequest(BaseModel):
    message: str

class TradingConfigCreate(BaseModel):
    virtual_cash: float
    max_concurrent_trades: int

class TickerFactorsUpdate(BaseModel):
    rsi_buy_below: Optional[float] = None
    rsi_sell_above: Optional[float] = None
    limit_buy_price: Optional[float] = None
    limit_sell_price: Optional[float] = None
    min_sentiment_score: Optional[float] = None
    min_ai_confidence: Optional[float] = None
    take_profit_pct: Optional[float] = None
    stop_loss_pct: Optional[float] = None
    trailing_stop_pct: Optional[float] = None
    capital_mode: Optional[str] = None
    capital_pct: Optional[float] = None
    capital_fixed: Optional[float] = None
    fixed_qty: Optional[int] = None

class WalletUpdate(BaseModel):
    amount: float

class SettingsUpdate(BaseModel):
    language: Optional[str] = None
    theme: Optional[str] = None
    currency_format: Optional[str] = None
    number_format: Optional[str] = None
    default_chart_period: Optional[str] = None
    notif_email_orders: Optional[bool] = None
    notif_email_weekly: Optional[bool] = None
    notif_push_enabled: Optional[bool] = None
    notif_inapp_enabled: Optional[bool] = None


# ═══════════════════════════════════════════════════════════════════════════════
#  GOOGLE OAUTH ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/auth/google/login")
async def google_login():
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        raise HTTPException(503, "Google OAuth credentials missing in .env")
    params = {
        "client_id":     GOOGLE_CLIENT_ID,
        "redirect_uri":  GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope":         "openid email profile",
        "state":         _make_state(),
        "access_type":   "online",
        "prompt":        "select_account",
    }
    return RedirectResponse(
        "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)
    )


@app.get("/api/auth/me")
def auth_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    settings = _ensure_settings(user.id, db)
    return {
        "email":         user.email,
        "display_name":  user.display_name or "",
        "avatar_url":    user.avatar_url or "",
        "auth_provider": user.auth_provider,
        "profile": {
            "full_name":  profile.full_name if profile else "",
            "phone":      profile.phone if profile else "",
            "experience": profile.experience if profile else "",
        } if profile else None,
        "settings": {
            "language":            settings.language,
            "theme":               settings.theme,
            "currency_format":     settings.currency_format,
            "number_format":       settings.number_format,
            "default_chart_period": settings.default_chart_period,
            "notif_email_orders":  settings.notif_email_orders,
            "notif_email_weekly":  settings.notif_email_weekly,
            "notif_push_enabled":  settings.notif_push_enabled,
            "notif_inapp_enabled": settings.notif_inapp_enabled,
        },
    }


@app.get("/api/auth/sessions")
def list_sessions(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_token = request.headers.get("authorization", "")[7:]
    current_hash = hashlib.sha256(auth_token.encode()).hexdigest()
    sessions = db.query(SessionModel).filter(
        SessionModel.user_id == user.id,
    ).order_by(SessionModel.created_at.desc()).limit(20).all()
    return [{
        "id":             s.id,
        "device_name":    s.device_name,
        "ip_address":     s.ip_address,
        "created_at":     s.created_at.isoformat() if s.created_at else None,
        "last_active_at": s.last_active_at.isoformat() if s.last_active_at else None,
        "is_current":     s.token_hash == current_hash,
        "revoked":        s.revoked,
    } for s in sessions]


@app.delete("/api/auth/sessions/{session_id}")
def revoke_session(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = db.query(SessionModel).filter(
        SessionModel.id == session_id,
        SessionModel.user_id == user.id,
        SessionModel.revoked == False,
    ).first()
    if not session:
        raise HTTPException(404, "Session not found")
    session.revoked = True
    db.commit()
    return {"status": "revoked"}


@app.post("/api/auth/sessions/revoke-others")
def revoke_other_sessions(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_token = request.headers.get("authorization", "")[7:]
    current_hash = hashlib.sha256(auth_token.encode()).hexdigest()
    db.query(SessionModel).filter(
        SessionModel.user_id == user.id,
        SessionModel.token_hash != current_hash,
        SessionModel.revoked == False,
    ).update({"revoked": True})
    db.commit()
    return {"status": "revoked_others"}


@app.post("/api/auth/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_token = request.headers.get("authorization", "")[7:]
    current_hash = hashlib.sha256(auth_token.encode()).hexdigest()
    session = db.query(SessionModel).filter(SessionModel.token_hash == current_hash).first()
    if session:
        session.revoked = True
        db.commit()
    return {"status": "logged_out"}


@app.get("/api/settings")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _ensure_settings(user.id, db)
    return {
        "language":             s.language,
        "theme":                s.theme,
        "currency_format":      s.currency_format,
        "number_format":        s.number_format,
        "default_chart_period": s.default_chart_period,
        "notif_email_orders":   s.notif_email_orders,
        "notif_email_weekly":   s.notif_email_weekly,
        "notif_push_enabled":   s.notif_push_enabled,
        "notif_inapp_enabled":  s.notif_inapp_enabled,
    }


@app.put("/api/settings")
def update_settings(body: SettingsUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _ensure_settings(user.id, db)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(s, field, value)
    db.commit()
    return {"status": "updated"}


@app.get("/api/auth/google/callback")
async def google_callback(
    request: Request,
    code:  str = "",
    state: str = "",
    error: str = "",
    db:    Session = Depends(get_db),
):
    if error:
        return RedirectResponse(f"{FRONTEND_URL}?oauth_error={error}")
    if not _verify_state(state):
        return RedirectResponse(f"{FRONTEND_URL}?oauth_error=invalid_state")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            token_res = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code":          code,
                    "client_id":     GOOGLE_CLIENT_ID,
                    "client_secret": GOOGLE_CLIENT_SECRET,
                    "redirect_uri":  GOOGLE_REDIRECT_URI,
                    "grant_type":    "authorization_code",
                },
            )
            token_res.raise_for_status()
            tokens = token_res.json()
            userinfo_res = await client.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {tokens['access_token']}"},
            )
            userinfo_res.raise_for_status()
            user_info = userinfo_res.json()
    except Exception:
        return RedirectResponse(f"{FRONTEND_URL}?oauth_error=token_exchange_failed")

    google_id    = user_info["sub"]
    email        = user_info["email"]
    display_name = user_info.get("name", "")
    avatar_url   = user_info.get("picture", "")

    is_new_user = False
    user = db.query(User).filter(User.google_id == google_id).first()
    if not user:
        user = db.query(User).filter(User.email == email).first()
        if user:
            user.google_id     = google_id
            user.auth_provider = "google"
            if not user.avatar_url:
                user.avatar_url   = avatar_url
            if not user.display_name:
                user.display_name = display_name
        else:
            is_new_user = True
            user = User(
                email=email, google_id=google_id, display_name=display_name,
                avatar_url=avatar_url, auth_provider="google",
            )
            db.add(user)
            db.flush()
            db.add(Profile(user_id=user.id, full_name=display_name, avatar_url=avatar_url))
    db.commit()
    token = _create_session(user.id, request, db)
    _ensure_settings(user.id, db)
    redirect_url = (
        f"{FRONTEND_URL}/"
        f"?token={token}"
        f"&email={quote(email)}"
        f"&is_new_user={'true' if is_new_user else 'false'}"
        f"&oauth_provider=google"
        f"&oauth_name={quote(display_name)}"
    )
    return RedirectResponse(redirect_url)


@app.get("/api/auth/google/status")
def google_status():
    return {"configured": bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)}


# ═══════════════════════════════════════════════════════════════════════════════
#  MARKET ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/market-status")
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

@app.get("/api/market-overview")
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


@app.get("/api/pressure/{ticker:path}")
def get_buy_sell_pressure(ticker: str):
    return compute_buy_sell_pressure(ticker)


# ═══════════════════════════════════════════════════════════════════════════════
#  AUTH ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/login")
def login(user: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email_key = f"login:{user.email.strip().lower()}"
    ip_key    = f"login-ip:{request.client.host if request.client else ''}"
    _check_login_allowed(email_key, ip_key)
    db_user = db.query(User).filter(User.email == user.email).first()
    if not db_user:
        _record_login_failure(email_key, ip_key)
        raise HTTPException(401, "Invalid credentials")
    if db_user.password is None:
        raise HTTPException(401, "This account uses Google Sign-In.")
    if not _verify_password(user.password, db_user.password):
        _record_login_failure(email_key, ip_key)
        raise HTTPException(401, "Invalid credentials")
    token = _create_session(db_user.id, request, db)
    _ensure_settings(db_user.id, db)
    return {
        "token":         token,
        "email":         db_user.email,
        "display_name":  db_user.display_name or "",
        "avatar_url":    db_user.avatar_url or "",
        "auth_provider": db_user.auth_provider,
    }


@app.post("/api/auth/send-otp")
def send_otp(body: OTPRequest, db: Session = Depends(get_db)):
    _check_otp_send(f"email:{body.email.strip().lower()}")
    otp     = str(secrets.randbelow(900000) + 100000)
    expires = datetime.now(timezone.utc) + timedelta(minutes=10)
    _otp_store[body.email] = {"otp": otp, "expires": expires, "attempts": 0}
    _send_otp_email(body.email, otp)
    existing = db.query(User).filter(User.email == body.email).first()
    return {"status": "sent", "is_new_user": existing is None}


@app.post("/api/auth/verify-otp")
def verify_otp(body: OTPVerify, request: Request, db: Session = Depends(get_db)):
    record = _otp_store.get(body.email)
    if not record:
        raise HTTPException(400, "No OTP requested for this email")
    if datetime.now(timezone.utc) > record["expires"]:
        del _otp_store[body.email]
        raise HTTPException(400, "OTP expired — please request a new one")
    if not hmac.compare_digest(record["otp"], body.otp.strip()):
        _record_otp_failure(f"email:{body.email.strip().lower()}")
        record["attempts"] = record.get("attempts", 0) + 1
        if record["attempts"] >= _OTP_MAX_ATTEMPTS:
            del _otp_store[body.email]
            raise HTTPException(400, "Too many incorrect attempts — please request a new code")
        raise HTTPException(400, "Incorrect code — please try again")
    del _otp_store[body.email]
    _otp_verified[body.email] = datetime.now(timezone.utc) + timedelta(minutes=10)
    existing = db.query(User).filter(User.email == body.email).first()
    if existing:
        token = _create_session(existing.id, request, db)
        _ensure_settings(existing.id, db)
        return {"status": "verified", "is_new_user": False, "token": token, "email": body.email}
    return {"status": "verified", "is_new_user": True, "token": None}


@app.post("/api/auth/set-password")
def set_password(body: SetPassword, request: Request, db: Session = Depends(get_db)):
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    verified_until = _otp_verified.pop(body.email, None)
    if not (verified_until and verified_until > datetime.now(timezone.utc)):
        session_user = _optional_user(request, db)
        if not session_user or session_user.email != body.email:
            raise HTTPException(403, "Verify your email with a one-time code first")
    existing = db.query(User).filter(User.email == body.email).first()
    if existing:
        existing.password = _hash_password(body.password)
        db.commit()
        return {"status": "updated"}
    new_user = User(email=body.email, password=_hash_password(body.password))
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    db.add(Profile(user_id=new_user.id))
    db.commit()
    return {"status": "created"}


@app.post("/api/auth/send-phone-otp")
def send_phone_otp(body: PhoneOTPRequest):
    pc = _normalize_in_phone(body.phone)
    _check_otp_send(f"phone:{pc}")
    otp = str(secrets.randbelow(900000) + 100000)
    _phone_otp_store[pc] = {"otp": otp, "expires": datetime.now(timezone.utc) + timedelta(minutes=10), "attempts": 0}
    _send_otp_sms(pc, otp)
    return {"status": "sent"}


@app.post("/api/auth/verify-phone-otp")
def verify_phone_otp(body: PhoneOTPVerify):
    pc = _normalize_in_phone(body.phone)
    record = _phone_otp_store.get(pc)
    if not record:
        raise HTTPException(400, "No OTP requested for this number")
    if datetime.now(timezone.utc) > record["expires"]:
        del _phone_otp_store[pc]
        raise HTTPException(400, "OTP expired — please request a new one")
    if not hmac.compare_digest(record["otp"], body.otp.strip()):
        _record_otp_failure(f"phone:{pc}")
        record["attempts"] = record.get("attempts", 0) + 1
        if record["attempts"] >= _OTP_MAX_ATTEMPTS:
            del _phone_otp_store[pc]
            raise HTTPException(400, "Too many incorrect attempts — please request a new code")
        raise HTTPException(400, "Incorrect code — please try again")
    del _phone_otp_store[pc]
    _phone_verified[pc] = datetime.now(timezone.utc) + timedelta(minutes=10)
    return {"status": "verified", "phone": f"+91{pc}"}


@app.post("/api/auth/profile")
def save_profile(body: ProfileSave, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.email != body.email:
        raise HTTPException(403, "Not allowed to edit another user's profile")
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    if not profile:
        profile = Profile(user_id=user.id)
        db.add(profile)
    for attr in ['full_name', 'phone', 'dob', 'city', 'experience', 'capital', 'bio', 'avatar_url']:
        v = getattr(body, attr)
        if v is not None:
            setattr(profile, attr, v)
    if body.style is not None:
        profile.style = json.dumps(body.style)
    if body.risk is not None:
        profile.risk = body.risk
    if body.goal is not None:
        profile.goal = json.dumps(body.goal)
    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "saved"}


@app.post("/api/auth/profile/verify-phone")
def mark_phone_verified(body: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    email = body.get("email")
    phone = body.get("phone")
    if not email or not phone:
        raise HTTPException(400, "email and phone required")
    if user.email != email:
        raise HTTPException(403, "Not allowed to edit another user's profile")
    pc = _normalize_in_phone(phone)
    verified_until = _phone_verified.pop(pc, None)
    if not (verified_until and verified_until > datetime.now(timezone.utc)):
        raise HTTPException(403, "Verify this number with a one-time code first")
    phone = f"+91{pc}"
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    if not profile:
        profile = Profile(user_id=user.id)
        db.add(profile)
    profile.phone          = phone
    profile.phone_verified = phone
    profile.updated_at     = datetime.now(timezone.utc)
    db.commit()
    return {"status": "phone_verified", "phone": phone}


@app.get("/api/auth/profile/{email}", dependencies=[Depends(require_owner)])
def get_profile(email: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    p    = db.query(Profile).filter(Profile.user_id == user.id).first()
    base = {
        "email":          email,
        "auth_provider":  user.auth_provider,
        "full_name":      None,
        "phone":          None,
        "phone_verified": None,
        "dob":            None,
        "city":           None,
        "experience":     None,
        "style":          [],
        "risk":           40,
        "goal":           [],
        "capital":        None,
        "bio":            None,
        "avatar_url":     user.avatar_url,
        "updated_at":     None,
    }
    if not p:
        return base
    return {
        **base,
        "full_name":      p.full_name,
        "phone":          p.phone,
        "phone_verified": p.phone_verified,
        "dob":            p.dob,
        "city":           p.city,
        "experience":     p.experience,
        "style":          json.loads(p.style or "[]"),
        "risk":           p.risk,
        "goal":           json.loads(p.goal or "[]"),
        "capital":        p.capital,
        "bio":            p.bio,
        "avatar_url":     p.avatar_url or user.avatar_url,
        "updated_at":     p.updated_at.isoformat() if p.updated_at else None,
    }


@app.post("/api/auth/delete-account")
def delete_account(body: DeleteAccount, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.email != body.email:
        raise HTTPException(403, "Not allowed to delete another user's account")
    if user.password is not None and not _verify_password(body.password, user.password):
        raise HTTPException(401, "Incorrect password — account not deleted")
    db.query(Stock).filter(Stock.owner_id == user.id).delete()
    db.query(Profile).filter(Profile.user_id == user.id).delete()
    db.delete(user)
    db.commit()
    return {"status": "deleted", "email": body.email}


# ═══════════════════════════════════════════════════════════════════════════════
#  PORTFOLIO ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/portfolio/{email}", dependencies=[Depends(require_owner)])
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


@app.post("/api/portfolio/{email}/add", dependencies=[Depends(require_owner)])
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


@app.post("/api/portfolio/{email}/buy-more", dependencies=[Depends(require_owner)])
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


@app.post("/api/portfolio/{email}/sell", dependencies=[Depends(require_owner)])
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


@app.delete("/api/portfolio/{email}/remove/{stock_id}", dependencies=[Depends(require_owner)])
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


@app.post("/api/portfolio/{email}/analyze/{stock_id}", dependencies=[Depends(require_owner)])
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

@app.post("/api/portfolio/{email}/insider-prediction/{stock_id}", dependencies=[Depends(require_owner)])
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


# ═══════════════════════════════════════════════════════════════════════════════
#  RLHF ROUTE
# ═══════════════════════════════════════════════════════════════════════════════

# direction the 1-day median should move: too high -> down, too low -> up
_RLHF_DIRECTION = {"TOO_HIGH": -1, "TOO_LOW": 1, "FAIR": 0, "CORRECT": 0}


@app.post("/api/rlhf")
def submit_rlhf(feedback: RLHFFeedback, user: User = Depends(get_current_user)):
    label = feedback.user_feedback.upper()
    if label not in _RLHF_DIRECTION:
        raise HTTPException(400, "user_feedback must be TOO_HIGH, FAIR or TOO_LOW")
    direction = _RLHF_DIRECTION[label]
    # Weight is computed here, never taken from the client (same formula the
    # feedback panel displays).
    ep = max(0.0, min(100.0, float(feedback.error_pct or 0)))
    weight = round(max(0.05, 1.0 - ep / 100.0), 4)
    print(f"[RLHF] {feedback.ticker} | {label} | user={user.id} | w={weight:.4f}")
    try:
        req_lib.post(
            f"{AI_ENGINE_URL}/api/rlhf-internal",
            json={"ticker": feedback.ticker, "prediction": feedback.prediction,
                  "weighted_reward": weight, "direction": direction,
                  "comment": feedback.comment},
            timeout=5,
        )
    except Exception:
        pass
    return {"status": "received", "direction": label, "weighted_reward": weight}


# ═══════════════════════════════════════════════════════════════════════════════
#  RAG ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/rag/ingest/{ticker:path}")
def rag_ingest(ticker: str, background_tasks: BackgroundTasks,
               user: User = Depends(get_current_user)):
    if not RAG_AVAILABLE:
        raise HTTPException(503, "RAG modules not installed.")
    background_tasks.add_task(_run_ingestion, ticker, compute_risk_metrics(ticker))
    return {"status": "ingestion_started", "ticker": ticker}


@app.get("/api/rag/status/{ticker:path}")
def rag_status(ticker: str, user: User = Depends(get_current_user)):
    if not RAG_AVAILABLE:
        return {"ready": False, "reason": "rag_not_installed", "chunks": 0, "qdrant_cloud": False}
    if not is_qdrant_cloud_reachable():
        return {"ready": False, "reason": "qdrant_cloud_unreachable", "chunks": 0, "qdrant_cloud": False}
    stats = get_collection_stats(ticker)
    return {
        "ready":        stats["points"] > 0,
        "chunks":       stats["points"],
        "qdrant_cloud": True,
        "reason":       "ok" if stats["points"] > 0 else "no_context_yet",
        "collection":   stats.get("collection", ""),
    }


class AgentChatMessage(BaseModel):
    query:   str
    history: list[dict] = []
    email:   str = ""


@app.post("/api/rag/chat/{ticker:path}")
def rag_chat_endpoint(ticker: str, body: ChatMessage, user: User = Depends(get_current_user)):
    if not RAG_AVAILABLE:
        raise HTTPException(503, "RAG modules not installed.")
    if not body.query.strip():
        raise HTTPException(400, "Query cannot be empty.")
    try:
        return rag_chat(ticker=ticker, query=body.query.strip(), history=body.history)
    except Exception as e:
        raise HTTPException(500, f"Chat engine error: {str(e)}")


@app.post("/api/agent/chat/{ticker:path}")
def agent_chat_endpoint(ticker: str, body: AgentChatMessage, user: User = Depends(get_current_user)):
    if not AGENT_AVAILABLE:
        raise HTTPException(503, "Agent not available.")
    if not body.query.strip():
        raise HTTPException(400, "Query cannot be empty.")
    if not body.email:
        raise HTTPException(400, "Email required for agent chat.")
    if user.email != body.email:
        raise HTTPException(403, "Not allowed to trade for another user")
    try:
        return agent_chat(
            ticker=ticker, email=body.email,
            query=body.query.strip(), history=body.history,
        )
    except Exception as e:
        print(f"[Agent] Chat error: {e}")
        raise HTTPException(500, f"Agent error: {str(e)}")


# ═══════════════════════════════════════════════════════════════════════════════
#  CONDITIONAL ORDER ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/orders/{email}/create", dependencies=[Depends(require_owner)])
def create_order(email: str, body: OrderCreate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    if body.order_type not in ("stop_loss", "target_sell", "limit_buy"):
        raise HTTPException(400, "order_type must be stop_loss, target_sell, or limit_buy")
    if body.qty <= 0:
        raise HTTPException(400, "qty must be positive")

    norm = body.ticker.upper()
    if not norm.endswith(".NS") and not norm.endswith(".BO"):
        norm = norm + ".NS"
    curr = get_live_price(norm, 0.0)

    if body.order_type in ("stop_loss", "target_sell"):
        holding = db.query(Stock).filter(Stock.owner_id == user.id, Stock.ticker == norm).first()
        if not holding:
            raise HTTPException(400, f"You don't hold {norm}")
        if body.qty > holding.qty:
            raise HTTPException(400, f"You only hold {holding.qty} of {norm}")

    order = ConditionalOrder(
        user_id=user.id, ticker=norm, order_type=body.order_type,
        trigger_price=body.trigger_price, qty=body.qty,
        notes=body.notes, created_via=body.created_via, status="active",
    )
    db.add(order)
    db.flush()

    if body.paired_order and body.order_type in ("stop_loss", "target_sell"):
        p = body.paired_order
        sibling = ConditionalOrder(
            user_id=user.id, ticker=norm,
            order_type=p.get("order_type", "target_sell" if body.order_type == "stop_loss" else "stop_loss"),
            trigger_price=p["trigger_price"], qty=p.get("qty", body.qty),
            notes=f"OCO pair with #{order.id}", created_via=body.created_via,
            status="active", paired_id=order.id,
        )
        db.add(sibling)
        db.flush()
        order.paired_id = sibling.id

    db.commit()
    return {
        "status": "created", "order_id": order.id,
        "ticker": norm, "order_type": body.order_type,
        "trigger_price": body.trigger_price, "qty": body.qty,
        "current_price": curr,
    }


@app.get("/api/orders/{email}", dependencies=[Depends(require_owner)])
def get_orders(email: str, status: str = "active", db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    query = db.query(ConditionalOrder).filter(ConditionalOrder.user_id == user.id)
    if status != "all":
        query = query.filter(ConditionalOrder.status == status)
    orders = query.order_by(ConditionalOrder.created_at.desc()).all()
    return [{
        "id": o.id, "ticker": o.ticker, "order_type": o.order_type,
        "trigger_price": o.trigger_price, "qty": o.qty, "status": o.status,
        "paired_id": o.paired_id, "notes": o.notes, "created_via": o.created_via,
        "created_at": o.created_at.isoformat() if o.created_at else None,
        "triggered_at": o.triggered_at.isoformat() if o.triggered_at else None,
        "trigger_price_actual": o.trigger_price_actual, "pnl": o.pnl,
    } for o in orders]


@app.delete("/api/orders/{email}/{order_id}", dependencies=[Depends(require_owner)])
def cancel_order_endpoint(email: str, order_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    order = db.query(ConditionalOrder).filter(
        ConditionalOrder.id == order_id,
        ConditionalOrder.user_id == user.id,
        ConditionalOrder.status == "active",
    ).first()
    if not order:
        raise HTTPException(404, "Active order not found")
    order.status = "cancelled"
    if order.paired_id:
        sibling = db.query(ConditionalOrder).filter(
            ConditionalOrder.id == order.paired_id,
            ConditionalOrder.status == "active",
        ).first()
        if sibling:
            sibling.status = "cancelled"
    db.commit()
    return {"status": "cancelled", "order_id": order_id}


# ═══════════════════════════════════════════════════════════════════════════════
#  TRADING CONFIG & WALLET ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/trading-config/{email}", dependencies=[Depends(require_owner)])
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


@app.post("/api/trading-config/{email}/setup", dependencies=[Depends(require_owner)])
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


@app.get("/api/trading-config/{email}/factors/{ticker:path}", dependencies=[Depends(require_owner)])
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


@app.put("/api/trading-config/{email}/factors/{ticker:path}", dependencies=[Depends(require_owner)])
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


@app.get("/api/wallet/{email}", dependencies=[Depends(require_owner)])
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


@app.put("/api/wallet/{email}", dependencies=[Depends(require_owner)])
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


@app.post("/api/trading-config/{email}/dismiss-review", dependencies=[Depends(require_owner)])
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


# ═══════════════════════════════════════════════════════════════════════════════
#  WATCHLIST
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/watchlist/{email}", dependencies=[Depends(require_owner)])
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


@app.post("/api/watchlist/{email}", dependencies=[Depends(require_owner)])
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


@app.delete("/api/watchlist/{email}/{ticker:path}", dependencies=[Depends(require_owner)])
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

@app.post("/api/watchlist/{email}/analyze/{ticker:path}", dependencies=[Depends(require_owner)])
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


# ═══════════════════════════════════════════════════════════════════════════════
#  MODEL STATUS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/model/status")
def model_status():
    ckpt = os.path.join(_MODEL_DIR, "models", "finvy_final.pt")
    return {
        "model_runs_in":      "ai-engine",
        "checkpoint":         ckpt,
        "checkpoint_exists":  os.path.exists(ckpt),
        "agent_available":    AGENT_AVAILABLE,
    }


# ═══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)