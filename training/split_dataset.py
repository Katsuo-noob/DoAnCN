"""Chia dataset thành train/val/test, chống data leakage bằng group split.

Chiến lược:
- Gom các payload gần giống nhau vào cùng 1 group_key.
- Stratified split ở MỨC GROUP theo nhãn đại diện → 3 tập có tỷ lệ lớp xấp xỉ nhau.
- Không group nào xuất hiện ở 2 tập.
"""
from __future__ import annotations

import hashlib
import json
import logging
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

_SMART = {
    "\u2018": "'", "\u2019": "'",
    "\u201c": '"', "\u201d": '"',
    "\u2032": "'", "\u2033": '"',
    "\u2013": "-", "\u2014": "-",
}


def group_key(text: str) -> str:
    if not isinstance(text, str):
        return ""
    s = unicodedata.normalize("NFKC", text)
    for k, v in _SMART.items():
        s = s.replace(k, v)
    s = s.strip().lower()
    s = " ".join(s.split())
    return s


def split_dataset(
    df: pd.DataFrame,
    train_ratio: float,
    val_ratio: float,
    test_ratio: float,
    random_seed: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    assert abs(train_ratio + val_ratio + test_ratio - 1.0) < 1e-6

    df = df.copy()
    df["group_key"] = df["text"].apply(group_key)

    # ---- Gom group ----
    grp = (
        df.groupby("group_key")
        .agg(
            n=("text", "size"),
            label_mode=("label", lambda s: int(s.mode().iloc[0])),
            n_unique_labels=("label", "nunique"),
        )
        .reset_index()
    )
    # Với group "mixed" (có cả 0 lẫn 1), gán label = mode; hiếm, không sao.
    grp["strata"] = grp["label_mode"]

    logger.info(
        "Có %d group, strata counts: %s",
        len(grp), grp["strata"].value_counts().to_dict(),
    )

    rng = np.random.default_rng(random_seed)
    train_keys: list[str] = []
    val_keys: list[str] = []
    test_keys: list[str] = []

    for stratum in sorted(grp["strata"].unique()):
        sub = grp[grp["strata"] == stratum].copy()
        sub = sub.sample(frac=1.0, random_state=random_seed).reset_index(drop=True)
        n = len(sub)
        n_train = int(round(n * train_ratio))
        n_val = int(round(n * val_ratio))
        # test = phần còn lại (đảm bảo không lệch do làm tròn)
        n_test = n - n_train - n_val

        train_keys.extend(sub["group_key"].iloc[:n_train].tolist())
        val_keys.extend(sub["group_key"].iloc[n_train:n_train + n_val].tolist())
        test_keys.extend(sub["group_key"].iloc[n_train + n_val:].tolist())

        logger.info(
            "stratum=%s: tổng=%d → train=%d, val=%d, test=%d",
            stratum, n, n_train, n_val, n_test,
        )

    train_set = set(train_keys)
    val_set = set(val_keys)
    test_set = set(test_keys)

    assert not (train_set & val_set), "Train/Val trùng group key"
    assert not (train_set & test_set), "Train/Test trùng group key"
    assert not (val_set & test_set), "Val/Test trùng group key"
    assert len(train_set | val_set | test_set) == len(grp), "Mất group khi split"

    df_train = df[df["group_key"].isin(train_set)].drop(columns=["group_key"]).reset_index(drop=True)
    df_val = df[df["group_key"].isin(val_set)].drop(columns=["group_key"]).reset_index(drop=True)
    df_test = df[df["group_key"].isin(test_set)].drop(columns=["group_key"]).reset_index(drop=True)

    manifest = {
        "random_seed": random_seed,
        "n_total": len(df),
        "n_groups": len(grp),
        "n_train": len(df_train),
        "n_val": len(df_val),
        "n_test": len(df_test),
        "ratio_actual": {
            "train": len(df_train) / len(df),
            "val": len(df_val) / len(df),
            "test": len(df_test) / len(df),
        },
        "label_counts": {
            "train": {int(k): int(v) for k, v in df_train["label"].value_counts().items()},
            "val": {int(k): int(v) for k, v in df_val["label"].value_counts().items()},
            "test": {int(k): int(v) for k, v in df_test["label"].value_counts().items()},
        },
        "sha256": {
            "train": _df_sha256(df_train),
            "val": _df_sha256(df_val),
            "test": _df_sha256(df_test),
        },
    }
    return df_train, df_val, df_test, manifest


def _df_sha256(df: pd.DataFrame) -> str:
    data = df[["text", "label"]].to_csv(index=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    import yaml
    with open("config.yaml", "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    sc = cfg["split"]
    df = pd.read_csv("dataset/processed/cleaned.csv", encoding="utf-8")
    logger.info("Đọc cleaned.csv: %d dòng", len(df))

    df_train, df_val, df_test, manifest = split_dataset(
        df,
        train_ratio=sc["train_ratio"],
        val_ratio=sc["val_ratio"],
        test_ratio=sc["test_ratio"],
        random_seed=sc["random_seed"],
    )

    out = Path("dataset/processed")
    df_train.to_csv(out / "train.csv", index=False, encoding="utf-8")
    df_val.to_csv(out / "val.csv", index=False, encoding="utf-8")
    df_test.to_csv(out / "test.csv", index=False, encoding="utf-8")
    with open(out / "split_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("\n=== SPLIT ===")
    print(f"  Tổng ban đầu:  {manifest['n_total']}")
    print(f"  Số group:      {manifest['n_groups']}")
    print(f"  Train: {manifest['n_train']:>6} ({manifest['ratio_actual']['train']:.2%})")
    print(f"  Val:   {manifest['n_val']:>6} ({manifest['ratio_actual']['val']:.2%})")
    print(f"  Test:  {manifest['n_test']:>6} ({manifest['ratio_actual']['test']:.2%})")
    print(f"  Label counts train: {manifest['label_counts']['train']}")
    print(f"  Label counts val:   {manifest['label_counts']['val']}")
    print(f"  Label counts test:  {manifest['label_counts']['test']}")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())