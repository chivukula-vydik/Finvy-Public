import os
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    text,
)
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker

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


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
