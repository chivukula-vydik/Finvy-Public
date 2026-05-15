import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from train import walk_forward_splits

def test_embargo_gap_exists():
    splits = walk_forward_splits(
        n_samples=10000, n_folds=5,
        val_ratio=0.15, test_ratio=0.10,
        embargo=30,
    )
    assert len(splits) > 0
    for s in splits:
        train_end = s["train"][1]
        val_start = s["val"][0]
        gap = val_start - train_end
        assert gap >= 30, f"Fold {s['fold']}: gap={gap} < 30"

def test_embargo_no_overlap():
    splits = walk_forward_splits(
        n_samples=5000, n_folds=3,
        val_ratio=0.15, test_ratio=0.10,
        embargo=30,
    )
    for s in splits:
        train_set = set(range(*s["train"]))
        val_set   = set(range(*s["val"]))
        overlap = train_set & val_set
        assert len(overlap) == 0, f"Fold {s['fold']}: {len(overlap)} overlapping"

def test_embargo_backward_compat_zero():
    splits = walk_forward_splits(
        n_samples=5000, n_folds=3,
        val_ratio=0.15, test_ratio=0.10,
        embargo=0,
    )
    assert len(splits) > 0
