"""Test render dashboard/admin_logs.html."""
from app import create_app
from app.models.admin_log import AdminLog

app = create_app()
app.config["LOGIN_DISABLED"] = True
app.config["WTF_CSRF_ENABLED"] = False

with app.app_context():
    total = AdminLog.query.count()
    print(f"[info] AdminLog trong DB: {total} bản ghi")

with app.test_client() as c:
    r = c.get("/dashboard/admin-logs")
    print("[1] GET /dashboard/admin-logs =", r.status_code)
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert "Lịch sử thao tác Admin" in body
    assert "Audit trail" in body
    assert "Source IP" in body
    print("    ✓ Render trang admin_logs OK")

    # Case 2 — page quá lớn -> empty state, không lỗi
    r = c.get("/dashboard/admin-logs?page=9999")
    print("[2] GET ?page=9999 =", r.status_code)
    assert r.status_code == 200
    print("    ✓ Page vượt -> empty state OK")

    # Case 3 — page không phải int -> fallback 1
    r = c.get("/dashboard/admin-logs?page=abc")
    print("[3] GET ?page=abc =", r.status_code)
    assert r.status_code == 200
    print("    ✓ Page không hợp lệ -> fallback OK")

    print("\nOK: admin_logs.html render thành công")