"""Làm sạch dataset.

Đầu ra:
- dataset/processed/cleaned.csv  (cột: text, label)
- dataset/processed/cleaning_report.json
"""
from __future__ import annotations

import json
import logging
import unicodedata
from pathlib import Path

import pandas as pd

from training.parse_csv_robust import parse_csv_robust

logger = logging.getLogger(__name__)


# ---- Map smart quote → ASCII ----
_SMART_QUOTES = {
    "\u2018": "'",  # ‘
    "\u2019": "'",  # ’
    "\u201c": '"',  # “
    "\u201d": '"',  # ”
    "\u2032": "'",  # ′
    "\u2033": '"',  # ″
    "\u2013": "-",  # –  (en dash)
    "\u2014": "-",  # —  (em dash)
}


def _normalize_text(s: str, cfg: dict) -> str:
    """Chuẩn hóa 1 chuỗi theo config."""
    if not isinstance(s, str):
        return ""

    # 1. NFKC
    if cfg.get("nfkc", True):
        s = unicodedata.normalize("NFKC", s)

    # 2. Smart quotes → ASCII
    if cfg.get("smart_quotes_to_ascii", True):
        for k, v in _SMART_QUOTES.items():
            s = s.replace(k, v)

    # 3. Không strip khoảng trắng (vì khoảng trắng có ý nghĩa trong payload),
    #    nhưng strip ở đầu/cuối để loại rác.
    return s.strip()


def clean_dataset(
    df: pd.DataFrame,
    cleaning_cfg: dict,
) -> tuple[pd.DataFrame, dict]:
    """Làm sạch DataFrame (cột: text, label)."""
    report: dict = {"initial_rows": len(df)}

    # 0. Normalize unicode trước mọi thứ
    norm_cfg = cleaning_cfg.get("normalize_unicode", {})
    df = df.copy()
    df["text"] = df["text"].apply(lambda s: _normalize_text(s, norm_cfg))

    # 1. Bỏ dòng rỗng
    if cleaning_cfg.get("drop_empty", True):
        before = len(df)
        df = df[df["text"].str.len() > 0]
        report["dropped_empty"] = before - len(df)

    # 2. Bỏ payload cắt cụt (kết thúc bằng ...)
    if cleaning_cfg.get("drop_truncated", True):
        before = len(df)
        mask_truncated = df["text"].str.rstrip().str.endswith("...")
        df = df[~mask_truncated]
        report["dropped_truncated"] = before - len(df)

    # 3. Bỏ noise ngắn vô nghĩa (label=1, len < threshold, không chứa ký tự đặc biệt)
    if cleaning_cfg.get("drop_short_noise", True):
        thresh = cleaning_cfg.get("short_len_threshold", 4)
        must_have = cleaning_cfg.get("short_must_contain_any", [])
        before = len(df)

        def _is_noise(row):
            if row["label"] != 1:
                return False
            if len(row["text"]) >= thresh:
                return False
            # Nếu có ít nhất 1 ký tự đặc biệt → giữ lại
            if any(ch in row["text"] for ch in must_have):
                return False
            return True

        mask_noise = df.apply(_is_noise, axis=1)
        df = df[~mask_noise]
        report["dropped_short_noise"] = before - len(df)

    # 4. Dedup exact (theo text + label)
    if cleaning_cfg.get("dedup_exact", True):
        before = len(df)
        df = df.drop_duplicates(subset=["text", "label"], keep="first")
        report["dropped_duplicate"] = before - len(df)

    # 5. Đảm bảo label chỉ có 0/1
    df = df[df["label"].isin([0, 1])]

    # 6. Reset index
    df = df.reset_index(drop=True)

    report["final_rows"] = len(df)
    report["label_counts"] = df["label"].value_counts().to_dict()
    report["label_ratio"] = {
        int(k): float(v) for k, v in df["label"].value_counts(normalize=True).items()
    }
    return df, report


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )

    # Đọc config.yaml
    import yaml
    with open("config.yaml", "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    ds_cfg = cfg["dataset"]
    src = ds_cfg["sources"][0]

    # ---- Parse ----
    logger.info("Đọc dataset từ %s", src["path"])
    df, parse_report = parse_csv_robust(
        src["path"],
        text_column=src["text_column"],
        label_column=src["label_column"],
        encoding=None,  # tự dò
        csv_kwargs=src.get("csv_kwargs", {}),
    )

    # ---- Clean ----
    logger.info("Làm sạch dataset")
    df_clean, clean_report = clean_dataset(df, ds_cfg["cleaning"])

    # ---- Ghi ra file ----
    out_dir = Path("dataset/processed")
    out_dir.mkdir(parents=True, exist_ok=True)

    out_csv = out_dir / "cleaned.csv"
    df_clean.to_csv(out_csv, index=False, encoding="utf-8")
    logger.info("Đã ghi %d dòng → %s", len(df_clean), out_csv)

    # Merge report
    full_report = {"parse": parse_report, "clean": clean_report}
    report_path = out_dir / "cleaning_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(full_report, f, ensure_ascii=False, indent=2)
    logger.info("Báo cáo → %s", report_path)

    # In tóm tắt
    print("\n=== PARSE ===")
    print(f"  Encoding:       {parse_report['encoding']}")
    print(f"  Tổng ban đầu:   {parse_report['total_rows']}")
    print(f"  Label counts:   {parse_report['label_counts']}")

    print("\n=== CLEAN ===")
    print(f"  Ban đầu:        {clean_report['initial_rows']}")
    print(f"  - Rỗng:         {clean_report.get('dropped_empty', 0)}")
    print(f"  - Cắt cụt:      {clean_report.get('dropped_truncated', 0)}")
    print(f"  - Noise ngắn:   {clean_report.get('dropped_short_noise', 0)}")
    print(f"  - Trùng lặp:    {clean_report.get('dropped_duplicate', 0)}")
    print(f"  Còn lại:        {clean_report['final_rows']}")
    print(f"  Label counts:   {clean_report['label_counts']}")
    print(f"  Label ratio:    {clean_report['label_ratio']}")

    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())