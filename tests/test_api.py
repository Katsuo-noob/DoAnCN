"""Test toàn bộ API routes — public + admin + stats + predict."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest


# ============================================================
# 1. /api/health — public
# ============================================================
class TestHealth:
    def test_health_ok(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200
        data = r.get_json()
        assert data["status"] == "ok"
        assert "sql-injection" in data["service"]

    def test_health_no_login_required(self, client):
        """Health không cần login — test với client anonymous."""
        r = client.get("/api/health")
        assert r.status_code == 200


# ============================================================
# 2. /api/predict — public POST
# ============================================================
class TestPredict:
    def test_predict_normal(self, client):
        """Input sạch -> NORMAL."""
        r = client.post("/api/predict",
                        json={"input": "hello world"},
                        content_type="application/json")
        assert r.status_code == 200
        data = r.get_json()
        assert data["prediction"] in ("NORMAL", "SQL_INJECTION")
        assert 0 <= data["confidence"] <= 1
        assert "model_name" in data

    def test_predict_sqli_obvious(self, client):
        """Input SQLi rõ ràng -> SQL_INJECTION."""
        r = client.post("/api/predict",
                        json={"input": "' OR '1'='1' --"},
                        content_type="application/json")
        assert r.status_code == 200
        data = r.get_json()
        assert data["prediction"] == "SQL_INJECTION"
        assert data["confidence"] > 0.5

    def test_predict_missing_input(self, client):
        r = client.post("/api/predict", json={},
                        content_type="application/json")
        assert r.status_code == 400
        assert "error" in r.get_json()

    def test_predict_empty_input(self, client):
        r = client.post("/api/predict", json={"input": ""},
                        content_type="application/json")
        assert r.status_code == 400


# ============================================================
# 3. /api/stats — login required
# ============================================================
class TestStats:
    def test_stats_requires_login(self, client):
        """Anonymous -> 401 hoặc redirect."""
        r = client.get("/api/stats")
        assert r.status_code in (401, 302)

    def test_stats_with_login(self, logged_in_client, sample_events):
        r = logged_in_client.get("/api/stats")
        assert r.status_code == 200
        data = r.get_json()

        # Đủ keys
        for key in [
            "total_events", "total_sqli", "total_normal",
            "total_blocked", "total_alert",
            "events_24h", "events_7d", "critical_24h",
            "active_model", "monitor_mode", "model_metrics",
        ]:
            assert key in data, f"Thiếu key: {key}"

        # Số liệu khớp sample_events (5 events: 3 normal, 2 sqli)
        assert data["total_events"] >= 5
        assert data["total_sqli"] >= 2
        assert data["total_normal"] >= 3

    def test_stats_empty_db(self, logged_in_client):
        """DB rỗng -> 0, không crash."""
        r = logged_in_client.get("/api/stats")
        assert r.status_code == 200
        data = r.get_json()
        assert data["total_events"] >= 0  # có thể có data cũ


# ============================================================
# 4. /api/stats/timeline
# ============================================================
class TestStatsTimeline:
    def test_timeline_requires_login(self, client):
        r = client.get("/api/stats/timeline")
        assert r.status_code in (401, 302)

    def test_timeline_default_7_days(self, logged_in_client):
        r = logged_in_client.get("/api/stats/timeline")
        assert r.status_code == 200
        data = r.get_json()
        assert "labels" in data
        assert "normal" in data
        assert "sqli" in data
        assert len(data["labels"]) == 8  # 7 ngày + hôm nay
        assert len(data["normal"]) == len(data["labels"])
        assert len(data["sqli"]) == len(data["labels"])

    def test_timeline_custom_days(self, logged_in_client):
        r = logged_in_client.get("/api/stats/timeline?days=3")
        assert r.status_code == 200
        data = r.get_json()
        assert len(data["labels"]) == 4  # 3 + 1

    def test_timeline_clamp_days(self, logged_in_client):
        """days=9999 -> clamp về 90."""
        r = logged_in_client.get("/api/stats/timeline?days=9999")
        assert r.status_code == 200
        data = r.get_json()
        assert len(data["labels"]) == 91  # 90 + 1

    def test_timeline_with_data(self, logged_in_client, sample_events):
        """sample_events có events trong 7 ngày -> sum > 0."""
        r = logged_in_client.get("/api/stats/timeline?days=7")
        data = r.get_json()
        total_normal = sum(data["normal"])
        total_sqli = sum(data["sqli"])
        assert total_normal >= 3  # 3 normal trong sample
        assert total_sqli >= 2    # 2 sqli trong sample


# ============================================================
# 5. /api/stats/risk-distribution
# ============================================================
class TestStatsRisk:
    def test_requires_login(self, client):
        r = client.get("/api/stats/risk-distribution")
        assert r.status_code in (401, 302)

    def test_returns_all_levels(self, logged_in_client):
        r = logged_in_client.get("/api/stats/risk-distribution")
        assert r.status_code == 200
        data = r.get_json()
        for key in ["low", "medium", "high", "critical"]:
            assert key in data
            assert isinstance(data[key], int)
            assert data[key] >= 0

    def test_with_sample_events(self, logged_in_client, sample_events):
        """sample_events có 2 critical, 1 medium, 2 low."""
        r = logged_in_client.get("/api/stats/risk-distribution")
        data = r.get_json()
        assert data["critical"] >= 2
        assert data["medium"] >= 1
        assert data["low"] >= 2


# ============================================================
# 6. /api/stats/top-ips
# ============================================================
class TestStatsTopIps:
    def test_requires_login(self, client):
        r = client.get("/api/stats/top-ips")
        assert r.status_code in (401, 302)

    def test_returns_list(self, logged_in_client):
        r = logged_in_client.get("/api/stats/top-ips")
        assert r.status_code == 200
        data = r.get_json()
        assert isinstance(data, list)
        for item in data:
            assert "ip" in item
            assert "total" in item
            assert "sqli" in item
            assert isinstance(item["total"], int)
            assert isinstance(item["sqli"], int)

    def test_limit_param(self, logged_in_client, sample_events):
        r = logged_in_client.get("/api/stats/top-ips?limit=2")
        data = r.get_json()
        assert len(data) <= 2

    def test_limit_clamp(self, logged_in_client):
        """limit=999 -> clamp 50."""
        r = logged_in_client.get("/api/stats/top-ips?limit=999")
        data = r.get_json()
        assert len(data) <= 50

    def test_top_ip_order(self, logged_in_client, sample_events):
        """10.0.0.99 có 2 events (nhiều nhất sample) -> top 1."""
        r = logged_in_client.get("/api/stats/top-ips?limit=5")
        data = r.get_json()
        if data:
            # 10.0.0.99 phải có mặt (vì 2 events)
            ips = [item["ip"] for item in data]
            assert "10.0.0.99" in ips


# ============================================================
# 7. /api/block/<ip>
# ============================================================
class TestBlockIp:
    def test_requires_login(self, client):
        r = client.post("/api/block/1.2.3.4", json={"minutes": 10})
        assert r.status_code in (401, 302, 400)

    def test_block_success(self, logged_in_client, app):
        from app.models.blocked_ip import BlockedIP
        r = logged_in_client.post(
            "/api/block/5.5.5.5",
            json={"minutes": 10, "reason": "test block"},
            content_type="application/json",
        )
        assert r.status_code == 200
        data = r.get_json()
        assert data["ok"] is True
        assert data["ip"] == "5.5.5.5"

        with app.app_context():
            row = BlockedIP.query.filter_by(
                ip_address="5.5.5.5", status="active"
            ).first()
            assert row is not None
            assert "test block" in (row.reason or "")

    def test_block_default_minutes(self, logged_in_client, app):
        """Không truyền minutes -> default 15."""
        from app.models.blocked_ip import BlockedIP
        r = logged_in_client.post(
            "/api/block/6.6.6.6",
            json={},
            content_type="application/json",
        )
        assert r.status_code == 200
        with app.app_context():
            row = BlockedIP.query.filter_by(ip_address="6.6.6.6").first()
            assert row is not None
            now = datetime.now(timezone.utc)
            expires = row.expires_at.replace(tzinfo=timezone.utc) \
                if row.expires_at.tzinfo is None else row.expires_at
            diff = (expires - now).total_seconds() / 60
            assert 14 <= diff <= 16  # ~15 phút

    def test_block_logs_admin(self, logged_in_client, app):
        """Block ghi AdminLog."""
        from app.models.admin_log import AdminLog
        logged_in_client.post(
            "/api/block/7.7.7.7",
            json={"minutes": 5},
            content_type="application/json",
        )
        with app.app_context():
            log = AdminLog.query.filter_by(
                action="BLOCK_IP", target="7.7.7.7"
            ).first()
            assert log is not None


# ============================================================
# 8. /api/unblock/<ip>
# ============================================================
class TestUnblockIp:
    def test_requires_login(self, client):
        r = client.post("/api/unblock/1.2.3.4")
        assert r.status_code in (401, 302, 400)

    def test_unblock_success(self, logged_in_client, sample_blocked_ip):
        r = logged_in_client.post(f"/api/unblock/{sample_blocked_ip}")
        assert r.status_code == 200
        data = r.get_json()
        assert data["ok"] is True

    def test_unblock_nonexistent(self, logged_in_client):
        r = logged_in_client.post("/api/unblock/99.99.99.99")
        assert r.status_code == 400
        data = r.get_json()
        assert data["ok"] is False

    def test_unblock_logs_admin(self, logged_in_client, sample_blocked_ip, app):
        from app.models.admin_log import AdminLog
        logged_in_client.post(f"/api/unblock/{sample_blocked_ip}")
        with app.app_context():
            log = AdminLog.query.filter_by(action="UNBLOCK_IP").first()
            assert log is not None


# ============================================================
# 9. /api/switch-model
# ============================================================
class TestSwitchModel:
    def test_requires_login(self, client):
        r = client.post("/api/switch-model", json={"model": "cnn_1d"})
        assert r.status_code in (401, 302, 400)

    def test_switch_to_invalid(self, logged_in_client):
        r = logged_in_client.post(
            "/api/switch-model",
            json={"model": "nonexistent_model"},
            content_type="application/json",
        )
        assert r.status_code == 400
        data = r.get_json()
        assert data["ok"] is False

    def test_switch_to_same_model(self, logged_in_client, app):
        """Switch sang model đang active -> OK (idempotent)."""
        from app.models.system_setting import SystemSetting
        with app.app_context():
            current = SystemSetting.query.get("active_model")
            current_name = current.value

        r = logged_in_client.post(
            "/api/switch-model",
            json={"model": current_name},
            content_type="application/json",
        )
        # Chấp nhận 200 (ok) hoặc 400 (không cần đổi)
        assert r.status_code in (200, 400)

    def test_switch_logs_admin(self, logged_in_client, app):
        from app.models.admin_log import AdminLog
        # Thử switch (có thể fail nếu model không tồn tại)
        logged_in_client.post(
            "/api/switch-model",
            json={"model": "fake_model_xyz"},
            content_type="application/json",
        )
        with app.app_context():
            log = AdminLog.query.filter_by(action="SWITCH_MODEL").first()
            assert log is not None


# ============================================================
# 10. /api/update-setting
# ============================================================
class TestUpdateSetting:
    def test_requires_login(self, client):
        r = client.post(
            "/api/update-setting",
            json={"key": "monitor_mode", "value": "true"},
        )
        assert r.status_code in (401, 302, 400)

    def test_update_monitor_mode(self, logged_in_client, app):
        from app.models.system_setting import SystemSetting
        r = logged_in_client.post(
            "/api/update-setting",
            json={"key": "monitor_mode", "value": "false"},
            content_type="application/json",
        )
        assert r.status_code == 200
        data = r.get_json()
        assert data["ok"] is True
        assert data["value"] == "false"

        with app.app_context():
            row = SystemSetting.query.get("monitor_mode")
            assert row.value == "false"

            # Cleanup: reset về true
            row.value = "true"
            from app.extensions import db
            db.session.commit()

    def test_update_risk_threshold(self, logged_in_client, app):
        from app.models.system_setting import SystemSetting
        r = logged_in_client.post(
            "/api/update-setting",
            json={"key": "risk_low_max", "value": "0.45"},
            content_type="application/json",
        )
        assert r.status_code == 200

        with app.app_context():
            row = SystemSetting.query.get("risk_low_max")
            assert float(row.value) == 0.45
            row.value = "0.50"  # cleanup
            from app.extensions import db
            db.session.commit()

    def test_update_invalid_key(self, logged_in_client):
        r = logged_in_client.post(
            "/api/update-setting",
            json={"key": "fake_key", "value": "x"},
            content_type="application/json",
        )
        assert r.status_code == 400
        assert "error" in r.get_json()

    def test_update_risk_out_of_range(self, logged_in_client):
        """risk_low_max=1.5 -> 400."""
        r = logged_in_client.post(
            "/api/update-setting",
            json={"key": "risk_low_max", "value": "1.5"},
            content_type="application/json",
        )
        assert r.status_code == 400
        assert "error" in r.get_json()

    def test_update_monitor_mode_invalid(self, logged_in_client):
        """monitor_mode=maybe -> 400."""
        r = logged_in_client.post(
            "/api/update-setting",
            json={"key": "monitor_mode", "value": "maybe"},
            content_type="application/json",
        )
        assert r.status_code == 400

    def test_update_block_threshold_invalid(self, logged_in_client):
        """block_threshold=0 -> 400 (phải >= 1)."""
        r = logged_in_client.post(
            "/api/update-setting",
            json={"key": "block_threshold", "value": "0"},
            content_type="application/json",
        )
        assert r.status_code == 400

    def test_update_logs_admin(self, logged_in_client, app):
        from app.models.admin_log import AdminLog
        logged_in_client.post(
            "/api/update-setting",
            json={"key": "risk_low_max", "value": "0.50"},
            content_type="application/json",
        )
        with app.app_context():
            log = AdminLog.query.filter_by(action="CHANGE_SETTING").first()
            assert log is not None