"""Module preprocessing DÙNG CHUNG cho train và inference.

Tuyệt đối không sửa logic của file này giữa training và inference.
Mọi thay đổi phải bump version trong preprocess_config.json.
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import numpy as np

_SMART = {
    "\u2018": "'", "\u2019": "'",
    "\u201c": '"', "\u201d": '"',
    "\u2032": "'", "\u2033": '"',
    "\u2013": "-", "\u2014": "-",
}


class Preprocessor:
    """Character-level preprocessor + tokenizer + padding.

    Usage:
        p = Preprocessor.from_artifacts("artifacts")
        ids = p.transform("' OR 1=1 --")   # → np.array([...], dtype=int32)
    """

    def __init__(self, vocab: dict, config: dict):
        self.char2id: dict[str, int] = vocab["char2id"]
        self.pad_idx: int = vocab["pad_idx"]
        self.unk_idx: int = vocab["unk_idx"]
        self.max_len: int = int(config["max_len"])
        self.lowercase: bool = bool(config.get("lowercase", False))
        self.version: int = int(config.get("version", 1))

    @classmethod
    def from_artifacts(cls, artifacts_dir: str | Path) -> "Preprocessor":
        d = Path(artifacts_dir)
        vocab = json.load(open(d / "vocab.json", encoding="utf-8"))
        cfg = json.load(open(d / "preprocess_config.json", encoding="utf-8"))
        return cls(vocab, cfg)

    def normalize(self, text: str) -> str:
        """Bước normalize — PHẢI giống hệt clean_dataset."""
        if not isinstance(text, str):
            return ""
        s = unicodedata.normalize("NFKC", text)
        for k, v in _SMART.items():
            s = s.replace(k, v)
        s = s.strip()
        if self.lowercase:
            s = s.lower()
        return s

    def encode(self, text: str) -> list[int]:
        """Chuỗi → list id (chưa padding)."""
        s = self.normalize(text)
        return [self.char2id.get(ch, self.unk_idx) for ch in s]

    def pad(self, ids: list[int]) -> np.ndarray:
        """Padding/truncation về max_len."""
        n = len(ids)
        if n >= self.max_len:
            ids = ids[: self.max_len]
        else:
            ids = ids + [self.pad_idx] * (self.max_len - n)
        return np.asarray(ids, dtype=np.int32)

    def transform(self, text: str) -> np.ndarray:
        """Chuỗi đơn → array max_len."""
        return self.pad(self.encode(text))

    def transform_batch(self, texts: list[str]) -> np.ndarray:
        """Nhiều chuỗi → array [N, max_len]."""
        return np.stack([self.transform(t) for t in texts], axis=0)