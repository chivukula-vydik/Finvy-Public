"""
Loads the shipped checkpoint and runs FinvyInference.predict() end to end on
synthetic market data, so a feature-list drift between training and
inference fails CI instead of silently falling back in production.
"""
import math
import os
import sys

import numpy as np
import pandas as pd
import pytest
import torch

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
CKPT = os.path.join(HERE, "models", "finvy_final.pt")

pytestmark = pytest.mark.skipif(not os.path.exists(CKPT), reason="checkpoint not present")


def _fake_ohlcv(n=600, seed=0, start=1000.0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=n)
    close = start * np.exp(np.cumsum(rng.normal(0, 0.015, n)))
    open_ = close * (1 + rng.normal(0, 0.005, n))
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.01, n))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.01, n))
    vol = rng.integers(1_000_000, 5_000_000, n).astype(float)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low,
                         "Close": close, "Volume": vol}, index=idx)


@pytest.fixture
def engine(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # RLHF buffer + sentiment csv paths are relative
    import Inference

    monkeypatch.setattr(Inference, "_fetch_ohlcv", lambda t, s, e: _fake_ohlcv())

    def fake_macro(self, start, end):
        idx = _fake_ohlcv().index
        rng = np.random.default_rng(1)
        return pd.DataFrame({c: rng.normal(0, 0.01, len(idx))
                             for c in ["nifty50", "dxy", "gold", "india_vix", "us10y"]},
                            index=idx)
    monkeypatch.setattr(Inference.FinvyInference, "_fetch_macro", fake_macro)

    def fake_download(tickers, start, end, progress, auto_adjust):
        closes = {t: _fake_ohlcv(seed=i)["Close"] for i, t in enumerate(tickers)}
        df = pd.DataFrame(closes)
        df.columns = pd.MultiIndex.from_product([["Close"], df.columns])
        return df
    monkeypatch.setattr(Inference.yf, "download", fake_download)

    return Inference.FinvyInference(CKPT)


def test_feature_lists_match_checkpoint(engine):
    from Inference import PRICE_FEATURES, TABULAR_FEATURES
    assert len(TABULAR_FEATURES) == engine.model_cfg.n_tabular_features == len(engine.tab_means)
    assert len(PRICE_FEATURES) == engine.model_cfg.n_price_features


def test_predict_runs_end_to_end(engine):
    out = engine.predict("TCS.NS")
    for h in ("1d", "5d"):
        assert h in out
        for case in ("base_case", "worst_case", "best_case"):
            assert math.isfinite(out[h][case]["price"])
        assert out[h]["worst_case"]["price"] <= out[h]["base_case"]["price"] <= out[h]["best_case"]["price"]
    tensors = engine._last_tensors["TCS.NS"]
    assert tensors["x_tab"].shape == (1, engine.model_cfg.n_tabular_features)
    assert tensors["x_seq"].shape == (1, engine.model_cfg.seq_len, engine.model_cfg.n_price_features)


def test_cross_ticker_features_in_range(engine):
    breadth, rank = engine._cross_ticker_features("TCS.NS", _fake_ohlcv().index[-1])
    assert 0.0 <= breadth <= 1.0
    assert -1.0 <= rank <= 1.0


def test_rlhf_update_moves_median_and_keeps_norm_stats(engine, tmp_path):
    engine.predict("TCS.NS")
    x_seq = engine._last_tensors["TCS.NS"]["x_seq"].to(engine.device)
    x_tab = engine._last_tensors["TCS.NS"]["x_tab"].to(engine.device)
    tid = torch.tensor([engine.ticker_to_id.get("TCS.NS", 0)], device=engine.device)
    q50 = engine.model.fusion.q50_idx
    with torch.no_grad():
        before = engine.model(x_seq, x_tab, ticker_id=tid)[0][0, q50].item()

    for _ in range(16):
        engine.record_feedback("TCS.NS", predicted_return=0.0, reward=1.0, direction=-1.0)
    model_copy = tmp_path / "rlhf.pt"
    engine.model_path = str(model_copy)
    loss = engine.run_rlhf_update(min_samples=16)
    assert loss is not None and math.isfinite(loss)

    with torch.no_grad():
        after = engine.model(x_seq, x_tab, ticker_id=tid)[0][0, q50].item()
    assert after < before, "'too high' feedback should lower the median"

    saved = torch.load(model_copy, map_location="cpu", weights_only=False)
    assert len(saved["tab_means"]) == engine.model_cfg.n_tabular_features
    assert saved["meta"].get("ticker_to_id"), "ticker map must survive an RLHF save"


def test_conformal_offsets_loaded_and_narrow_bands(engine):
    assert engine.interval_offsets, "models/conformal.json should be picked up"
    calibrated = engine.predict("TCS.NS")
    offsets, engine.interval_offsets = engine.interval_offsets, None
    torch.manual_seed(0)
    raw = engine.predict("TCS.NS")
    engine.interval_offsets = offsets
    for h in ("1d", "5d"):
        if offsets[h[:-1]] < 0:
            assert calibrated[h]["interval_width_pct"] <= raw[h]["interval_width_pct"] + 1e-6
