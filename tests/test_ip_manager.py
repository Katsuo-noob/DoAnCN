"""Test IPManager — record, maybe_block, is_blocked, unblock, expire.

Spec thực tế (verified):
  - is_blocked(ip) -> BlockedIP | None
    * Truthy = đang bị block (active + chưa hết hạn)
    * None / falsy = không bị block
  - record_event_and_maybe_block(ip, risk) -> BlockedIP | None
    * Trả BlockedIP nếu vừa block, None nếu chưa đủ threshold
  - unblock(ip, removed_by) -> (bool, str)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest


# ============================================================
# Fixtures
# ============================================================
@pytest.fixture
def ipm(app):
    with app.app_context():
        from app.extensions import db
        from app.models.blocked_ip import BlockedIP
        from app.security.ip_manager import get_ip_manager, reset_cache

        BlockedIP.query.delete()
        db.session.commit()
        reset_cache()

        yield get_ip_manager()

        BlockedIP.query.delete()
        db.session.commit()
        reset_cache()


def _make_critical_events(app, ip: str, count: int, minutes_ago: int = 0):
    """Tạo `count` SecurityEvent critical trong DB."""
    from app.extensions import db
    from app.models.security_event import SecurityEvent

    now = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    for i in range(count):
        db.session.add(SecurityEvent(
            timestamp=now,
            source_ip=ip,
            method="GET",
            endpoint="/test",
            prediction="SQL_INJECTION",
            label=1,
            confidence=0.95,
            model_name="cnn_1d",
            risk_level="critical",
            action="block",
            request_id=f"test-{ip}-{i}",
        ))
    db.session.commit()


# ============================================================
# 1. is_blocked — truthy / falsy
# ============================================================
class TestIsBlocked:
    def test_not_blocked_when_no_record(self, app, ipm):
        """IP chưa từng bị block -> is_blocked trả None/falsy."""
        with app.app_context():
            result = ipm.is_blocked("1.2.3.4")
            assert not result, f"Kỳ vọng falsy, nhận {result!r}"

    def test_not_blocked_after_unblock(self, app, ipm):
        """Block rồi unblock -> is_blocked = falsy."""
        with app.app_context():
            _make_critical_events(app, "1.2.3.4", count=3)
            for _ in range(3):
                ipm.record_event_and_maybe_block("1.2.3.4", "critical")
            assert ipm.is_blocked("1.2.3.4")  # truthy

            ok, msg = ipm.unblock("1.2.3.4", removed_by="test")
            assert ok is True
            assert not ipm.is_blocked("1.2.3.4")

    def test_expired_block_not_active(self, app, ipm):
        """BlockedIP hết hạn -> is_blocked = falsy."""
        from app.extensions import db
        from app.models.blocked_ip import BlockedIP

        with app.app_context():
            now = datetime.now(timezone.utc)
            db.session.add(BlockedIP(
                ip_address="2.3.4.5",
                reason="expired test",
                created_at=now - timedelta(hours=1),
                expires_at=now - timedelta(minutes=1),
                status="active",
            ))
            db.session.commit()

            result = ipm.is_blocked("2.3.4.5")
            assert not result, f"Block hết hạn phải falsy, nhận {result!r}"


# ============================================================
# 2. record_event_and_maybe_block
# ============================================================
class TestRecordAndBlock:
    def test_below_threshold_not_blocked(self, app, ipm):
        """2 critical < threshold 3 -> is_blocked = falsy."""
        with app.app_context():
            _make_critical_events(app, "5.6.7.8", count=2)
            for _ in range(2):
                ipm.record_event_and_maybe_block("5.6.7.8", "critical")
            assert not ipm.is_blocked("5.6.7.8")

    def test_reach_threshold_blocks(self, app, ipm):
        """3 critical >= threshold 3 -> is_blocked = truthy."""
        with app.app_context():
            _make_critical_events(app, "9.10.11.12", count=3)
            for _ in range(3):
                ipm.record_event_and_maybe_block("9.10.11.12", "critical")
            assert ipm.is_blocked("9.10.11.12")

    def test_only_critical_counts(self, app, ipm):
        """5 high không đủ block (chỉ critical đếm)."""
        with app.app_context():
            for _ in range(5):
                ipm.record_event_and_maybe_block("13.14.15.16", "high")
            assert not ipm.is_blocked("13.14.15.16")

    def test_outside_window_not_counted(self, app, ipm):
        """3 critical cũ 10 phút (ngoài window 5 phút) -> không block."""
        with app.app_context():
            _make_critical_events(app, "17.18.19.20", count=3, minutes_ago=10)
            for _ in range(3):
                ipm.record_event_and_maybe_block("17.18.19.20", "critical")
            assert not ipm.is_blocked("17.18.19.20")


# ============================================================
# 3. BlockedIP record — fields
# ============================================================
class TestBlockedRecord:
    def test_block_record_has_correct_fields(self, app, ipm):
        from app.models.blocked_ip import BlockedIP

        with app.app_context():
            _make_critical_events(app, "21.22.23.24", count=3)
            for _ in range(3):
                ipm.record_event_and_maybe_block("21.22.23.24", "critical")

            row = BlockedIP.query.filter_by(
                ip_address="21.22.23.24", status="active"
            ).first()
            assert row is not None
            assert row.reason is not None and len(row.reason) > 0

            now = datetime.now(timezone.utc)
            expires = row.expires_at.replace(tzinfo=timezone.utc) \
                if row.expires_at.tzinfo is None else row.expires_at
            diff = (expires - now).total_seconds() / 60
            assert 14 <= diff <= 16, f"expires_at lệch {diff} phút, kỳ vọng ~15"


# ============================================================
# 4. unblock
# ============================================================
class TestUnblock:
    def test_unblock_active_block(self, app, ipm):
        from app.models.blocked_ip import BlockedIP

        with app.app_context():
            _make_critical_events(app, "25.26.27.28", count=3)
            for _ in range(3):
                ipm.record_event_and_maybe_block("25.26.27.28", "critical")

            ok, msg = ipm.unblock("25.26.27.28", removed_by="admin")
            assert ok is True

            row = BlockedIP.query.filter_by(ip_address="25.26.27.28").first()
            assert row is not None
            assert row.status == "removed"

    def test_unblock_nonexistent_fails(self, app, ipm):
        with app.app_context():
            ok, msg = ipm.unblock("99.99.99.99", removed_by="admin")
            assert ok is False
            assert msg is not None and len(msg) > 0


# ============================================================
# 5. Singleton
# ============================================================
class TestSingleton:
    def test_same_instance(self, app):
        from app.security.ip_manager import get_ip_manager
        with app.app_context():
            m1 = get_ip_manager()
            m2 = get_ip_manager()
            assert m1 is m2


# ============================================================
# 6. reset_cache
# ============================================================
class TestResetCache:
    def test_reset_idempotent(self, app):
        from app.security.ip_manager import reset_cache
        with app.app_context():
            for _ in range(3):
                reset_cache()


# ============================================================
# 7. Threshold từ DB
# ============================================================
class TestThresholdFromDb:
    def test_change_block_threshold(self, app):
        """block_threshold=5 -> 3 critical không đủ block."""
        from app.extensions import db
        from app.models.system_setting import SystemSetting
        from app.security.ip_manager import get_ip_manager, reset_cache
        from app.models.blocked_ip import BlockedIP

        with app.app_context():
            BlockedIP.query.delete()
            db.session.commit()

            row = SystemSetting.query.get("block_threshold")
            orig = row.value
            row.value = "5"
            db.session.commit()
            reset_cache()

            try:
                _make_critical_events(app, "50.51.52.53", count=3)
                ipm = get_ip_manager()
                for _ in range(3):
                    ipm.record_event_and_maybe_block("50.51.52.53", "critical")
                assert not ipm.is_blocked("50.51.52.53")
            finally:
                row = SystemSetting.query.get("block_threshold")
                row.value = orig
                db.session.commit()
                reset_cache()