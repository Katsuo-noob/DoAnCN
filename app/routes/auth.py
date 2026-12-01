"""Auth — đăng nhập / đăng xuất admin, ghi AdminLog audit."""
from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlparse

from flask import (
    Blueprint, flash, redirect, render_template, request, url_for,
)
from flask_login import current_user, login_user, logout_user

from app.extensions import db
from app.models.admin_log import AdminLog
from app.models.user import User

auth_bp = Blueprint("auth", __name__)


# ============================================================
# Helpers
# ============================================================
def _safe_next(target: str | None) -> str | None:
    """Chỉ chấp nhận next là path nội bộ (chống open redirect).

    Ví dụ:
      /dashboard/            -> OK, trả về "/dashboard/"
      /security/events?x=1   -> OK
      http://evil.com        -> None (bỏ)
      //evil.com             -> None (bỏ)
      javascript:alert(1)    -> None (bỏ)
      ""                     -> None
    """
    if not target:
        return None
    # Bỏ qua nếu có scheme hoặc netloc
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc:
        return None
    # Chỉ chấp nhận path bắt đầu bằng "/"
    if not target.startswith("/"):
        return None
    # Chặn "//" (protocol-relative)
    if target.startswith("//"):
        return None
    return target


def _client_ip() -> str | None:
    """Lấy IP client (đã resolve qua proxy nếu có)."""
    try:
        from app.security.client_ip import resolve_client_ip
        from flask import current_app
        return resolve_client_ip(current_app)
    except Exception:
        return request.remote_addr


def _log(action: str, target: str = "", detail: str = "", username: str | None = None):
    """Ghi AdminLog — không raise nếu DB lỗi."""
    try:
        db.session.add(AdminLog(
            username=(username or (current_user.username if current_user.is_authenticated else "?")),
            action=action,
            target=(target or "")[:255],
            detail=(detail or "")[:1000],
            source_ip=_client_ip(),
        ))
        db.session.commit()
    except Exception:
        db.session.rollback()


# ============================================================
# Routes
# ============================================================
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    # Đã login rồi -> về dashboard
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    next_url = _safe_next(request.args.get("next") or request.form.get("next"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        # Validate rỗng
        if not username or not password:
            flash("Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.", "warning")
            return render_template("auth/login.html", next_url=next_url), 400

        user = User.query.filter_by(username=username).first()

        # Kiểm tra: user tồn tại + active + password đúng
        if user is None or not user.is_active or not user.check_password(password):
            # Audit brute-force — không tiết lộ user có tồn tại hay không
            _log("LOGIN_FAILED", target=username,
                 detail="Sai tên đăng nhập hoặc mật khẩu",
                 username=username)
            flash("Sai tên đăng nhập hoặc mật khẩu.", "danger")
            return render_template("auth/login.html", next_url=next_url), 401

        # Ghi LOGIN TRƯỚC login_user() — đúng yêu cầu audit trail
        _log("LOGIN", target=user.username,
             detail=f"Đăng nhập thành công từ {_client_ip()}",
             username=user.username)

        login_user(user)
        user.last_login_at = datetime.now(timezone.utc)
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()

        flash(f"Chào mừng {user.username}!", "success")
        return redirect(next_url or url_for("dashboard.index"))

    # GET
    return render_template("auth/login.html", next_url=next_url)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    if current_user.is_authenticated:
        username = current_user.username
        _log("LOGOUT", target=username, detail="Đăng xuất")
        logout_user()
        flash("Đã đăng xuất.", "info")
    return redirect(url_for("auth.login"))