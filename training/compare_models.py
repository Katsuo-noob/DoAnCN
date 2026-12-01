
"""So sánh 2 model, sinh báo cáo comparison.md + biểu đồ + quyết định."""
from __future__ import annotations

import json
import logging
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

logger = logging.getLogger(__name__)

MODELS = ["cnn_1d", "cnn_bilstm"]
MODEL_DISPLAY = {"cnn_1d": "CNN 1D", "cnn_bilstm": "CNN-BiLSTM"}

METRIC_ROWS = [
    ("accuracy", "Accuracy", "higher", 4),
    ("precision", "Precision", "higher", 4),
    ("recall", "Recall", "higher", 4),
    ("f1", "F1-score", "higher", 4),
    ("fpr", "FPR", "lower", 4),
    ("fnr", "FNR", "lower", 4),
    ("specificity", "Specificity", "higher", 4),
]

EXTRA_ROWS = [
    ("latency_ms_mean", "Latency (batch=1) mean (ms)", "lower", 2),
    ("latency_ms_p95", "Latency (batch=1) P95 (ms)", "lower", 2),
    ("per_sample_ms_mean", "Latency /sample (batch=64, ms)", "lower", 3),
    ("n_params", "Parameters", "lower", 0),
    ("model_size_mb", "Model size (MB)", "lower", 3),
]


def _load_metrics() -> dict[str, dict]:
    out = {}
    for m in MODELS:
        path = Path("reports/metrics") / f"{m}_metrics.json"
        if not path.exists():
            raise FileNotFoundError(f"Thiếu {path}. Chạy evaluate trước.")
        out[m] = json.load(open(path, encoding="utf-8"))
    return out


def _get(metrics: dict, key: str) -> float:
    if key in metrics["metrics"]:
        return float(metrics["metrics"][key])
    if key in metrics["latency"]:
        return float(metrics["latency"][key])
    if key in metrics:
        return float(metrics[key])
    return float("nan")


def _fmt(val: float, digits: int) -> str:
    if digits == 0:
        return f"{int(val):,}"
    return f"{val:.{digits}f}"


def build_markdown(metrics: dict[str, dict]) -> str:
    lines = ["# So sánh 2 mô hình Deep Learning\n"]
    lines.append(f"**Test set:** {metrics['cnn_1d']['n_test']} mẫu "
                 f"(từ `dataset/processed/test.csv`)\n")
    lines.append(f"**Threshold detection:** "
                 f"CNN 1D = 0.16, CNN-BiLSTM = 0.61 (chọn trên VAL set)\n")
    lines.append("")

    # ---- Bảng metrics chính ----
    lines.append("## 1. Metrics phân loại (threshold tối ưu)\n")
    header = "| Metric | CNN 1D | CNN-BiLSTM | Model tốt hơn |"
    sep = "|---|---|---|---|"
    lines.append(header)
    lines.append(sep)
    wins = {"cnn_1d": 0, "cnn_bilstm": 0}
    for key, label, direction, digits in METRIC_ROWS:
        v1 = _get(metrics["cnn_1d"], key)
        v2 = _get(metrics["cnn_bilstm"], key)
        if direction == "higher":
            better = "cnn_1d" if v1 > v2 else ("cnn_bilstm" if v2 > v1 else "tie")
        else:
            better = "cnn_1d" if v1 < v2 else ("cnn_bilstm" if v2 < v1 else "tie")
        if better in wins:
            wins[better] += 1
        better_disp = MODEL_DISPLAY[better] if better in MODEL_DISPLAY else "Hòa"
        lines.append(
            f"| {label} | {_fmt(v1, digits)} | {_fmt(v2, digits)} | {better_disp} |"
        )
    lines.append("")

    # ---- Bảng hiệu năng ----
    lines.append("## 2. Hiệu năng & kích thước\n")
    lines.append(header)
    lines.append(sep)
    for key, label, direction, digits in EXTRA_ROWS:
        v1 = _get(metrics["cnn_1d"], key)
        v2 = _get(metrics["cnn_bilstm"], key)
        if direction == "higher":
            better = "cnn_1d" if v1 > v2 else ("cnn_bilstm" if v2 > v1 else "tie")
        else:
            better = "cnn_1d" if v1 < v2 else ("cnn_bilstm" if v2 < v1 else "tie")
        if better in wins:
            wins[better] += 1
        better_disp = MODEL_DISPLAY[better] if better in MODEL_DISPLAY else "Hòa"
        lines.append(
            f"| {label} | {_fmt(v1, digits)} | {_fmt(v2, digits)} | {better_disp} |"
        )
    lines.append("")

    # ---- Bảng confusion matrix ----
    lines.append("## 3. Confusion Matrix\n")
    lines.append("| Model | TN | FP | FN | TP |")
    lines.append("|---|---|---|---|---|")
    for m in MODELS:
        cm = metrics[m]["confusion_matrix"]
        lines.append(
            f"| {MODEL_DISPLAY[m]} | {cm['tn']} | {cm['fp']} | {cm['fn']} | {cm['tp']} |"
        )
    lines.append("")

    # ---- Điểm tổng ----
    lines.append("## 4. Tổng kết số metric mỗi model thắng\n")
    lines.append(f"- **CNN 1D:** {wins['cnn_1d']} / {wins['cnn_1d'] + wins['cnn_bilstm']} metric")
    lines.append(f"- **CNN-BiLSTM:** {wins['cnn_bilstm']} / {wins['cnn_1d'] + wins['cnn_bilstm']} metric")
    lines.append("")

    return "\n".join(lines)


def plot_bars(metrics: dict[str, dict], out_path: Path) -> None:
    """Biểu đồ cột so sánh song song các metric chính."""
    labels = ["Accuracy", "Precision", "Recall", "F1"]
    keys = ["accuracy", "precision", "recall", "f1"]
    v1 = [_get(metrics["cnn_1d"], k) for k in keys]
    v2 = [_get(metrics["cnn_bilstm"], k) for k in keys]

    x = np.arange(len(labels))
    width = 0.35
    fig, ax = plt.subplots(figsize=(9, 5))
    b1 = ax.bar(x - width / 2, v1, width, label="CNN 1D", color="#3b82f6")
    b2 = ax.bar(x + width / 2, v2, width, label="CNN-BiLSTM", color="#f59e0b")
    ax.set_ylim(0.99, 1.001)
    ax.set_ylabel("Giá trị")
    ax.set_title("So sánh metrics phân loại trên TEST set (threshold tối ưu)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.legend()
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.4f}", xy=(bar.get_x() + bar.get_width() / 2, h),
                        xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def plot_tradeoff(metrics: dict[str, dict], out_path: Path) -> None:
    """Biểu đồ trade-off: F1 vs Latency, F1 vs Size."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    for i, (x_key, x_label) in enumerate([
        ("latency_ms_mean", "Latency (ms, batch=1)"),
        ("model_size_mb", "Model size (MB)"),
    ]):
        ax = axes[i]
        for m in MODELS:
            f1 = _get(metrics[m], "f1")
            x_val = _get(metrics[m], x_key)
            ax.scatter(x_val, f1, s=180, label=MODEL_DISPLAY[m])
            ax.annotate(MODEL_DISPLAY[m], xy=(x_val, f1),
                        xytext=(8, -8), textcoords="offset points", fontsize=9)
        ax.set_xlabel(x_label)
        ax.set_ylabel("F1")
        ax.set_title(f"Trade-off: F1 vs {x_label}")
        ax.grid(True, alpha=0.3)
        ax.legend()

    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def decide(metrics: dict[str, dict]) -> dict:
    """Chọn model tốt hơn dựa trên tiêu chí ưu tiên cho bảo mật."""
    scores = {}
    for m in MODELS:
        f1 = _get(metrics[m], "f1")
        rec = _get(metrics[m], "recall")
        fpr = _get(metrics[m], "fpr")
        lat = _get(metrics[m], "latency_ms_mean")
        size = _get(metrics[m], "model_size_mb")
        # Công thức điểm (trọng số: F1=0.4, Recall=0.3, FPR=0.15, Latency=0.1, Size=0.05)
        # Chuẩn hóa theo "càng tốt càng cao":
        score = (
            0.4 * f1
            + 0.3 * rec
            + 0.15 * (1.0 - min(fpr * 100, 1.0))
            + 0.1 * (1.0 - min(lat / 100.0, 1.0))
            + 0.05 * (1.0 - min(size / 10.0, 1.0))
        )
        scores[m] = {
            "score": float(score),
            "f1": f1, "recall": rec, "fpr": fpr,
            "latency_ms": lat, "size_mb": size,
        }

    winner = max(MODELS, key=lambda x: scores[x]["score"])
    return {
        "weights": {
            "f1": 0.4, "recall": 0.3, "fpr": 0.15,
            "latency": 0.1, "size": 0.05,
        },
        "scores": scores,
        "winner": winner,
        "winner_display": MODEL_DISPLAY[winner],
        "reasoning": (
            f"{MODEL_DISPLAY[winner]} thắng theo công thức tổng hợp "
            f"(score={scores[winner]['score']:.4f} vs "
            f"{scores['cnn_bilstm' if winner == 'cnn_1d' else 'cnn_1d']['score']:.4f}). "
            f"Trọng số: F1=40%, Recall=30%, FPR=15%, Latency=10%, Size=5%."
        ),
    }


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    metrics = _load_metrics()

    # 1. Markdown
    md = build_markdown(metrics)
    md_path = Path("reports/metrics/comparison.md")
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(md, encoding="utf-8")
    logger.info("Đã lưu: %s", md_path)

    # 2. Bars
    bars_path = Path("reports/figures/comparison_bars.png")
    plot_bars(metrics, bars_path)
    logger.info("Đã lưu: %s", bars_path)

    # 3. Trade-off
    tradeoff_path = Path("reports/figures/comparison_tradeoff.png")
    plot_tradeoff(metrics, tradeoff_path)
    logger.info("Đã lưu: %s", tradeoff_path)

    # 4. Quyết định
    decision = decide(metrics)
    dec_path = Path("reports/metrics/final_decision.json")
    with open(dec_path, "w", encoding="utf-8") as f:
        json.dump(decision, f, ensure_ascii=False, indent=2)
    logger.info("Đã lưu: %s", dec_path)

    # In tóm tắt
    print("\n" + "=" * 70)
    print("SO SÁNH TỔNG HỢP 2 MODEL")
    print("=" * 70)
    for m in MODELS:
        s = decision["scores"][m]
        print(f"\n{MODEL_DISPLAY[m]}:")
        print(f"  Score tổng:  {s['score']:.4f}")
        print(f"  F1={s['f1']:.4f}  Recall={s['recall']:.4f}  "
              f"FPR={s['fpr']:.4f}")
        print(f"  Latency={s['latency_ms']:.2f}ms  Size={s['size_mb']:.3f}MB")
    print(f"\n→ MODEL ĐƯỢC CHỌN: {decision['winner_display']}")
    print(f"  {decision['reasoning']}")
    print("\n" + "=" * 70)
    print(f"  Báo cáo: {md_path}")
    print(f"  Biểu đồ: {bars_path}")
    print(f"  Biểu đồ: {tradeoff_path}")
    print(f"  Quyết định: {dec_path}")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())