"""RiskEngine — map (label, confidence) → risk_level + action."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class RiskDecision:
    risk_level: str    # "low" | "medium" | "high" | "critical"
    action: str        # "allow" | "alert" | "block"
    reason: str


class RiskEngine:
    """Tính risk level từ confidence + ngưỡng. Không phụ thuộc Flask."""

    def __init__(
        self,
        low_max: float = 0.50,
        medium_max: float = 0.70,
        high_max: float = 0.90,
    ):
        # Validate ngưỡng đơn điệu tăng
        if not (0.0 < low_max < medium_max < high_max <= 1.0):
            raise ValueError(
                f"Ngưỡng phải thỏa 0 < low < medium < high ≤ 1. "
                f"Nhận: {low_max}, {medium_max}, {high_max}"
            )
        self.low_max = low_max
        self.medium_max = medium_max
        self.high_max = high_max

    def evaluate(self, label: int, confidence: float) -> RiskDecision:
        """Tính risk + action từ kết quả model."""
        confidence = max(0.0, min(1.0, float(confidence)))

        # Normal → luôn low/allow
        if int(label) == 0:
            return RiskDecision(
                risk_level="low",
                action="allow",
                reason=f"Model dự đoán NORMAL (confidence={confidence:.3f})",
            )

        # SQL_INJECTION → phân loại theo confidence
        if confidence < self.low_max:
            return RiskDecision(
                risk_level="low",
                action="allow",
                reason=f"SQLi nhưng confidence thấp ({confidence:.3f} < {self.low_max})",
            )
        if confidence < self.medium_max:
            return RiskDecision(
                risk_level="medium",
                action="alert",
                reason=f"SQLi medium ({self.low_max} ≤ {confidence:.3f} < {self.medium_max})",
            )
        if confidence < self.high_max:
            return RiskDecision(
                risk_level="high",
                action="alert",
                reason=f"SQLi high ({self.medium_max} ≤ {confidence:.3f} < {self.high_max})",
            )
        return RiskDecision(
            risk_level="critical",
            action="block",
            reason=f"SQLi critical (confidence={confidence:.3f} ≥ {self.high_max})",
        )

    def from_settings(self, settings: dict) -> "RiskEngine":
        """Cập nhật ngưỡng từ dict (VD đọc từ DB). Trả về self để chain."""
        try:
            low = float(settings.get("risk_low_max", self.low_max))
            med = float(settings.get("risk_medium_max", self.medium_max))
            high = float(settings.get("risk_high_max", self.high_max))
            return RiskEngine(low, med, high)
        except Exception as e:
            logger.warning("Không cập nhật được ngưỡng từ settings: %s", e)
            return self


# ---------- Load từ DB (mỗi request đọc DB có thể chậm, nên cache ngắn) ----------
_engine_cache: Optional[RiskEngine] = None
_cache_ts: float = 0.0
_CACHE_TTL_SEC = 30.0  # giây


def get_risk_engine(force_reload: bool = False) -> RiskEngine:
    """Trả RiskEngine với ngưỡng đọc từ system_settings.

    Cache 30 giây để tránh query DB mỗi request.
    """
    global _engine_cache, _cache_ts
    import time as _t

    now = _t.time()
    if _engine_cache is not None and not force_reload and (now - _cache_ts) < _CACHE_TTL_SEC:
        return _engine_cache

    # Đọc từ DB
    try:
        from app.models.system_setting import SystemSetting
        settings = {}
        for key in ("risk_low_max", "risk_medium_max", "risk_high_max"):
            row = SystemSetting.query.get(key)
            if row is not None:
                settings[key] = row.value
        engine = RiskEngine().from_settings(settings)
    except Exception as e:
        logger.warning("Không đọc được risk settings từ DB, dùng default: %s", e)
        engine = RiskEngine()

    _engine_cache = engine
    _cache_ts = now
    return engine


def reset_cache():
    """Chỉ dùng trong test hoặc khi admin đổi ngưỡng (cần load lại ngay)."""
    global _engine_cache, _cache_ts
    _engine_cache = None
    _cache_ts = 0.0 