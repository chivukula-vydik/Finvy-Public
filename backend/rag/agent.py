"""Minimal agentic chat: detects buy/sell/order intent and executes via injected DB."""
import os, re, json, requests
from rag.chat_engine import chat as rag_chat

_db_factory = None
_live_price_fn = None
_risk_fn = None

def init_agent(db_factory, live_price_fn, risk_fn):
    global _db_factory, _live_price_fn, _risk_fn
    _db_factory, _live_price_fn, _risk_fn = db_factory, live_price_fn, risk_fn


def _gemini(prompt: str) -> str:
    api_key = os.environ.get("GEMINI_API_KEY", "")
    resp = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}",
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=20,
    )
    resp.raise_for_status()
    parts = resp.json()["candidates"][0]["content"]["parts"]
    text_parts = [p["text"] for p in parts if not p.get("thought", False)]
    return (text_parts[-1] if text_parts else parts[-1]["text"]).strip()


_INTENT_PROMPT = """You are a trading assistant. Given the user message, determine the intent.
Return ONLY a JSON object (no markdown, no explanation) with these fields:
- "action": one of "buy", "sell", "stop_loss", "target_sell", "limit_buy", "set_factors", "list_orders", "info"
- "qty": integer quantity (0 if not specified or info)
- "price": float target price (0 if not specified or market order)
- "reasoning": one sentence explaining your interpretation

Use "list_orders" when the user asks to see, show, list, or check their active/pending orders.

User message: {query}
Ticker context: {ticker}

JSON:"""


def agent_chat(ticker: str, email: str, query: str, history: list[dict] = None) -> dict:
    from main import User, Stock, ConditionalOrder, TradingConfig, TickerFactors, get_live_price
    from datetime import datetime, timezone

    history = history or []
    tools_used = []
    order_created = False

    try:
        intent_raw = _gemini(_INTENT_PROMPT.format(query=query, ticker=ticker))
        clean = re.sub(r"```json\s*|\s*```", "", intent_raw).strip()
        intent = json.loads(clean)
    except Exception:
        intent = {"action": "info", "qty": 0, "price": 0, "reasoning": "Could not parse intent"}

    action = intent.get("action", "info")

    if action == "info" or action == "set_factors":
        result = rag_chat(ticker=ticker, query=query, history=history)
        return {
            "answer": result["answer"],
            "sources": result.get("sources", []),
            "tools_used": tools_used,
            "order_created": False,
        }

    if action == "list_orders":
        db = _db_factory()
        try:
            user = db.query(User).filter(User.email == email).first()
            if not user:
                return {"answer": f"User {email} not found.", "sources": [], "tools_used": ["list_orders"], "order_created": False}
            base = ticker.replace(".NS", "").replace(".BO", "")
            active = db.query(ConditionalOrder).filter(
                ConditionalOrder.user_id == user.id,
                ConditionalOrder.status == "active",
                ConditionalOrder.ticker.in_([ticker, base, base + ".NS"]),
            ).all()
            if not active:
                return {"answer": f"No active orders for {base}. Use chat to set stop-loss, targets, or limit buys.", "sources": [], "tools_used": ["list_orders"], "order_created": False}
            labels = {"stop_loss": "Stop Loss", "target_sell": "Target Sell", "limit_buy": "Limit Buy"}
            lines = [f"**Active orders for {base}:**"]
            for o in active:
                lines.append(f"- {labels.get(o.order_type, o.order_type)}: {o.qty} share(s) @ ₹{o.trigger_price:,.2f}")
            return {"answer": "\n".join(lines), "sources": [], "tools_used": ["list_orders"], "order_created": False}
        finally:
            db.close()

    db = _db_factory()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            return {"answer": f"User {email} not found.", "sources": [], "tools_used": [], "order_created": False}

        price = get_live_price(ticker, 0.0)
        if price == 0.0:
            return {"answer": f"Could not fetch live price for {ticker}.", "sources": [], "tools_used": [], "order_created": False}

        qty = intent.get("qty", 0)
        target_price = intent.get("price", 0)

        if action == "buy":
            if qty <= 0:
                qty = 1
            tools_used.append("buy_stock")
            cost = price * qty
            tc = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
            if tc and tc.virtual_cash < cost:
                return {"answer": f"Insufficient funds. Need ₹{cost:,.2f} but wallet has ₹{tc.virtual_cash:,.2f}.",
                        "sources": [], "tools_used": tools_used, "order_created": False}

            existing = db.query(Stock).filter(Stock.owner_id == user.id, Stock.ticker == ticker).first()
            if existing:
                total_qty = existing.qty + qty
                new_avg = (existing.buy_price * existing.qty + price * qty) / total_qty
                existing.qty = total_qty
                existing.buy_price = round(new_avg, 4)
            else:
                db.add(Stock(ticker=ticker, qty=qty, buy_price=round(price, 4),
                             buy_date=datetime.now(timezone.utc).date(), owner_id=user.id))

            if tc:
                tc.virtual_cash = round(tc.virtual_cash - cost, 4)

            db.add(ConditionalOrder(
                user_id=user.id, ticker=ticker, order_type="market_buy",
                trigger_price=price, qty=qty, status="triggered",
                created_via="chat", triggered_at=datetime.now(timezone.utc),
                trigger_price_actual=price, notes=f"Chat buy @ ₹{price}",
            ))
            db.commit()
            order_created = True
            answer = f"Bought {qty} share(s) of {ticker.replace('.NS','')} at ₹{price:,.2f}. Total cost: ₹{cost:,.2f}."

        elif action == "sell":
            if qty <= 0:
                qty = 1
            tools_used.append("sell_stock")
            holding = db.query(Stock).filter(Stock.owner_id == user.id, Stock.ticker == ticker).first()
            if not holding or holding.qty < qty:
                held = holding.qty if holding else 0
                return {"answer": f"You only hold {held} shares of {ticker.replace('.NS','')}. Cannot sell {qty}.",
                        "sources": [], "tools_used": tools_used, "order_created": False}

            pnl = round((price - holding.buy_price) * qty, 2)
            if qty == holding.qty:
                db.delete(holding)
            else:
                holding.qty -= qty

            tc = db.query(TradingConfig).filter(TradingConfig.user_id == user.id).first()
            if tc:
                tc.virtual_cash = round(tc.virtual_cash + price * qty, 4)

            db.add(ConditionalOrder(
                user_id=user.id, ticker=ticker, order_type="market_sell",
                trigger_price=price, qty=qty, status="triggered",
                created_via="chat", triggered_at=datetime.now(timezone.utc),
                trigger_price_actual=price, pnl=pnl,
                notes=f"Chat sell @ ₹{price}",
            ))
            db.commit()
            order_created = True
            answer = f"Sold {qty} share(s) of {ticker.replace('.NS','')} at ₹{price:,.2f}. P&L: ₹{pnl:,.2f}."

        elif action in ("stop_loss", "target_sell", "limit_buy"):
            tools_used.append("create_order")
            if target_price <= 0:
                target_price = price
            if qty <= 0:
                holding = db.query(Stock).filter(Stock.owner_id == user.id, Stock.ticker == ticker).first()
                qty = holding.qty if holding and holding.qty > 0 else 1
            db.add(ConditionalOrder(
                user_id=user.id, ticker=ticker, order_type=action,
                trigger_price=target_price, qty=qty, status="active",
                created_via="chat", notes=f"Via chat: {query[:100]}",
            ))
            db.commit()
            order_created = True
            labels = {"stop_loss": "Stop Loss", "target_sell": "Target Sell", "limit_buy": "Limit Buy"}
            answer = f"Created {labels[action]} order: {qty} share(s) of {ticker.replace('.NS','')} at ₹{target_price:,.2f}."
        else:
            answer = "I didn't understand that trade request. Try: 'buy 5 shares' or 'set stop loss at 2200'."

        return {"answer": answer, "sources": [], "tools_used": tools_used, "order_created": order_created}
    finally:
        db.close()
