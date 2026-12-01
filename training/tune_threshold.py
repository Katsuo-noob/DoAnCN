"""Tune threshold trên VAL SET (không dùng test).

Chạy:
    python -m training.tune_threshold --model cnn_1d
    python -m training.tune_threshold --model cnn_bilstm
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (
    f1_score, precision_score, recall_score, confusion_matrix,
)

logger = logging.getLogger(__name__)


def tune(model_name: str, beta: float = 1.0) -> dict:
    """Grid search threshold trên VAL set.

    beta=1.0 → F1 chuẩn
    beta<1   → ưu tiên Precision (giảm FPR)
    beta>1   → ưu tiên Recall (giảm FNR) — khuyến nghị cho bảo mật
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    art = Path(f"artifacts/{model_name}")
    npz_path = art / "predictions.npz"
    if not npz_path.exists():
        raise FileNotFoundError(
            f"Chưa có {npz_path}. Chạy `python -m training.evaluate --model {model_name}` trước."
        )

    d = np.load(npz_path)
    p_val, y_val = d["p_val"], d["y_val"]
    logger.info("Val: %d mẫu, %d positive", len(y_val), int(y_val.sum()))

    thresholds = np.arange(0.01, 1.00, 0.01)
    rows = []
    for t in thresholds:
        y_pred = (p_val >= t).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_val, y_pred, labels=[0, 1]).ravel()
        prec = precision_score(y_val, y_pred, zero_division=0)
        rec = recall_score(y_val, y_pred, zero_division=0)
        f1 = f1_score(y_val, y_pred, zero_division=0)
        # F-beta
        if prec + rec > 0:
            fbeta = (1 + beta**2) * prec * rec / (beta**2 * prec + rec)
        else:
            fbeta = 0.0
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        fnr = fn / (fn + tp) if (fn + tp) > 0 else 0.0
        rows.append({
            "threshold": float(round(t, 2)),
            "precision": float(prec),
            "recall": float(rec),
            "f1": float(f1),
            "fbeta": float(fbeta),
            "fpr": float(fpr),
            "fnr": float(fnr),
            "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
        })

    # Chọn threshold tối đa F-beta
    best = max(rows, key=lambda r: r["fbeta"])
    # Chọn thêm: threshold tối đa F1
    best_f1 = max(rows, key=lambda r: r["f1"])

    # Lưu biểu đồ
    fig, ax = plt.subplots(figsize=(9, 5))
    ts = [r["threshold"] for r in rows]
    ax.plot(ts, [r["precision"] for r in rows], "b-", label="Precision")
    ax.plot(ts, [r["recall"] for r in rows], "g-", label="Recall")
    ax.plot(ts, [r["f1"] for r in rows], "r-", label="F1")
    ax.plot(ts, [r["fpr"] for r in rows], "m--", label="FPR")
    ax.axvline(best["threshold"], color="k", linestyle=":", label=f"Chọn β={beta} ({best['threshold']:.2f})")
    ax.axvline(0.5, color="gray", linestyle="--", alpha=0.5, label="Mặc định (0.50)")
    ax.set_xlabel("Threshold")
    ax.set_ylabel("Giá trị")
    ax.set_title(f"{model_name} — Threshold tuning trên VAL set (β={beta})")
    ax.legend(loc="best")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    out_png = Path("reports/figures") / f"{model_name}_threshold_curve.png"
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=120)
    plt.close(fig)

    # Lưu
    result = {
        "model_name": model_name,
        "beta": beta,
        "n_val": int(len(y_val)),
        "best_threshold": float(best["threshold"]),
        "best_by_beta": best,
        "best_by_f1": best_f1,
        "all_thresholds": rows,
        "n_thresholds": len(rows),
        "curve_png": str(out_png),
    }
    out_json = art / "threshold.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 60)
    print(f"TUNE THRESHOLD — {model_name} (β={beta})")
    print("=" * 60)
    print(f"  Val set: {len(y_val)} mẫu ({int(y_val.sum())} SQLi)")
    print(f"\n  Threshold @ 0.50 (mặc định):")
    r05 = next(r for r in rows if abs(r["threshold"] - 0.5) < 1e-6)
    print(f"    F1={r05['f1']:.4f}  P={r05['precision']:.4f}  "
          f"R={r05['recall']:.4f}  FPR={r05['fpr']:.4f}")
    print(f"\n  Threshold TỐI ƯU (max F{beta if beta != 1.0 else '1'}): {best['threshold']:.2f}")
    print(f"    F1={best['f1']:.4f}  P={best['precision']:.4f}  "
          f"R={best['recall']:.4f}  FPR={best['fpr']:.4f}")
    print(f"    CM: TN={best['tn']} FP={best['fp']} FN={best['fn']} TP={best['tp']}")
    print(f"\n  → Đã lưu: {out_json}")
    print(f"  → Đã lưu: {out_png}")
    print("=" * 60)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, choices=["cnn_1d", "cnn_bilstm"])
    parser.add_argument("--beta", type=float, default=1.0,
                        help=">1 ưu tiên Recall (khuyến nghị 2.0 cho bảo mật)")
    args = parser.parse_args()
    tune(args.model, beta=args.beta)


if __name__ == "__main__":
    main()