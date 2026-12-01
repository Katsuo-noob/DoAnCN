"""Pytest fixtures dùng chung — BẢN AN TOÀN (import dialect trước)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

# ============================================================
# CRITICAL: Import dialect sqlite TRƯỚC để đăng ký
# — @compiles(BigInteger, "sqlite") cần dialect đã đăng ký.
# ============================================================
import sqlalchemy.dialects.sqlite  # noqa: F401
from sqlalchemy import BigInteger
from sqlalchemy.ext.compiler import compiles


@compiles(BigInteger, "sqlite")
def _bigint_as_int_on_sqlite(type_, compiler, **kw):
    """SQLite không auto-increment BIGINT PK — render thành INTEGER."""
    return "INTEGER"


# ============================================================
# Giờ mới import app + models (đảm bảo override có hiệu lực).
# ============================================================
import pytest

from app import create_app
from app.extensions import db as _db
from app.models.admin_log import AdminLog
from app.models.blocked_ip import BlockedIP
from app.models.security_event import SecurityEvent
from app.models.system_setting import SystemSetting
from app.models.user import User


# ============================================================
# Fixtures
# ============================================================
@pytest.fixture(scope="session")
def app():
    os.environ["FLASK_ENV"] = "testing"

    app = create_app()
    app.config.update({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "LOGIN_DISABLED": False,
    })

    with app.app_context():
        from app import models  # noqa: F401
        _db.create_all()
        _seed_base_data()

    yield app

    with app.app_context():
        _db.session.remove()
        _db.drop_all()


def _seed_base_data():
    """Seed admin + system settings (idempotent)."""
    if User.query.filter_by(username="admin").first() is None:
        admin = User(
            username="admin",
            email="admin@test.local",
            is_active_flag=True,
            is_admin=True,
        )
        admin.set_password("Admin@123456")
        _db.session.add(admin)

    default_settings = {
        "active_model": ("cnn_1d", "string"),
        "monitor_mode": ("true", "bool"),
        "risk_low_max": ("0.50", "float"),
        "risk_medium_max": ("0.70", "float"),
        "risk_high_max": ("0.90", "float"),
        "block_threshold": ("3", "int"),
        "block_window_minutes": ("5", "int"),
        "block_duration_minutes": ("15", "int"),
    }
    for k, (v, t) in default_settings.items():
        if SystemSetting.query.get(k) is None:
            _db.session.add(SystemSetting(key=k, value=v, value_type=t))

    _db.session.commit()


@pytest.fixture
def db(app):
    with app.app_context():
        yield _db


@pytest.fixture
def admin_user(app):
    with app.app_context():
        return User.query.filter_by(username="admin").first()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def logged_in_client(app, admin_user):
    with app.test_client() as c:
        r = c.post("/auth/login", data={
            "username": "admin",
            "password": "Admin@123456",
        }, follow_redirects=False)
        assert r.status_code == 302, \
            f"Login fixture fail: status={r.status_code}, body={r.get_data(as_text=True)[:200]}"
        yield c


@pytest.fixture
def sample_events(app):
    """Tạo 5 event mẫu: 3 normal + 2 sqli."""
    with app.app_context():
        now = datetime.now(timezone.utc)
        events = [
            SecurityEvent(
                timestamp=now - timedelta(hours=1),
                source_ip="192.168.1.10", method="GET",
                endpoint="/products", prediction="NORMAL", label=0,
                confidence=0.05, model_name="cnn_1d",
                risk_level="low", action="allow",
                request_id="test-req-1",
            ),
            SecurityEvent(
                timestamp=now - timedelta(hours=2),
                source_ip="192.168.1.11", method="POST",
                endpoint="/login", prediction="NORMAL", label=0,
                confidence=0.08, model_name="cnn_1d",
                risk_level="low", action="allow",
                request_id="test-req-2",
            ),
            SecurityEvent(
                timestamp=now - timedelta(hours=3),
                source_ip="10.0.0.5", method="GET",
                endpoint="/search?q=abc", prediction="NORMAL", label=0,
                confidence=0.12, model_name="cnn_1d",
                risk_level="medium", action="alert",
                request_id="test-req-3",
            ),
            SecurityEvent(
                timestamp=now - timedelta(minutes=30),
                source_ip="10.0.0.99", method="GET",
                endpoint="/products?id=1'+OR+'1'='1", prediction="SQL_INJECTION", label=1,
                confidence=0.98, model_name="cnn_1d",
                risk_level="critical", action="block",
                request_id="test-req-4",
                input_summary="id=1' OR '1'='1",
            ),
            SecurityEvent(
                timestamp=now - timedelta(minutes=15),
                source_ip="10.0.0.99", method="POST",
                endpoint="/login", prediction="SQL_INJECTION", label=1,
                confidence=0.92, model_name="cnn_1d",
                risk_level="critical", action="alert",
                request_id="test-req-5",
                input_summary="username=admin'--",
            ),
        ]
        for e in events:
            _db.session.add(e)
        _db.session.commit()
        return [e.id for e in events]


@pytest.fixture
def sample_blocked_ip(app):
    with app.app_context():
        now = datetime.now(timezone.utc)
        b = BlockedIP(
            ip_address="10.0.0.99",
            reason="test fixture",
            created_at=now,
            expires_at=now + timedelta(minutes=15),
            status="active",
        )
        _db.session.add(b)
        _db.session.commit()
        return b.ip_address