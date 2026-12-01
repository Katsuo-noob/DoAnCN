"""Build character vocabulary từ TRAIN SET ONLY (tránh leakage)."""
from __future__ import annotations

import json
import logging
from collections import Counter
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

PAD_TOKEN = "[PAD]"
UNK_TOKEN = "[UNK]"
PAD_IDX = 0
UNK_IDX = 1


def build_vocab(
    train_df: pd.DataFrame,
    text_column: str = "text",
    min_freq: int = 1,
    extra_chars: list[str] | None = None,
) -> dict:
    """Build char vocab. Trả về dict có mapping + metadata."""
    counter = Counter()
    for s in train_df[text_column].astype(str):
        counter.update(s)

    # Luôn giữ các ký tự quan trọng cho SQLi ngay cả khi freq thấp
    keep_always = ["'", '"', ";", "(", ")", "=", "-", "/", "*", "%",
                   "@", "#", "\\", "|", "&", "<", ">", " ", "."]
    if extra_chars:
        keep_always.extend(extra_chars)

    chars = []
    for ch, freq in counter.most_common():
        if freq >= min_freq or ch in keep_always:
            chars.append(ch)
    # Đảm bảo các ký tự keep_always có mặt dù không xuất hiện trong train
    for ch in keep_always:
        if ch not in chars:
            chars.append(ch)

    # Gán id: 0=PAD, 1=UNK, rồi các ký tự
    char2id: dict[str, int] = {PAD_TOKEN: PAD_IDX, UNK_TOKEN: UNK_IDX}
    id2char: dict[int, str] = {PAD_IDX: PAD_TOKEN, UNK_IDX: UNK_TOKEN}
    for i, ch in enumerate(chars, start=2):
        char2id[ch] = i
        id2char[i] = ch

    vocab = {
        "char2id": char2id,
        "id2char": {str(k): v for k, v in id2char.items()},
        "size": len(char2id),
        "pad_idx": PAD_IDX,
        "unk_idx": UNK_IDX,
        "pad_token": PAD_TOKEN,
        "unk_token": UNK_TOKEN,
        "n_train_samples": int(len(train_df)),
        "min_freq": int(min_freq),
        "top20": chars[:20],
        "rare_chars_kept": [c for c in chars if counter.get(c, 0) < min_freq],
    }
    return vocab


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    import yaml
    with open("config.yaml", "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    tk = cfg["tokenizer"]
    train_df = pd.read_csv("dataset/processed/train.csv", encoding="utf-8")
    logger.info("Đọc train.csv: %d dòng", len(train_df))

    vocab = build_vocab(
        train_df,
        text_column="text",
        min_freq=tk.get("vocab_min_freq", 1),
        extra_chars=tk.get("preserve_chars"),
    )

    out_dir = Path("artifacts")
    out_dir.mkdir(exist_ok=True)

    with open(out_dir / "vocab.json", "w", encoding="utf-8") as f:
        json.dump(vocab, f, ensure_ascii=False, indent=2)

    preprocess_cfg = {
        "version": 1,
        "level": tk.get("level", "char"),
        "max_len": int(tk["max_len"]),
        "lowercase": bool(tk.get("lowercase", False)),
        "pad_token": PAD_TOKEN,
        "unk_token": UNK_TOKEN,
        "pad_idx": PAD_IDX,
        "unk_idx": UNK_IDX,
        "vocab_size": vocab["size"],
        "vocab_file": "artifacts/vocab.json",
    }
    with open(out_dir / "preprocess_config.json", "w", encoding="utf-8") as f:
        json.dump(preprocess_cfg, f, ensure_ascii=False, indent=2)

    print("\n=== VOCAB ===")
    print(f"  Vocab size:     {vocab['size']}")
    print(f"  PAD idx:        {vocab['pad_idx']}")
    print(f"  UNK idx:        {vocab['unk_idx']}")
    print(f"  Top 20 ký tự:   {vocab['top20']}")
    print(f"  Số ký tự hiếm:  {len(vocab['rare_chars_kept'])}")
    print(f"  max_len:        {preprocess_cfg['max_len']}")
    print(f"  lowercase:      {preprocess_cfg['lowercase']}")
    print(f"  → Đã ghi:       artifacts/vocab.json")
    print(f"  → Đã ghi:       artifacts/preprocess_config.json")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())