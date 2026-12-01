"""SecurityLogger — ghi SecurityEvent an toàn, fail-safe."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from app.extensions import db
from app.models.security_event import SecurityEvent

logger = logging.getLogger(__name__)


class SecurityLogger:
    """Ghi sự kiện bảo mật vào DB. Không throw exception ra ngoài."""

    def log_event(
        self,
        *,
        source_ip: str,
        method: str,
        endpoint: str,
        prediction: str,
        label: int,
        confidence: float,
        model_name: str,
        inference_time_ms: float,
        risk_level: str,
        action: str,
        input_summary: str = "",
        request_id: Optional[str] = None,
        user_agent: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Optional[int]:
        """Ghi 1 event, trả về event_id hoặc None nếu lỗi."""
        try:
            ev = SecurityEvent(
                timestamp=datetime.now(timezone.utc),
                request_id=request_id,
                source_ip=source_ip[:45] if source_ip else "unknown",
                method=method[:10] if method else "?",
                endpoint=endpoint[:255] if endpoint else None,
                user_agent=user_agent[:512] if user_agent else None,
                input_summary=input_summary[:2000] if input_summary else None,
                prediction=prediction,
                label=int(label),
                confidence=float(confidence),
                model_name=model_name,
                inference_time_ms=float(inference_time_ms),
                risk_level=risk_level,
                action=action,
                notes=notes,
            )
            db.session.add(ev)
            db.session.commit()
            return ev.id
        except Exception as e:
            # Fail-safe: rollback + log warning, không throw
            logger.exception("Không ghi được SecurityEvent: %s", e)
            try:
                db.session.rollback()
            except Exception:
                pass
            return None

    def count_events_by_ip(
        self,
        ip: str,
        risk_level: str | None = None,
        action: str | None = None,
        since: datetime | None = None,
    ) -> int:
        """Đếm event của 1 IP (dùng cho IPManager)."""
        try:
            q = SecurityEvent.query.filter_by(source_ip=ip)
            if risk_level:
                q = q.filter_by(risk_level=risk_level)
            if action:
                q = q.filter_by(action=action)
            if since:
                q = q.filter(SecurityEvent.timestamp >= since)
            return q.count()
        except Exception as e:
            logger.exception("Lỗi count_events_by_ip: %s", e)
            return 0


# Singleton helper
_logger_instance: Optional[SecurityLogger] = None


def get_security_logger() -> SecurityLogger:
    global _logger_instance
    if _logger_instance is None:
        _logger_instance = SecurityLogger()
    return _logger_instance