"""Tokenizer utils — chỉ dùng trong training script."""
from __future__ import annotations

from pathlib import Path

from app.deep_learning.preprocessing import Preprocessor


def load_preprocessor(artifacts_dir: str | Path = "artifacts") -> Preprocessor:
    """Load preprocessor từ artifacts (dùng chung cho mọi nơi)."""
    return Preprocessor.from_artifacts(artifacts_dir)