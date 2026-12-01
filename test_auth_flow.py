"""Test end-to-end auth flow — login/logout/AdminLog/next/open-redirect."""
from app import create_app
from app.extensions import db
from app.models.admin_log import AdminLog
from app.models.user import User

app = create_app()
# Tắt CSRF cho test POST dễ dàng (không test CSRF ở đây — đã có Flask-WTF lo)
app.config["WTF_CSRF_ENABLED"] = False

with app.app_context():
    # Cleanup log test cũ
    AdminLog.query.filter(AdminLog.action.in_(
        ["LOGIN", "LOGOUT", "LOGIN_FAILED"]
    )).delete()
    db.session.commit()
    user_count = User.query.count()
    print(f"[info] Users trong DB: {user_count}")

with app.test_client() as c:
    # 1. GET /auth/login -> 200, có form + csrf
    r = c.get("/auth/login")
    print("[1] GET /auth/login =", r.status_code)
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'name="csrf_token"' in body
    assert 'name="username"' in body
    assert 'name="password"' in body
    print("    ✓ Form login render OK")

    # 2. POST sai password -> 401, không login
    r = c.post("/auth/login", data={
        "username": "admin", "password": "wrong-pass"
    }, follow_redirects=False)
    print("[2] POST sai password =", r.status_code)
    assert r.status_code == 401
    print("    ✓ 401 đúng")

    # 3. Kiểm tra LOGIN_FAILED được ghi
    with app.app_context():
        n_failed = AdminLog.query.filter_by(action="LOGIN_FAILED").count()
        assert n_failed >= 1, "Không ghi LOGIN_FAILED"
        print(f"    ✓ Có {n_failed} bản ghi LOGIN_FAILED")

    # 4. POST đúng password -> 302 redirect /dashboard/
    r = c.post("/auth/login", data={
        "username": "admin", "password": "Admin@123456"
    }, follow_redirects=False)
    print("[4] POST đúng password =", r.status_code,
          "-> Location:", r.headers.get("Location"))
    assert r.status_code == 302
    assert "/dashboard/" in (r.headers.get("Location") or "")
    print("    ✓ Redirect /dashboard/ OK")

    # 5. GET /dashboard/ -> 200 (đã login)
    r = c.get("/dashboard/")
    print("[5] GET /dashboard/ sau login =", r.status_code)
    assert r.status_code == 200
    print("    ✓ Dashboard truy cập được")

    # 6. Kiểm tra LOGIN record
    with app.app_context():
        n_login = AdminLog.query.filter_by(action="LOGIN").count()
        assert n_login >= 1, "Không ghi LOGIN"
        row = AdminLog.query.filter_by(action="LOGIN").first()
        assert row.source_ip is not None, "LOGIN thiếu source_ip"
        print(f"    ✓ LOGIN có source_ip={row.source_ip}")

    # 7. POST logout -> 302 -> /auth/login
    r = c.post("/auth/logout", follow_redirects=False)
    print("[7] POST /auth/logout =", r.status_code,
          "-> Location:", r.headers.get("Location"))
    assert r.status_code == 302
    assert "/auth/login" in (r.headers.get("Location") or "")
    print("    ✓ Logout redirect /auth/login")

    # 8. GET /dashboard/ sau logout -> 302 (redirect login)
    r = c.get("/dashboard/", follow_redirects=False)
    print("[8] GET /dashboard/ sau logout =", r.status_code,
          "-> Location:", r.headers.get("Location"))
    assert r.status_code == 302
    assert "/auth/login" in (r.headers.get("Location") or "")
    print("    ✓ Đã logout, dashboard redirect")

    # 9. Kiểm tra LOGOUT record
    with app.app_context():
        n_logout = AdminLog.query.filter_by(action="LOGOUT").count()
        assert n_logout >= 1
        print(f"    ✓ Có {n_logout} bản ghi LOGOUT")

    # 10. Test next param: GET /auth/login?next=/security/events
    r = c.get("/auth/login?next=/security/events")
    assert 'name="next"' in r.get_data(as_text=True)
    assert 'value="/security/events"' in r.get_data(as_text=True)
    print("[10] ✓ next param giữ trong hidden input")

    # 11. POST login với next -> redirect về next
    r = c.post("/auth/login?next=/security/events", data={
        "username": "admin", "password": "Admin@123456",
        "next": "/security/events"
    }, follow_redirects=False)
    print("[11] Login với next=/security/events =", r.status_code,
          "-> Location:", r.headers.get("Location"))
    assert r.status_code == 302
    assert "/security/events" in (r.headers.get("Location") or "")
    print("    ✓ Redirect về next OK")

    # 12. Test open redirect bị chặn: next=http://evil.com
    c.post("/auth/logout")
    r = c.post("/auth/login?next=http://evil.com", data={
        "username": "admin", "password": "Admin@123456",
        "next": "http://evil.com"
    }, follow_redirects=False)
    loc = r.headers.get("Location") or ""
    print("[12] Login với next=http://evil.com -> Location:", loc)
    assert "evil.com" not in loc, f"Open redirect lỗi: {loc}"
    assert "/dashboard/" in loc
    print("    ✓ Chặn open redirect")

    print("\n=== TẤT CẢ TEST AUTH PASS ===")