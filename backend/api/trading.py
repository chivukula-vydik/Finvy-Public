import math
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.db import (
    ConditionalOrder,
    SessionLocal,
    Stock,
    TickerFactors,
    TradingConfig,
    User,
    Watchlist,
)
from api.market import compute_risk_metrics, get_live_price


class InsufficientFunds(Exception):
    pass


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
