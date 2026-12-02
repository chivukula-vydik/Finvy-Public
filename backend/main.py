"""
Finvy API entry point: builds the FastAPI app, wires routers and starts
background work. The code lives in the api/ package:

  api/config.py        environment and service URLs
  api/db.py            SQLAlchemy models, migrations, get_db
  api/security.py      sessions, OTP, password hashing, rate limits
  api/market.py        prices, risk metrics, prediction helpers
  api/trading.py       order bot and the wallet ledger
  api/schemas.py       request bodies
  api/routes/*.py      HTTP routes
"""
import os
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.db import SessionLocal
from api.integrations import AGENT_AVAILABLE
from api.market import compute_risk_metrics, get_live_price
from api.routes import ai, auth, market, orders, portfolio, trading_config, watchlist
from api.security import _hash_legacy_passwords
from api.trading import _ORDER_CHECK_INTERVAL, _check_and_execute_orders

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

for module in (auth, market, portfolio, ai, orders, trading_config, watchlist):
    app.include_router(module.router)

_hash_legacy_passwords()

if AGENT_AVAILABLE:
    from rag.agent import init_agent

    init_agent(
        db_factory=lambda: SessionLocal(),
        live_price_fn=lambda t, f: get_live_price(t, f),
        risk_fn=lambda t: compute_risk_metrics(t),
    )
    print("[Agent] Initialized with DB + price + risk access.")

_order_thread = threading.Thread(target=_check_and_execute_orders, daemon=True)
_order_thread.start()
print(f"[OrderBot] Background poller started (every {_ORDER_CHECK_INTERVAL}s)")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
