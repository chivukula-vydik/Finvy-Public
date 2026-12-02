import numpy as np
import pandas as pd
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from collect_train import (
    MASTER_COLUMNS,
    PRICE_FEATURES,
    TABULAR_FEATURES,
    SEQUENCE_LEN,
    build_sequences,
    validate_target_arrays,
)

def test_alpha_target_basic():
    stock_close = pd.Series([100, 102, 105, 110, 108, 115])
    nifty_close = pd.Series([1000, 1010, 1020, 1030, 1025, 1040])
    stock_ret_1d = stock_close.shift(-1) / stock_close - 1
    nifty_ret_1d = nifty_close.shift(-1) / nifty_close - 1
    alpha_1d = stock_ret_1d - nifty_ret_1d
    assert abs(alpha_1d.iloc[0] - 0.01) < 1e-6

def test_vol_normalization():
    np.random.seed(42)
    raw_alpha = pd.Series(np.random.randn(100) * 0.015)
    rolling_vol = raw_alpha.rolling(20).std()
    alpha_norm = raw_alpha / (rolling_vol + 1e-8)
    valid = alpha_norm.dropna().iloc[20:]
    assert 0.5 < valid.std() < 2.0

def test_alpha_clipping():
    alpha_norm = pd.Series([0.5, -10.0, 8.0, -0.3, 12.0])
    clipped = alpha_norm.clip(-6.0, 6.0)
    assert clipped.max() == 6.0
    assert clipped.min() == -6.0
    assert clipped.iloc[0] == 0.5


def test_master_columns_include_alpha_fields():
    required = {
        "alpha", "alpha_5d", "alpha_20d",
        "alpha_norm", "alpha_norm_5d", "alpha_norm_20d",
        "rolling_alpha_vol", "nifty_close_at_t",
    }
    missing = sorted(required - set(MASTER_COLUMNS))
    assert not missing, f"MASTER_COLUMNS missing alpha fields: {missing}"


def _make_min_df(n_rows=40):
    idx = np.arange(n_rows)
    df = pd.DataFrame({
        "Date": pd.date_range("2024-01-01", periods=n_rows, freq="D"),
        "ticker": ["TCS.NS"] * n_rows,
        "target_return": np.linspace(-0.03, 0.03, n_rows),
        "target_return_5d": np.linspace(-0.05, 0.05, n_rows),
        "target_return_20d": np.linspace(-0.08, 0.08, n_rows),
        "has_target_5d": 1,
        "has_target_20d": 1,
        "alpha_norm": np.linspace(-1.0, 1.0, n_rows),
        "alpha_norm_5d": np.linspace(-1.2, 1.2, n_rows),
        "alpha_norm_20d": np.linspace(-1.5, 1.5, n_rows),
        "rolling_alpha_vol": 0.02,
        "nifty_close_at_t": np.linspace(20000, 21000, n_rows),
        "ticker_id": 0,
        "news_count": 0,
        "has_news": 0,
        "news_titles": "",
        "sources": "",
    })
    for c in PRICE_FEATURES:
        if c not in df.columns:
            df[c] = (idx + 1) * 0.001
    for c in TABULAR_FEATURES:
        if c not in df.columns:
            df[c] = 0.0
    return df


def test_build_sequences_raises_when_alpha_missing():
    df = _make_min_df()
    df = df.drop(columns=["alpha_norm"])
    with pytest.raises(ValueError, match="Missing required alpha columns"):
        build_sequences(df, require_news=False)


def test_build_sequences_alpha_targets_not_silent_zero():
    df = _make_min_df()
    _, _, y, audit = build_sequences(df, require_news=False)
    assert len(y) == len(df) - SEQUENCE_LEN
    assert np.count_nonzero(audit["y_alpha"]) > 0
    assert np.count_nonzero(audit["y_alpha_5d"]) > 0
    assert np.count_nonzero(audit["y_alpha_20d"]) > 0


def test_validate_target_arrays_rejects_all_zero_alpha():
    n = 64
    y = np.linspace(-0.02, 0.03, n).astype(np.float32)
    with pytest.raises(RuntimeError, match="Alpha targets are all zero"):
        validate_target_arrays(
            y=y,
            y_5d=y,
            y_20d=y,
            y_alpha=np.zeros(n, dtype=np.float32),
            y_alpha_5d=np.zeros(n, dtype=np.float32),
            y_alpha_20d=np.zeros(n, dtype=np.float32),
        )


if __name__ == "__main__":
    test_alpha_target_basic()
    print("PASS: test_alpha_target_basic")
    test_vol_normalization()
    print("PASS: test_vol_normalization")
    test_alpha_clipping()
    print("PASS: test_alpha_clipping")
    test_master_columns_include_alpha_fields()
    print("PASS: test_master_columns_include_alpha_fields")
    test_build_sequences_raises_when_alpha_missing()
    print("PASS: test_build_sequences_raises_when_alpha_missing")
    test_build_sequences_alpha_targets_not_silent_zero()
    print("PASS: test_build_sequences_alpha_targets_not_silent_zero")
    test_validate_target_arrays_rejects_all_zero_alpha()
    print("PASS: test_validate_target_arrays_rejects_all_zero_alpha")
    print("\nAll tests passed!")
