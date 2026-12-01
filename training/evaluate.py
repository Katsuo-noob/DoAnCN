"""Evaluate 1 model trên test set.

Chạy:
    python -m training.evaluate --model cnn_1d
    python -m training.evaluate --model cnn_bilstm
"""
from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
import tensorflow as tf
import yaml
from sklearn.metrics import (
    accuracy_score, classification_report, confusion_matrix,
    f1_score, precision_score, recall_score,
)

from training.train_utils import load_splits

logger = logging.getLogger(__name__)


def _measure_latency(model, X_sample: np.ndarray, n_runs: int = 100) -> dict:
    """Đo latency trung bình cho batch=1 (giống production)."""
    # Warm-up
    _ = model.predict(X_sample[:1], verbose=0)
    times = []
    for i in range(n_runs):
        x = X_sample[i % len(X_sample):i % len(X_sample) + 1]
        t0 = time.perf_counter()
        _ = model.predict(x, verbose=0)
        times.append((time.perf_counter() - t0) * 1000.0)  # ms
    times_arr = np.asarray(times)
    return {
        "latency_ms_mean": float(times_arr.mean()),
        "latency_ms_std": float(times_arr.std()),
        "latency_ms_p50": float(np.percentile(times_arr, 50)),
        "latency_ms_p95": float(np.percentile(times_arr, 95)),
        "n_runs": n_runs,
    }


def _measure_batch_latency(model, X, batch_size=64, n_runs=20) -> dict:
    """Đo latency khi batch lớn (dùng khi server có nhiều request)."""
    n = len(X)
    times = []
    for _ in range(n_runs):
        idx = np.random.choice(n, size=min(batch_size, n), replace=False)
        t0 = time.perf_counter()
        _ = model.predict(X[idx], verbose=0)
        times.append((time.perf_counter() - t0) * 1000.0)
    arr = np.asarray(times)
    return {
        "batch_size": batch_size,
        "batch_latency_ms_mean": float(arr.mean()),
        "batch_latency_ms_p95": float(np.percentile(arr, 95)),
        "per_sample_ms_mean": float(arr.mean() / batch_size),
    }


def evaluate(model_name: str) -> dict:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    # Load config
    with open("config.yaml", "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    artifact_dir = Path(f"artifacts/{model_name}")
    model_path = artifact_dir / "best_model.keras"
    if not model_path.exists():
        raise FileNotFoundError(f"Không tìm thấy model: {model_path}")

    logger.info("Load model: %s", model_path)
    model = tf.keras.models.load_model(model_path)

    # Data
    data = load_splits("dataset/processed", "artifacts")
    X_val, y_val = data["X_val"], data["y_val"]
    X_test, y_test = data["X_test"], data["y_test"]
    logger.info("Test: X=%s, y=%s", X_test.shape, y_test.shape)

    # Predict (val để chọn threshold sau này; test để đánh giá cuối)
    logger.info("Predict trên val và test...")
    p_val = model.predict(X_val, batch_size=256, verbose=0).ravel()
    p_test = model.predict(X_test, batch_size=256, verbose=0).ravel()

    # Metrics @ threshold 0.5
    threshold = 0.5
    y_pred = (p_test >= threshold).astype(int)
    cm = confusion_matrix(y_test, y_pred, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel()

    acc = accuracy_score(y_test, y_pred)
    prec = precision_score(y_test, y_pred, zero_division=0)
    rec = recall_score(y_test, y_pred, zero_division=0)
    f1 = f1_score(y_test, y_pred, zero_division=0)
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    fnr = fn / (fn + tp) if (fn + tp) > 0 else 0.0
    specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0

    # Latency & size
    logger.info("Đo latency...")
    latency = _measure_latency(model, X_test, n_runs=100)
    batch_latency = _measure_batch_latency(model, X_test, batch_size=64, n_runs=20)
    model_size_bytes = model_path.stat().st_size
    model_size_mb = model_size_bytes / (1024 * 1024)
    n_params = int(model.count_params())

    # Lưu
    out_dir = artifact_dir
    reports_metrics = Path("reports/metrics")
    reports_metrics.mkdir(parents=True, exist_ok=True)
    reports_figs = Path("reports/figures")
    reports_figs.mkdir(parents=True, exist_ok=True)

    # Confusion matrix plot
    fig, ax = plt.subplots(figsize=(5, 4))
    sns.heatmap(
        cm, annot=True, fmt="d", cmap="Blues",
        xticklabels=["Normal", "SQLi"],
        yticklabels=["Normal", "SQLi"],
        ax=ax,
    )
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title(f"{model_name} — Confusion Matrix (threshold={threshold})")
    fig.tight_layout()
    cm_path = reports_figs / f"{model_name}_confusion_matrix.png"
    fig.savefig(cm_path, dpi=120)
    plt.close(fig)

    # Classification report
    report_str = classification_report(
        y_test, y_pred, target_names=["Normal", "SQLi"], digits=4
    )
    report_path = reports_metrics / f"{model_name}_classification_report.txt"
    report_path.write_text(report_str, encoding="utf-8")

    # Lưu xác suất để tune_threshold dùng
    np.savez(
        artifact_dir / "predictions.npz",
        p_val=p_val, y_val=y_val, p_test=p_test, y_test=y_test,
    )

    metrics = {
        "model_name": model_name,
        "threshold": threshold,
        "n_test": int(len(y_test)),
        "n_val": int(len(y_val)),
        "confusion_matrix": {
            "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
        },
        "metrics": {
            "accuracy": float(acc),
            "precision": float(prec),
            "recall": float(rec),
            "f1": float(f1),
            "fpr": float(fpr),
            "fnr": float(fnr),
            "specificity": float(specificity),
        },
        "latency": {**latency, **batch_latency},
        "model_size_bytes": int(model_size_bytes),
        "model_size_mb": float(round(model_size_mb, 3)),
        "n_params": n_params,
        "artifacts": {
            "model_path": str(model_path),
            "confusion_matrix_png": str(cm_path),
            "classification_report_txt": str(report_path),
        },
    }
    metrics_path = reports_metrics / f"{model_name}_metrics.json"
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    # In tóm tắt
    print("\n" + "=" * 60)
    print(f"KẾT QUẢ ĐÁNH GIÁ — {model_name}")
    print("=" * 60)
    print(f"  Test set:        {len(y_test)} mẫu")
    print(f"  Threshold:       {threshold}")
    print(f"\n  Confusion matrix:")
    print(f"    TN={tn:>5}  FP={fp:>5}")
    print(f"    FN={fn:>5}  TP={tp:>5}")
    print(f"\n  Metrics:")
    print(f"    Accuracy:      {acc:.4f}")
    print(f"    Precision:     {prec:.4f}")
    print(f"    Recall:        {rec:.4f}")
    print(f"    F1-score:      {f1:.4f}")
    print(f"    FPR:           {fpr:.4f}")
    print(f"    FNR:           {fnr:.4f}")
    print(f"    Specificity:   {specificity:.4f}")
    print(f"\n  Latency (batch=1):")
    print(f"    Mean:          {latency['latency_ms_mean']:.2f} ms")
    print(f"    P95:           {latency['latency_ms_p95']:.2f} ms")
    print(f"  Latency (batch=64):")
    print(f"    Per-sample:    {batch_latency['per_sample_ms_mean']:.3f} ms")
    print(f"\n  Model:")
    print(f"    Parameters:    {n_params:,}")
    print(f"    Size:          {model_size_mb:.3f} MB")
    print(f"\n  → Đã lưu: {metrics_path}")
    print(f"  → Đã lưu: {cm_path}")
    print(f"  → Đã lưu: {report_path}")
    print("=" * 60)
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, choices=["cnn_1d", "cnn_bilstm"])
    args = parser.parse_args()
    evaluate(args.model)


if __name__ == "__main__":
    import sys
    main()
    sys.exit(0)