import sys
import os
import math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class FakeFactors:
    def __init__(self, **kwargs):
        defaults = dict(
            rsi_buy_below=None, rsi_sell_above=None,
            limit_buy_price=None, limit_sell_price=None,
            min_sentiment_score=None, min_ai_confidence=None,
            take_profit_pct=None, stop_loss_pct=None,
            trailing_stop_pct=None, capital_mode=None,
            capital_pct=None, capital_fixed=None, fixed_qty=None,
        )
        defaults.update(kwargs)
        for k, v in defaults.items():
            setattr(self, k, v)


class FakeHolding:
    def __init__(self, qty, buy_price):
        self.qty = qty
        self.buy_price = buy_price


def test_trigger_limit_buy():
    from api.trading import _evaluate_triggers
    f = FakeFactors(limit_buy_price=100.0)
    side, reason = _evaluate_triggers(f, price=95.0, rsi=50.0, holding=None)
    assert side == "buy"
    assert "limit_buy" in reason


def test_trigger_limit_sell():
    from api.trading import _evaluate_triggers
    f = FakeFactors(limit_sell_price=200.0)
    h = FakeHolding(qty=10, buy_price=150.0)
    side, reason = _evaluate_triggers(f, price=210.0, rsi=50.0, holding=h)
    assert side == "sell"
    assert "limit_sell" in reason


def test_trigger_rsi_buy():
    from api.trading import _evaluate_triggers
    f = FakeFactors(rsi_buy_below=30.0)
    side, reason = _evaluate_triggers(f, price=100.0, rsi=25.0, holding=None)
    assert side == "buy"


def test_trigger_stop_loss():
    from api.trading import _evaluate_triggers
    f = FakeFactors(stop_loss_pct=5.0)
    h = FakeHolding(qty=10, buy_price=100.0)
    side, reason = _evaluate_triggers(f, price=93.0, rsi=50.0, holding=h)
    assert side == "sell"
    assert "stop_loss" in reason


def test_trigger_take_profit():
    from api.trading import _evaluate_triggers
    f = FakeFactors(take_profit_pct=10.0)
    h = FakeHolding(qty=10, buy_price=100.0)
    side, reason = _evaluate_triggers(f, price=115.0, rsi=50.0, holding=h)
    assert side == "sell"
    assert "take_profit" in reason


def test_trigger_no_fire():
    from api.trading import _evaluate_triggers
    f = FakeFactors(limit_buy_price=80.0, limit_sell_price=200.0)
    side, reason = _evaluate_triggers(f, price=100.0, rsi=50.0, holding=None)
    assert side is None


def test_qty_fixed():
    from api.trading import _calculate_qty
    f = FakeFactors(fixed_qty=10)
    assert _calculate_qty(f, price=100.0, wallet=50000) == 10


def test_qty_percentage():
    from api.trading import _calculate_qty
    f = FakeFactors(capital_mode="percentage", capital_pct=10.0)
    qty = _calculate_qty(f, price=150.0, wallet=100000)
    assert qty == math.floor((100000 * 10 / 100) / 150.0)
    assert qty == 66


def test_qty_fixed_amount():
    from api.trading import _calculate_qty
    f = FakeFactors(capital_mode="fixed", capital_fixed=5000.0)
    qty = _calculate_qty(f, price=150.0, wallet=100000)
    assert qty == math.floor(5000 / 150.0)
    assert qty == 33


def test_qty_no_config():
    from api.trading import _calculate_qty
    f = FakeFactors()
    assert _calculate_qty(f, price=100.0, wallet=50000) == 0
