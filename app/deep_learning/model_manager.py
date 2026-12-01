"""ModelManager — singleton quản lý InferenceService + hot-swap."""
from __future__ import annotations

import logging
import threading
from typing import Optional

from flask import Flask

from app.deep_learning.inference import InferenceService

logger = logging.getLogger(__name__)


class ModelManager:
    """Singleton — load 1 lần, cung cấp service cho cả app."""

    _instance: Optional["ModelManager"] = None
    _instance_lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init()
        return cls._instance

    def _init(self):
        self._service = InferenceService()
        self._lock = threading.RLock()
        self._app: Optional[Flask] = None
        self._artifacts_root = "artifacts"

    # ---------- Setup ----------
    def init_app(self, app: Flask):
        """Gọi trong create_app() — load model active từ DB."""
        self._app = app
        self._artifacts_root = app.config.get("MODEL_DIR", "artifacts")

        # Đọc active model từ DB, fallback về config
        active = None
        try:
            with app.app_context():
                from app.models.system_setting import SystemSetting
                row = SystemSetting.query.get("active_model")
                if row is not None:
                    active = row.value
        except Exception as e:
            logger.warning("Không đọc được active_model từ DB: %s", e)

        if not active:
            active = app.config.get("MODEL_ACTIVE", "cnn_1d")
            logger.info("Dùng model active từ config: %s", active)

        self._load(active)

        # Warm-up: gọi predict 1 lần với dummy để build graph
        if self._service.is_ready:
            try:
                self._service.predict("warmup dummy input")
                logger.info("Model warm-up xong")
            except Exception as e:
                logger.warning("Warm-up lỗi: %s", e)

    # ---------- Internal ----------
    def _load(self, model_name: str) -> bool:
        with self._lock:
            ok = self._service.load(model_name, self._artifacts_root)
            if ok:
                self._persist_active(model_name)
            return ok

    def _persist_active(self, model_name: str):
        """Lưu active_model vào DB."""
        if not self._app:
            return
        try:
            with self._app.app_context():
                from app.extensions import db
                from app.models.system_setting import SystemSetting
                row = SystemSetting.query.get("active_model")
                if row is None:
                    row = SystemSetting(
                        key="active_model", value=model_name,
                        value_type="string",
                        description="Model Deep Learning đang active",
                    )
                    db.session.add(row)
                else:
                    row.value = model_name
                db.session.commit()
        except Exception as e:
            logger.warning("Không lưu được active_model vào DB: %s", e)

    # ---------- Public API ----------
    def get_service(self) -> InferenceService:
        return self._service

    def is_ready(self) -> bool:
        return self._service.is_ready

    def current_model(self) -> str:
        return self._service.model_name

    def switch_model(self, model_name: str) -> tuple[bool, str]:
        """Admin đổi model — hot-swap không restart.

        Returns: (success, message)
        """
        if model_name not in ("cnn_1d", "cnn_bilstm"):
            return False, f"Model không hợp lệ: {model_name}"

        if model_name == self.current_model():
            return True, f"{model_name} đã là model active"

        logger.info("Switching model → %s", model_name)
        ok = self._load(model_name)
        if ok:
            return True, f"Đã chuyển sang {model_name}"
        return False, f"Load {model_name} thất bại: {self._service.last_error}"

    def status(self) -> dict:
        return self._service.status()


def get_model_manager() -> ModelManager:
    """Helper — dùng trong blueprint."""
    return ModelManager()