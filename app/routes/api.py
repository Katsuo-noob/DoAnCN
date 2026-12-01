"""API JSON cho Dashboard + thao tác admin."""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import func

from app.extensions import db
from app.models.admin_log import AdminLog
from app.models.blocked_ip import BlockedIP
from app.models.security_event import SecurityEvent
from app.models.system_setting import SystemSetting

api_bp = Blueprint("api", __name__)


# ============ Public ============

@api_bp.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "sql-injection-dl"})


@api_bp.route("/predict", methods=["POST"])
def predict():
    from app.deep_learning.model_manager import ModelManager
    data = request.get_json(silent=True) or {}
    text = str(data.get("input", ""))
    if not text:
        return jsonify({"error": "missing 'input'"}), 400
    svc = ModelManager().get_service()
    if not svc.is_ready:
        return jsonify({"error": "model_not_ready"}), 503
    return jsonify(svc.predict(text))


# ============ Thống kê cho Dashboard ============

@api_bp.route("/stats", methods=["GET"])
@login_required
def stats():
    now = datetime.now(timezone.utc)
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)

    total_events = SecurityEvent.query.count()
    total_sqli = SecurityEvent.query.filter_by(prediction="SQL_INJECTION").count()
    total_normal = SecurityEvent.query.filter_by(prediction="NORMAL").count()
    total_blocked = BlockedIP.query.filter_by(status="active").count()
    total_alert = SecurityEvent.query.filter_by(action="alert").count()

    events_24h = SecurityEvent.query.filter(SecurityEvent.timestamp >= day_ago).count()
    events_7d = SecurityEvent.query.filter(SecurityEvent.timestamp >= week_ago).count()
    critical_24h = (
        SecurityEvent.query
        .filter_by(risk_level="critical")
        .filter(SecurityEvent.timestamp >= day_ago)
        .count()
    )

    active_model = _setting("active_model", "cnn_1d")
    monitor_mode = _setting("monitor_mode", "true").lower() in ("true", "1")

    return jsonify({
        "total_events": total_events,
        "total_sqli": total_sqli,
        "total_normal": total_normal,
        "total_blocked": total_blocked,
        "total_alert": total_alert,
        "events_24h": events_24h,
        "events_7d": events_7d,
        "critical_24h": critical_24h,
        "active_model": active_model,
        "monitor_mode": monitor_mode,
        "model_metrics": _model_metrics(active_model),
    })


@api_bp.route("/stats/timeline", methods=["GET"])
@login_required
def stats_timeline():
    days = max(1, min(int(request.args.get("days", 7)), 90))
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)

    # Query group by date
    rows = (
        db.session.query(
            func.date(SecurityEvent.timestamp).label("d"),
            SecurityEvent.prediction,
            func.count().label("c"),
        )
        .filter(SecurityEvent.timestamp >= start)
        .group_by("d", SecurityEvent.prediction)
        .all()
    )

    # Tổ chức lại thành dict date -> {NORMAL, SQL_INJECTION}
    date_map: dict[str, dict[str, int]] = {}
    for d, pred, c in rows:
        key = str(d)
        date_map.setdefault(key, {"NORMAL": 0, "SQL_INJECTION": 0})
        date_map[key][pred] = int(c)

    # Tạo danh sách ngày liên tục
    labels = []
    data_normal = []
    data_sqli = []
    for i in range(days, -1, -1):
        d = (now - timedelta(days=i)).date()
        key = str(d)
        labels.append(key)
        data_normal.append(date_map.get(key, {}).get("NORMAL", 0))
        data_sqli.append(date_map.get(key, {}).get("SQL_INJECTION", 0))

    return jsonify({
        "labels": labels,
        "normal": data_normal,
        "sqli": data_sqli,
    })


@api_bp.route("/stats/risk-distribution", methods=["GET"])
@login_required
def stats_risk():
    rows = (
        db.session.query(SecurityEvent.risk_level, func.count())
        .group_by(SecurityEvent.risk_level)
        .all()
    )
    counts = {r[0]: int(r[1]) for r in rows}
    return jsonify({
        "low": counts.get("low", 0),
        "medium": counts.get("medium", 0),
        "high": counts.get("high", 0),
        "critical": counts.get("critical", 0),
    })


@api_bp.route("/stats/top-ips", methods=["GET"])
@login_required
def stats_top_ips():
    limit = max(1, min(int(request.args.get("limit", 10)), 50))
    rows = (
        db.session.query(
            SecurityEvent.source_ip,
            func.count().label("total"),
            func.sum(
                func.cast(SecurityEvent.prediction == "SQL_INJECTION", db.Integer)
            ).label("sqli_count"),
        )
        .group_by(SecurityEvent.source_ip)
        .order_by(func.count().desc())
        .limit(limit)
        .all()
    )
    return jsonify([
        {"ip": r[0], "total": int(r[1]), "sqli": int(r[2] or 0)}
        for r in rows
    ])


# ============ Admin actions ============

@api_bp.route("/block/<ip>", methods=["POST"])
@login_required
def api_block_ip(ip: str):
    data = request.get_json(silent=True) or {}
    minutes = int(data.get("minutes", 15))
    reason = (data.get("reason") or "blocked by admin")[:255]
    from app.security.ip_manager import IPManager
    mgr = IPManager()
    # Ghi block trực tiếp
    from datetime import datetime as _dt, timezone as _tz, timedelta as _td
    now = _dt.now(_tz.utc)
    row = BlockedIP(
        ip_address=ip[:45],
        reason=reason,
        created_at=now,
        expires_at=now + _td(minutes=minutes),
        status="active",
    )
    db.session.add(row)
    db.session.commit()
    _log_admin("BLOCK_IP", ip, f"Block {ip} trong {minutes} phút")
    return jsonify({"ok": True, "ip": ip, "minutes": minutes})


@api_bp.route("/unblock/<ip>", methods=["POST"])
@login_required
def api_unblock_ip(ip: str):
    from app.security.ip_manager import IPManager
    # Fallback "?" nếu current_user không có username (anonymous trong test)
    removed_by = getattr(current_user, "username", None) or "?"
    ok, msg = IPManager().unblock(ip, removed_by=removed_by)
    _log_admin("UNBLOCK_IP", ip, msg)
    return jsonify({"ok": ok, "message": msg}), (200 if ok else 400)


@api_bp.route("/switch-model", methods=["POST"])
@login_required
def api_switch_model():
    data = request.get_json(silent=True) or {}
    name = str(data.get("model", "")).strip()
    from app.deep_learning.model_manager import ModelManager
    ok, msg = ModelManager().switch_model(name)
    _log_admin("SWITCH_MODEL", name, msg)
    return jsonify({"ok": ok, "message": msg}), (200 if ok else 400)


@api_bp.route("/update-setting", methods=["POST"])
@login_required
def api_update_setting():
    data = request.get_json(silent=True) or {}
    key = str(data.get("key", "")).strip()
    value = str(data.get("value", "")).strip()

    allowed = {
        "monitor_mode", "risk_low_max", "risk_medium_max", "risk_high_max",
        "block_threshold", "block_window_minutes", "block_duration_minutes",
    }
    if key not in allowed:
        return jsonify({"error": f"Setting '{key}' không được phép sửa"}), 400

    # Validate
    try:
        if key == "monitor_mode":
            if value.lower() not in ("true", "false"):
                raise ValueError("monitor_mode phải là 'true' hoặc 'false'")
        elif key.startswith("risk_"):
            v = float(value)
            if not (0.0 < v < 1.0):
                raise ValueError(f"{key} phải trong (0, 1)")
        elif key.startswith("block_"):
            v = int(value)
            if v < 1:
                raise ValueError(f"{key} phải ≥ 1")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    row = SystemSetting.query.get(key)
    if row is None:
        return jsonify({"error": f"Không có setting '{key}'"}), 404
    row.value = value
    db.session.commit()

    # Reset cache
    from app.security.risk_engine import reset_cache as reset_risk
    from app.security.ip_manager import reset_cache as reset_ip
    reset_risk()
    reset_ip()

    _log_admin("CHANGE_SETTING", key, f"{key} = {value}")
    return jsonify({"ok": True, "key": key, "value": value})


# ============ Helpers ============
def _setting(key: str, default: str) -> str:
    row = SystemSetting.query.get(key)
    return row.value if row else default


def _model_metrics(model_name: str) -> dict:
    try:
        p = Path("reports/metrics") / f"{model_name}_metrics.json"
        if not p.exists():
            return {}
        return json.load(open(p, encoding="utf-8")).get("metrics", {})
    except Exception:
        return {}


def _log_admin(action: str, target: str, detail: str):
    try:
        db.session.add(AdminLog(
            username=current_user.username if current_user.is_authenticated else "?",
            action=action, target=target[:255], detail=detail,
            source_ip=request.remote_addr,
        ))
        db.session.commit()
    except Exception:
        db.session.rollback()