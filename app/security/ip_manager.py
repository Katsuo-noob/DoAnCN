"""IPManager — sliding window + block IP theo chính sách."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.extensions import db
from app.models.blocked_ip import BlockedIP
from app.models.security_event import SecurityEvent

logger = logging.getLogger(__name__)


@dataclass
class BlockResult:
    blocked: bool           # IP có đang bị block không (sau khi check)
    newly_blocked: bool     # IP vừa bị block trong lần check này
    expires_at: Optional[datetime]
    reason: str


class IPManager:
    def __init__(
        self,
        critical_threshold: int = 3,
        window_minutes: int = 5,
        block_duration_minutes: int = 15,
    ):
        self.critical_threshold = max(1, int(critical_threshold))
        self.window_minutes = max(1, int(window_minutes))
        self.block_duration_minutes = max(1, int(block_duration_minutes))

    # ---------- Check ----------
    def is_blocked(self, ip: str) -> Optional[BlockedIP]:
        """Trả BlockedIP đang active nếu có, None nếu không."""
        try:
            now = datetime.now(timezone.utc)
            row = (
                BlockedIP.query
                .filter_by(ip_address=ip, status="active")
                .filter(
                    (BlockedIP.expires_at.is_(None)) | (BlockedIP.expires_at > now)
                )
                .order_by(BlockedIP.id.desc())
                .first()
            )
            return row
        except Exception as e:
            logger.exception("Lỗi is_blocked: %s", e)
            return None

    # ---------- Record & maybe block ----------
    def record_event_and_maybe_block(
        self, ip: str, risk_level: str
    ) -> BlockResult:
        """Ghi nhận 1 sự kiện; nếu đủ critical → block IP.

        Chỉ đếm critical events trong cửa sổ `window_minutes` gần nhất.
        """
        # Nếu đang bị block → trả ngay
        existing = self.is_blocked(ip)
        if existing is not None:
            return BlockResult(
                blocked=True, newly_blocked=False,
                expires_at=existing.expires_at,
                reason=f"IP đang bị block (reason={existing.reason})",
            )

        # Nếu không phải critical → không xét block
        if risk_level != "critical":
            return BlockResult(
                blocked=False, newly_blocked=False,
                expires_at=None, reason="Không phải critical event",
            )

        # Đếm critical events trong window
        try:
            since = datetime.now(timezone.utc) - timedelta(minutes=self.window_minutes)
            count = (
                SecurityEvent.query
                .filter_by(source_ip=ip, risk_level="critical")
                .filter(SecurityEvent.timestamp >= since)
                .count()
            )
        except Exception as e:
            logger.exception("Lỗi đếm critical events: %s", e)
            return BlockResult(
                blocked=False, newly_blocked=False,
                expires_at=None, reason=f"Lỗi DB: {e}",
            )

        if count < self.critical_threshold:
            return BlockResult(
                blocked=False, newly_blocked=False,
                expires_at=None,
                reason=f"Mới {count}/{self.critical_threshold} critical events "
                       f"trong {self.window_minutes} phút",
            )

        # Đủ ngưỡng → block
        return self._block_ip(
            ip,
            reason=f"{count} critical events trong {self.window_minutes} phút",
        )

    # ---------- Block / Unblock ----------
    def _block_ip(self, ip: str, reason: str) -> BlockResult:
        expires = datetime.now(timezone.utc) + timedelta(
            minutes=self.block_duration_minutes
        )
        try:
            row = BlockedIP(
                ip_address=ip,
                reason=reason[:255],
                expires_at=expires,
                status="active",
            )
            db.session.add(row)
            db.session.commit()
            logger.warning(
                "BLOCK IP %s đến %s. Lý do: %s",
                ip, expires.isoformat(), reason,
            )
            return BlockResult(
                blocked=True, newly_blocked=True,
                expires_at=expires, reason=reason,
            )
        except Exception as e:
            logger.exception("Lỗi ghi block IP: %s", e)
            try:
                db.session.rollback()
            except Exception:
                pass
            return BlockResult(
                blocked=False, newly_blocked=False,
                expires_at=None, reason=f"Lỗi block: {e}",
            )

    def unblock(self, ip: str, removed_by: str = "system") -> tuple[bool, str]:
        """Admin gỡ block IP. Trả (success, message)."""
        try:
            now = datetime.now(timezone.utc)
            rows = (
                BlockedIP.query
                .filter_by(ip_address=ip, status="active")
                .all()
            )
            if not rows:
                return False, f"IP {ip} không có trong danh sách block"

            for r in rows:
                r.status = "removed"
                r.removed_by = removed_by
                r.removed_at = now
            db.session.commit()
            logger.info("UNBLOCK IP %s (by=%s)", ip, removed_by)
            return True, f"Đã gỡ block cho {ip} ({len(rows)} bản ghi)"
        except Exception as e:
            logger.exception("Lỗi unblock: %s", e)
            try:
                db.session.rollback()
            except Exception:
                pass
            return False, str(e)

    def expire_stale(self) -> int:
        """Đánh dấu expired cho các block đã hết hạn. Trả số dòng cập nhật."""
        try:
            now = datetime.now(timezone.utc)
            rows = (
                BlockedIP.query
                .filter_by(status="active")
                .filter(BlockedIP.expires_at.isnot(None))
                .filter(BlockedIP.expires_at <= now)
                .all()
            )
            for r in rows:
                r.status = "expired"
            if rows:
                db.session.commit()
                logger.info("Đã đánh dấu %d IP hết hạn", len(rows))
            return len(rows)
        except Exception as e:
            logger.exception("Lỗi expire_stale: %s", e)
            try:
                db.session.rollback()
            except Exception:
                pass
            return 0

    def list_active_blocks(self) -> list[BlockedIP]:
        try:
            now = datetime.now(timezone.utc)
            return (
                BlockedIP.query
                .filter_by(status="active")
                .filter(
                    (BlockedIP.expires_at.is_(None)) | (BlockedIP.expires_at > now)
                )
                .order_by(BlockedIP.created_at.desc())
                .all()
            )
        except Exception as e:
            logger.exception("Lỗi list_active_blocks: %s", e)
            return []


# Singleton
_ip_mgr_instance: Optional[IPManager] = None


def get_ip_manager(force_reload: bool = False) -> IPManager:
    """Trả IPManager đọc cấu hình từ DB (cache 30s)."""
    global _ip_mgr_instance, _ip_mgr_cache_ts
    import time as _t

    if _ip_mgr_instance is not None and not force_reload:
        if (_t.time() - _ip_mgr_cache_ts) < 30.0:
            return _ip_mgr_instance

    threshold = 3
    window = 5
    duration = 15
    try:
        from app.models.system_setting import SystemSetting
        row = SystemSetting.query.get("block_threshold")
        if row is not None:
            threshold = int(float(row.value))
        row = SystemSetting.query.get("block_window_minutes")
        if row is not None:
            window = int(float(row.value))
        row = SystemSetting.query.get("block_duration_minutes")
        if row is not None:
            duration = int(float(row.value))
    except Exception as e:
        logger.warning("Không đọc được block settings từ DB, dùng default: %s", e)

    _ip_mgr_instance = IPManager(threshold, window, duration)
    _ip_mgr_cache_ts = _t.time()
    return _ip_mgr_instance


_ip_mgr_cache_ts: float = 0.0


def reset_cache():
    global _ip_mgr_instance, _ip_mgr_cache_ts
    _ip_mgr_instance = None
    _ip_mgr_cache_ts = 0.0