"""The virtual wallet must only pay out for shares it paid for."""
import secrets

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def ctx():
    from main import app
    from api.security import _otp_store
    client = TestClient(app)
    email = f"wallet_{secrets.token_hex(4)}@test.com"
    client.post("/api/auth/send-otp", json={"email": email})
    client.post("/api/auth/verify-otp", json={"email": email, "otp": _otp_store[email]["otp"]})
    client.post("/api/auth/set-password", json={"email": email, "password": "Test1234!"})
    token = client.post("/api/login", json={"email": email, "password": "Test1234!"}).json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    assert client.post(f"/api/trading-config/{email}/setup", headers=h,
                       json={"virtual_cash": 10_000, "max_concurrent_trades": 5}).status_code == 200
    return client, email, h


def _state(email, ticker="TCS.NS"):
    from api.db import SessionLocal, Stock, TradingConfig, User
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        tc = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
        st = db.query(Stock).filter(Stock.owner_id == user.id, Stock.ticker == ticker).first()
        return tc, st, (st.qty if st else 0), (st.wallet_qty if st else 0), tc.virtual_cash
    finally:
        db.close()


def _bot(fn, email, *args):
    from api import trading
    from api.db import SessionLocal, TradingConfig, User
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        tc = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
        return getattr(trading, fn)(db, tc, *args)
    finally:
        db.close()


def test_bot_sell_of_manual_holding_does_not_mint_cash(ctx):
    client, email, h = ctx
    client.post(f"/api/portfolio/{email}/add", headers=h,
                json={"ticker": "TCS.NS", "qty": 10, "buy_price": 100})
    _bot("_execute_sell_atomic", email, "TCS.NS", 5, 200.0)
    *_, qty, wqty, cash = _state(email)
    assert (qty, wqty, cash) == (5, 0, 10_000)


def test_wallet_funded_shares_are_credited_on_any_sell(ctx):
    client, email, h = ctx
    client.post(f"/api/portfolio/{email}/add", headers=h,
                json={"ticker": "TCS.NS", "qty": 10, "buy_price": 100})
    _bot("_execute_buy_atomic", email, "TCS.NS", 4, 100.0)
    *_, qty, wqty, cash = _state(email)
    assert (qty, wqty, cash) == (14, 4, 9_600)

    res = client.post(f"/api/portfolio/{email}/sell", headers=h,
                      json={"ticker": "TCS.NS", "qty": 6, "sell_price": 150})
    assert res.json()["wallet_credited"] == 600
    *_, qty, wqty, cash = _state(email)
    assert (qty, wqty, cash) == (8, 0, 10_200)


def test_bot_buy_rejected_when_wallet_short(ctx):
    from api.trading import InsufficientFunds
    _, email, _ = ctx
    with pytest.raises(InsufficientFunds):
        _bot("_execute_buy_atomic", email, "TCS.NS", 1000, 100.0)
