"""Dashboard — trang tổng quan + settings + admin logs."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from flask import Blueprint, render_template
from flask_login import login_required

from app.models.admin_log import AdminLog
from app.models.blocked_ip import BlockedIP
from app.models.security_event import SecurityEvent
from app.models.system_setting import SystemSetting

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
@login_required
def index():
    """Tổng quan: 4 card + thông tin model."""
    now = datetime.now(timezone.utc)
    day_ago = now - timedelta(days=1)

    total_events = SecurityEvent.query.count()
    total_sqli = SecurityEvent.query.filter_by(prediction="SQL_INJECTION").count()
    total_normal = SecurityEvent.query.filter_by(prediction="NORMAL").count()
    total_blocked = BlockedIP.query.filter_by(status="active").count()
    total_alert = SecurityEvent.query.filter_by(action="alert").count()
    critical_24h = (
        SecurityEvent.query
        .filter_by(risk_level="critical")
        .filter(SecurityEvent.timestamp >= day_ago)
        .count()
    )

    active_model = _get_setting("active_model", "cnn_1d")
    monitor_mode = _get_setting("monitor_mode", "true").lower() in ("true", "1")
    model_accuracy = _get_model_metric(active_model, "accuracy")

    return render_template(
        "dashboard/index.html",
        total_events=total_events,
        total_sqli=total_sqli,
        total_normal=total_normal,
        total_blocked=total_blocked,
        total_alert=total_alert,
        critical_24h=critical_24h,
        active_model=active_model,
        monitor_mode=monitor_mode,
        model_accuracy=model_accuracy,
    )


@dashboard_bp.route("/settings")
@login_required
def settings():
    """Trang cấu hình."""
    settings = {}
    for key in (
        "active_model", "monitor_mode",
        "risk_low_max", "risk_medium_max", "risk_high_max",
        "block_threshold", "block_window_minutes", "block_duration_minutes",
    ):
        settings[key] = _get_setting(key, "")

    return render_template("dashboard/settings.html", settings=settings)


@dashboard_bp.route("/admin-logs")
@login_required
def admin_logs():
    """Lịch sử thao tác admin."""
    page = 1
    from flask import request
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    per_page = 30

    q = AdminLog.query.order_by(AdminLog.timestamp.desc())
    pagination = q.paginate(page=page, per_page=per_page, error_out=False)

    return render_template(
        "dashboard/admin_logs.html",
        pagination=pagination,
        items=pagination.items,
    )


# ---------- Helpers ----------
def _get_setting(key: str, default: str) -> str:
    row = SystemSetting.query.get(key)
    return row.value if row else default


def _get_model_metric(model_name: str, metric: str) -> str:
    """Đọc metrics.json của model active, trả về dạng chuỗi %."""
    import json
    from pathlib import Path
    try:
        p = Path("reports/metrics") / f"{model_name}_metrics.json"
        if not p.exists():
            return "N/A"
        data = json.load(open(p, encoding="utf-8"))
        val = data.get("metrics", {}).get(metric)
        if val is None:
            return "N/A"
        return f"{float(val) * 100:.2f}%"
    except Exception:
        return "N/A"