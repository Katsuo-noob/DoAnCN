"""Security — quản lý events, chi tiết event, blocked IPs."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, render_template, request
from flask_login import login_required

from app.models.blocked_ip import BlockedIP
from app.models.security_event import SecurityEvent

security_bp = Blueprint("security", __name__)


def _parse_dt(s: str | None):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    except Exception:
        return None


@security_bp.route("/events")
@login_required
def events():
    """Danh sách events với filter + pagination."""
    page = 1
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    per_page = 30

    q = SecurityEvent.query

    # Filter IP
    ip = (request.args.get("ip") or "").strip()
    if ip:
        q = q.filter(SecurityEvent.source_ip.ilike(f"%{ip}%"))

    # Filter risk
    risk = (request.args.get("risk") or "").strip().lower()
    if risk in ("low", "medium", "high", "critical"):
        q = q.filter(SecurityEvent.risk_level == risk)

    # Filter action
    action = (request.args.get("action") or "").strip().lower()
    if action in ("allow", "alert", "block"):
        q = q.filter(SecurityEvent.action == action)

    # Filter prediction
    pred = (request.args.get("prediction") or "").strip().upper()
    if pred in ("NORMAL", "SQL_INJECTION"):
        q = q.filter(SecurityEvent.prediction == pred)

    # Filter khoảng thời gian
    date_from = _parse_dt(request.args.get("from"))
    date_to = _parse_dt(request.args.get("to"))
    if date_from:
        q = q.filter(SecurityEvent.timestamp >= date_from)
    if date_to:
        q = q.filter(SecurityEvent.timestamp <= date_to)

    q = q.order_by(SecurityEvent.timestamp.desc())
    pagination = q.paginate(page=page, per_page=per_page, error_out=False)

    # Giữ filter trong pagination links
    args = {k: v for k, v in request.args.items() if k != "page"}

    return render_template(
        "dashboard/events.html",
        pagination=pagination,
        items=pagination.items,
        filters={
            "ip": ip, "risk": risk, "action": action, "prediction": pred,
            "from": request.args.get("from", ""),
            "to": request.args.get("to", ""),
        },
        filter_args=args,
    )


@security_bp.route("/events/<int:event_id>")
@login_required
def event_detail(event_id: int):
    ev = SecurityEvent.query.get(event_id)
    if not ev:
        abort(404)
    return render_template("dashboard/event_detail.html", event=ev)


@security_bp.route("/blocked-ips")
@login_required
def blocked_ips():
    page = 1
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    per_page = 30

    status_filter = (request.args.get("status") or "active").strip().lower()
    q = BlockedIP.query
    if status_filter in ("active", "removed", "expired"):
        q = q.filter(BlockedIP.status == status_filter)

    q = q.order_by(BlockedIP.created_at.desc())
    pagination = q.paginate(page=page, per_page=per_page, error_out=False)

    return render_template(
        "dashboard/blocked_ips.html",
        pagination=pagination,
        items=pagination.items,
        status_filter=status_filter,
    )