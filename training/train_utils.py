"""Utilities dùng chung cho training: load data, callbacks, plot."""
from __future__ import annotations

import json
import logging
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from tensorflow.keras import callbacks

from app.deep_learning.preprocessing import Preprocessor

logger = logging.getLogger(__name__)


def load_splits(processed_dir, artifacts_dir) -> dict:
    """Load 3 split + preprocessor."""
    processed_dir = Path(processed_dir)
    pre = Preprocessor.from_artifacts(artifacts_dir)

    out = {"preprocessor": pre}
    for split in ("train", "val", "test"):
        limit = 500000 if split == "train" else 50000
        df = pd.read_csv(processed_dir / f"{split}.csv", encoding="utf-8", nrows=limit)
        texts = df["text"].astype(str).tolist()
        labels = df["label"].astype("float32").values
        X = pre.transform_batch(texts)
        out[f"X_{split}"] = X
        out[f"y_{split}"] = labels
        logger.info("Load %s: X=%s, y=%s", split, X.shape, labels.shape)
    return out


def make_callbacks(checkpoint_path, cfg) -> list:
    """EarlyStopping + ReduceLROnPlateau + ModelCheckpoint."""
    ck = Path(checkpoint_path)
    ck.parent.mkdir(parents=True, exist_ok=True)
    es = cfg["early_stopping"]
    rl = cfg["reduce_lr"]
    return [
        callbacks.EarlyStopping(
            monitor=es["monitor"], patience=es["patience"],
            restore_best_weights=es.get("restore_best_weights", True),
            verbose=1,
        ),
        callbacks.ReduceLROnPlateau(
            monitor=rl["monitor"], factor=rl["factor"],
            patience=rl["patience"], min_lr=rl.get("min_lr", 1e-5),
            verbose=1,
        ),
        callbacks.ModelCheckpoint(
            filepath=str(ck), monitor=es["monitor"],
            save_best_only=True, verbose=1,
        ),
    ]


def plot_history(history, out_path, title="") -> None:
    """Vẽ acc & loss."""
    h = history.history
    epochs = range(1, len(h["loss"]) + 1)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    axes[0].plot(epochs, h["accuracy"], "b-o", label="Train acc")
    axes[0].plot(epochs, h["val_accuracy"], "r-o", label="Val acc")
    axes[0].set_title(f"{title} — Accuracy")
    axes[0].set_xlabel("Epoch"); axes[0].set_ylabel("Accuracy")
    axes[0].legend(); axes[0].grid(True, alpha=0.3)
    axes[1].plot(epochs, h["loss"], "b-o", label="Train loss")
    axes[1].plot(epochs, h["val_loss"], "r-o", label="Val loss")
    axes[1].set_title(f"{title} — Loss")
    axes[1].set_xlabel("Epoch"); axes[1].set_ylabel("Loss")
    axes[1].legend(); axes[1].grid(True, alpha=0.3)
    fig.tight_layout()
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=120); plt.close(fig)
    logger.info("Đã lưu biểu đồ → %s", out_path)


def save_history(history, out_path) -> None:
    """Lưu history.csv + history.json."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    h = history.history
    pd.DataFrame(h).to_csv(out_path.with_suffix(".csv"), index=False)
    with open(out_path.with_suffix(".json"), "w", encoding="utf-8") as f:
        json.dump({k: [float(x) for x in v] for k, v in h.items()},
                  f, ensure_ascii=False, indent=2)
    logger.info("Đã lưu history → %s", out_path)


def compute_class_weight(y_train: np.ndarray) -> dict:
    """Tính class_weight='balanced'."""
    n = len(y_train)
    n_pos = int((y_train == 1).sum())
    n_neg = int((y_train == 0).sum())
    return {
        0: n / (2.0 * n_neg) if n_neg else 1.0,
        1: n / (2.0 * n_pos) if n_pos else 1.0,
    }