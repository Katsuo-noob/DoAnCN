"""Đọc CSV dataset chịu lỗi — dành riêng cho sqliv2.csv."""
from __future__ import annotations

import csv
import io
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)


def _detect_encoding(path: Path) -> str:
    """Dò encoding: UTF-16 BOM > UTF-8 BOM > UTF-8 > cp1252."""
    raw = path.read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return "utf-16"
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "cp1252"


def parse_csv_robust(
    path: str | Path,
    text_column: str,
    label_column: str,
    encoding: str | None = None,
    csv_kwargs: dict | None = None,
    bad_rows_out: str | Path | None = None,
) -> tuple[pd.DataFrame, dict]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy dataset: {path}")

    if encoding is None:
        encoding = _detect_encoding(path)
    logger.info("Dùng encoding: %s", encoding)

    csv_kwargs = csv_kwargs or {}

    # ---- Thử pandas trước ----
    df = None
    parse_method = None
    try:
        df = pd.read_csv(
            path,
            encoding=encoding,
            engine=csv_kwargs.get("engine", "python"),
            quoting=csv_kwargs.get("quoting", csv.QUOTE_MINIMAL),
            escapechar=csv_kwargs.get("escapechar", "\\"),
            on_bad_lines="warn",
            skip_blank_lines=False,
        )
        parse_method = "pandas"
    except Exception as e:
        logger.warning("pandas parse lỗi: %s — chuyển sang csv.reader", e)

    # ---- Đọc lại bằng csv.reader để kiểm tra chéo ----
    try:
        raw_text = path.read_text(encoding=encoding)
    except UnicodeDecodeError:
        for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
            try:
                raw_text = path.read_text(encoding=enc)
                encoding = enc
                logger.warning("Fallback encoding: %s", enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise RuntimeError("Không thể decode file với mọi encoding đã thử")

    rows: list[dict] = []
    bad_rows: list[tuple[int, str]] = []

    reader = csv.reader(
        io.StringIO(raw_text),
        quotechar='"',
        doublequote=True,
        escapechar=csv_kwargs.get("escapechar", "\\"),
    )

    header = None
    text_idx = label_idx = None
    for i, row in enumerate(reader):
        if i == 0:
            header = [h.strip().lstrip("\ufeff") for h in row]
            try:
                text_idx = header.index(text_column)
                label_idx = header.index(label_column)
            except ValueError:
                raise ValueError(
                    f"Không tìm thấy cột '{text_column}' / '{label_column}' "
                    f"trong header: {header}"
                )
            continue
        if len(row) < max(text_idx, label_idx) + 1:
            bad_rows.append((i, ",".join(row)))
            continue
        try:
            text = row[text_idx]
            label = int(row[label_idx].strip())
            rows.append({"text": text, "label": label})
        except (ValueError, IndexError):
            bad_rows.append((i, ",".join(row)))

    df_fallback = pd.DataFrame(rows)

    if df is None or len(df_fallback) >= len(df) * 0.99:
        df = df_fallback
        parse_method = "csv_reader"
        logger.info("Dùng csv.reader làm kết quả chính (%d dòng)", len(df))

    if text_column in df.columns and label_column in df.columns:
        df = df.rename(columns={text_column: "text", label_column: "label"})
    elif "text" not in df.columns or "label" not in df.columns:
        raise ValueError(
            f"DataFrame không có cột 'text'/'label' sau parse. "
            f"Cột hiện có: {df.columns.tolist()}"
        )

    df["label"] = pd.to_numeric(df["label"], errors="coerce")
    n_bad_label = df["label"].isna().sum()
    if n_bad_label > 0:
        logger.warning("Có %d dòng label không hợp lệ — loại bỏ", n_bad_label)
        df = df.dropna(subset=["label"])
    df["label"] = df["label"].astype(int)
    df["text"] = df["text"].fillna("").astype(str)

    if bad_rows:
        bad_out = bad_rows_out or (path.parent.parent / "processed" / "bad_rows_report.csv")
        bad_out = Path(bad_out)
        bad_out.parent.mkdir(parents=True, exist_ok=True)
        with open(bad_out, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["row_index", "raw_content"])
            w.writerows(bad_rows)
        logger.warning("Đã ghi %d bad rows vào %s", len(bad_rows), bad_out)

    report = {
        "encoding": encoding,
        "parse_method": parse_method,
        "total_rows": len(df),
        "bad_rows": len(bad_rows),
        "label_counts": df["label"].value_counts().to_dict(),
        "bad_rows_report": str(bad_rows_out or "dataset/processed/bad_rows_report.csv"),
    }
    logger.info("Parse xong: %s", report)
    return df, report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    df, rep = parse_csv_robust(
        "dataset/raw/sqliv2.csv",
        text_column="Sentence",
        label_column="Label",
    )
    print("=== REPORT ===")
    for k, v in rep.items():
        print(f"  {k}: {v}")
    print("\n=== 5 dòng đầu ===")
    print(df.head())
    print("\n=== 5 dòng cuối ===")
    print(df.tail())