from typing import List, Optional

from pydantic import BaseModel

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
