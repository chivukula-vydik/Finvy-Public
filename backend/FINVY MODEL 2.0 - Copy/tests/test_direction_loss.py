import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import torch
import pytest


def test_directional_loss_basic():
    from train import DirectionalLoss
    loss_fn = DirectionalLoss(temperature=10.0)
    pred = torch.tensor([[0.0, 0.0, 0.5, 0.0, 0.0]] * 4)
    target = torch.tensor([1.0, 0.5, 2.0, 0.1])
    loss = loss_fn(pred, target)
    assert loss.item() < 0.5, f"Loss should be low for correct direction, got {loss.item()}"


def test_directional_loss_wrong_direction():
    from train import DirectionalLoss
    loss_fn = DirectionalLoss(temperature=10.0)
    pred = torch.tensor([[0.0, 0.0, 0.5, 0.0, 0.0]] * 4)
    target = torch.tensor([-1.0, -0.5, -2.0, -0.1])
    loss_wrong = loss_fn(pred, target)

    target_right = torch.tensor([1.0, 0.5, 2.0, 0.1])
    loss_right = loss_fn(pred, target_right)

    assert loss_wrong > loss_right, "Wrong-direction loss should be higher"


def test_confidence_penalty_basic():
    from train import ConfidencePenalty
    pen_fn = ConfidencePenalty(scale=2.0)
    pred = torch.tensor([[0.0, 0.0, 3.0, 0.0, 0.0]] * 2)
    target = torch.tensor([-1.0, -2.0])
    penalty = pen_fn(pred, target)
    assert penalty.item() > 0, "Should have positive penalty for wrong+confident"

    target_right = torch.tensor([1.0, 2.0])
    penalty_right = pen_fn(pred, target_right)
    assert penalty_right.item() < penalty.item(), "Correct direction should have lower penalty"


def test_combined_loss_has_direction_component():
    from train import CombinedLoss, TrainConfig
    cfg = TrainConfig()
    loss_fn = CombinedLoss(cfg)
    pred = torch.tensor([[0.1, 0.2, 0.5, 0.8, 1.0]] * 8)
    target = torch.tensor([0.3] * 8)
    loss = loss_fn(pred, target)
    assert loss.item() > 0
