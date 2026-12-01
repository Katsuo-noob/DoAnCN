"""Inference Service — load model 1 lần, thread-safe, dự đoán nhanh."""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Optional

import numpy as np
import tensorflow as tf

from app.deep_learning.preprocessing import Preprocessor

logger = logging.getLogger(__name__)


class InferenceService:
    """Wrapper cho model đã train + preprocessor + threshold.

    Thread-safe: dùng lock khi hot-swap.
    """

    def __init__(self):
        self._lock = threading.RLock()
        self._model: Optional[tf.keras.Model] = None
        self._pre: Optional[Preprocessor] = None
        self._threshold: float = 0.5
        self._model_name: str = ""
        self._ready: bool = False
        self._last_error: Optional[str] = None
        self._load_time_ms: float = 0.0

    # ---------- Properties ----------
    @property
    def is_ready(self) -> bool:
        return self._ready

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def threshold(self) -> float:
        return self._threshold

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    # ---------- Load / swap ----------
    def load(self, model_name: str, artifacts_root: str | Path) -> bool:
        """Load model + preprocessor + threshold. Trả True nếu thành công."""
        art = Path(artifacts_root) / model_name
        model_path = art / "best_model.keras"
        threshold_path = art / "threshold.json"
        # Preprocessor dùng chung (vocab ở gốc artifacts/, không phải trong model dir)
        pre_dir = Path(artifacts_root)

        if not model_path.exists():
            self._last_error = f"Không tìm thấy {model_path}"
            logger.error(self._last_error)
            return False

        with self._lock:
            try:
                t0 = time.perf_counter()
                logger.info("Loading model %s từ %s", model_name, model_path)
                model = tf.keras.models.load_model(model_path, compile=False)
                # compile lại với optimizer rẻ để tránh warning
                model.compile(optimizer="adam", loss="binary_crossentropy")

                pre = Preprocessor.from_artifacts(pre_dir)

                threshold = 0.5
                if threshold_path.exists():
                    tj = json.load(open(threshold_path, encoding="utf-8"))
                    threshold = float(tj.get("best_threshold", 0.5))

                self._model = model
                self._pre = pre
                self._threshold = threshold
                self._model_name = model_name
                self._ready = True
                self._last_error = None
                self._load_time_ms = (time.perf_counter() - t0) * 1000.0
                logger.info(
                    "Model %s loaded in %.1fms (threshold=%.2f)",
                    model_name, self._load_time_ms, threshold,
                )
                return True
            except Exception as e:
                self._ready = False
                self._last_error = str(e)
                logger.exception("Lỗi load model %s: %s", model_name, e)
                return False

    # ---------- Predict ----------
    def predict(self, text: str) -> dict:
        """Dự đoán 1 chuỗi.

        Returns:
            {
                "label": 0/1,
                "confidence": float,       # xác suất SQLi
                "prediction": "NORMAL" | "SQL_INJECTION",
                "inference_time_ms": float,
                "model_name": str,
                "threshold": float,
                "error": Optional[str],
            }
        """
        t0 = time.perf_counter()
        error = None
        label = 0
        confidence = 0.0

        if not self._ready:
            error = "model_not_ready"
            logger.warning("InferenceService chưa sẵn sàng")
        else:
            try:
                with self._lock:
                    pre = self._pre
                    model = self._model
                    threshold = self._threshold

                ids = pre.transform(text).reshape(1, -1)
                prob = float(model.predict(ids, verbose=0).ravel()[0])
                confidence = prob
                label = 1 if prob >= threshold else 0
            except Exception as e:
                error = str(e)
                logger.exception("Lỗi predict: %s", e)

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "label": int(label),
            "confidence": float(confidence),
            "prediction": "SQL_INJECTION" if label == 1 else "NORMAL",
            "inference_time_ms": round(latency_ms, 2),
            "model_name": self._model_name or "unknown",
            "threshold": float(self._threshold),
            "error": error,
        }

    def predict_batch(self, texts: list[str]) -> list[dict]:
        """Dự đoán nhiều chuỗi — dùng batch predict nhanh hơn."""
        if not texts:
            return []
        if not self._ready:
            return [self.predict(t) for t in texts]

        t0 = time.perf_counter()
        try:
            with self._lock:
                pre = self._pre
                model = self._model
                threshold = self._threshold

            X = pre.transform_batch(texts)
            probs = model.predict(X, batch_size=64, verbose=0).ravel().tolist()
        except Exception as e:
            logger.exception("Lỗi predict_batch: %s", e)
            return [self.predict(t) for t in texts]

        total_ms = (time.perf_counter() - t0) * 1000.0
        per_item_ms = total_ms / len(texts)
        out = []
        for prob in probs:
            label = 1 if prob >= threshold else 0
            out.append({
                "label": int(label),
                "confidence": float(prob),
                "prediction": "SQL_INJECTION" if label else "NORMAL",
                "inference_time_ms": round(per_item_ms, 2),
                "model_name": self._model_name or "unknown",
                "threshold": float(threshold),
                "error": None,
            })
        return out

    # ---------- Health ----------
    def status(self) -> dict:
        return {
            "ready": self._ready,
            "model_name": self._model_name,
            "threshold": self._threshold,
            "load_time_ms": round(self._load_time_ms, 1),
            "last_error": self._last_error,
        }