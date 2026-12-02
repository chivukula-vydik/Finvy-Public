import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import torch
from model import LSTMBranch, FinvyModel, ModelConfig

def test_lstm_branch_output_shape():
    cfg = ModelConfig(seq_len=30, n_price_features=26, lstm_hidden=128, lstm_layers=2)
    branch = LSTMBranch(cfg)
    x = torch.randn(4, 30, 26)
    out = branch(x)
    assert out.shape == (4, 64), f"Expected (4, 64), got {out.shape}"

def test_lstm_branch_gradients_flow():
    cfg = ModelConfig(seq_len=30, n_price_features=26, lstm_hidden=128, lstm_layers=2)
    branch = LSTMBranch(cfg)
    x = torch.randn(4, 30, 26, requires_grad=True)
    out = branch(x)
    loss = out.sum()
    loss.backward()
    assert x.grad is not None
    assert x.grad.abs().sum() > 0


def test_finvy_model_with_ticker_id():
    cfg = ModelConfig(
        seq_len=30, n_price_features=26,
        n_tabular_features=31,
        n_tickers=50, ticker_embed_dim=16,
    )
    model = FinvyModel(cfg)
    B = 4
    x_seq = torch.randn(B, 30, 26)
    x_tab = torch.randn(B, 31)
    ticker_id = torch.tensor([0, 5, 49, 12], dtype=torch.long)
    out, dir_out = model(x_seq, x_tab, ticker_id=ticker_id)
    assert out.shape == (B, 5)
    assert isinstance(dir_out, dict)


def test_finvy_model_backward_compat_no_ticker():
    cfg = ModelConfig(
        seq_len=30, n_price_features=26,
        n_tabular_features=31,
        n_tickers=50, ticker_embed_dim=16,
    )
    model = FinvyModel(cfg)
    x_seq = torch.randn(2, 30, 26)
    x_tab = torch.randn(2, 31)
    out, dir_out = model(x_seq, x_tab)
    assert out.shape == (2, 5)
    assert isinstance(dir_out, dict)


def test_finvy_model_direction_heads():
    cfg = ModelConfig(
        seq_len=30, n_price_features=27,
        n_tabular_features=31,
        n_tickers=50, ticker_embed_dim=16,
    )
    model = FinvyModel(cfg)
    B = 4
    x_seq = torch.randn(B, 30, 27)
    x_tab = torch.randn(B, 31)
    ticker_id = torch.tensor([0, 5, 49, 12], dtype=torch.long)
    q_out, dir_out = model(x_seq, x_tab, ticker_id=ticker_id)
    assert q_out.shape == (B, 5), f"Quantile shape wrong: {q_out.shape}"
    assert isinstance(dir_out, dict), f"Direction output should be dict, got {type(dir_out)}"
    for h in ["1", "5", "20"]:
        assert h in dir_out, f"Missing horizon {h} in direction output"
        assert dir_out[h].shape == (B, 1), f"Direction head {h} shape wrong: {dir_out[h].shape}"
        assert (dir_out[h] >= 0).all() and (dir_out[h] <= 1).all(), (
            f"Direction head {h} values not in [0,1]"
        )


def test_finvy_model_all_horizons_with_direction():
    cfg = ModelConfig(
        seq_len=30, n_price_features=27,
        n_tabular_features=31,
        n_tickers=50, ticker_embed_dim=16,
    )
    model = FinvyModel(cfg)
    B = 2
    x_seq = torch.randn(B, 30, 27)
    x_tab = torch.randn(B, 31)
    ticker_id = torch.tensor([0, 1], dtype=torch.long)
    q_dict, dir_dict = model.forward_all_horizons(x_seq, x_tab, ticker_id=ticker_id)
    for h in ["1", "5", "20"]:
        assert h in q_dict
        assert h in dir_dict
        assert q_dict[h].shape == (B, 5)
        assert dir_dict[h].shape == (B, 1)
