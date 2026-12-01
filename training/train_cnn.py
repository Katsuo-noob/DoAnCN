"""Train CNN 1D."""
from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import datetime
from pathlib import Path

import yaml
import tensorflow as tf
print("GPUs:", tf.config.list_physical_devices('GPU'))
# ==========================================================
# WARM-UP GPU (Ép TensorFlow biên dịch nhân CUDA trước khi train)
# ==========================================================
print("\n[Bắt đầu quá trình Warm-up GPU...]")
import time
try:
    # Tạo tensor trên GPU để ép nó phải biên dịch
    with tf.device('/GPU:0'):
        # Mô phỏng một phép toán Convolution nhỏ (giống cấu trúc của model)
        dummy_input = tf.random.normal([64, 200, 128]) # batch=64, max_len=200, filters=128
        conv_layer = tf.keras.layers.Conv1D(filters=128, kernel_size=3)
        output = conv_layer(dummy_input)
        
        # Ép TensorFlow phải thực thi ngay lập tức
        _ = output.numpy()
        
    print("[Warm-up thành công! GPU đã sẵn sàng. Bắt đầu train...]\n")
except Exception as e:
    print(f"[Cảnh báo Warm-up: {e}]")
    print("Có thể GPU chưa sẵn sàng, sẽ thử train bằng CPU.")
# ==========================================================
from app.deep_learning.cnn_1d import build_cnn_1d
from training.train_utils import (
    compute_class_weight, load_splits, make_callbacks,
    plot_history, save_history,
)

logger = logging.getLogger(__name__)
MODEL_NAME = "cnn_1d"


def main(epochs_override: int | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    with open("config.yaml", "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    mcfg = cfg["model"][MODEL_NAME]
    tcfg = cfg["training"]
    if epochs_override:
        mcfg["epochs"] = epochs_override

    logger.info("Load data...")
    data = load_splits("dataset/processed", "artifacts")
    pre = data["preprocessor"]
    X_train, y_train = data["X_train"], data["y_train"]
    X_val, y_val = data["X_val"], data["y_val"]

    logger.info("Build model...")
    model = build_cnn_1d(
        vocab_size=len(pre.char2id),
        max_len=pre.max_len,
        embed_dim=mcfg["embed_dim"],
        filters=mcfg["filters"],
        kernel_size=mcfg["kernel_size"],
        dense_units=mcfg.get("dense_units", 64),
        dropout=mcfg["dropout"],
        learning_rate=mcfg["learning_rate"],
    )
    logger.info("Total params: %d", model.count_params())

    ck_path = Path(f"artifacts/{MODEL_NAME}/best_model.keras")
    cbs = make_callbacks(ck_path, tcfg["callbacks"])

    class_weight = compute_class_weight(y_train)
    logger.info("Class weight: %s", class_weight)

    t0 = time.time()
    history = model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        batch_size=mcfg["batch_size"],
        epochs=mcfg["epochs"],
        callbacks=cbs,
        class_weight=class_weight,
        verbose=2,
    )
    duration = time.time() - t0
    logger.info("Train xong trong %.1fs", duration)

    out_dir = Path(f"artifacts/{MODEL_NAME}")
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save(out_dir / "final_model.keras")

    reports = Path("reports")
    plot_history(history, reports / "figures" / f"{MODEL_NAME}_acc_loss.png", MODEL_NAME)
    save_history(history, reports / "training_history" / f"{MODEL_NAME}")

    meta = {
        "model_name": MODEL_NAME,
        "trained_at": datetime.now().isoformat(),
        "duration_seconds": round(duration, 1),
        "config": mcfg,
        "total_params": int(model.count_params()),
        "final_train_acc": float(history.history["accuracy"][-1]),
        "final_val_acc": float(history.history["val_accuracy"][-1]),
        "best_val_loss": float(min(history.history["val_loss"])),
        "best_val_acc": float(max(history.history["val_accuracy"])),
        "n_epochs_trained": len(history.history["loss"]),
    }
    with open(out_dir / "train_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    logger.info("=== KẾT QUẢ ===")
    logger.info("  Best val_acc:  %.4f", meta["best_val_acc"])
    logger.info("  Best val_loss: %.4f", meta["best_val_loss"])
    logger.info("  Duration:      %.1fs", meta["duration_seconds"])
    logger.info("  Meta:          %s", out_dir / "train_meta.json")
    return 0


if __name__ == "__main__":
    import sys
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=None)
    args = parser.parse_args()
    sys.exit(main(args.epochs))