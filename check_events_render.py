"""Test render dashboard/events.html + filter + pagination."""
import sys
from app import create_app

app = create_app()
app.config["LOGIN_DISABLED"] = True
app.config["WTF_CSRF_ENABLED"] = False

with app.test_client() as c:
    # Case 1 — trang mặc định
    r = c.get("/security/events")
    print("[1] GET /security/events =", r.status_code, "len =", len(r.get_data(as_text=True)))
    body = r.get_data(as_text=True)
    assert "Security Events" in body, "Thiếu tiêu đề"
    assert "Bộ lọc" in body, "Thiếu form filter"
    print("    ✓ Trang mặc định render OK")

    # Case 2 — filter SQL injection
    r = c.get("/security/events?prediction=SQL_INJECTION")
    print("[2] GET ?prediction=SQL_INJECTION =", r.status_code)
    body = r.get_data(as_text=True)
    assert "SQL_INJECTION" in body, "Không có badge SQL_INJECTION"
    print("    ✓ Filter prediction OK")

    # Case 3 — filter risk=critical
    r = c.get("/security/events?risk=critical")
    print("[3] GET ?risk=critical =", r.status_code)
    body = r.get_data(as_text=True)
    assert "critical" in body
    print("    ✓ Filter risk OK")

    # Case 4 — filter không khớp -> empty state
    r = c.get("/security/events?ip=999.999.999.999")
    body = r.get_data(as_text=True)
    assert "Chưa có sự kiện nào" in body, "Không render empty state"
    print("[4] Empty state OK")

    # Case 5 — pagination giữ filter
    r = c.get("/security/events?prediction=SQL_INJECTION&page=2")
    print("[5] Pagination page=2 =", r.status_code)
    body = r.get_data(as_text=True)
    assert "prediction=SQL_INJECTION" in body, "Pagination không giữ filter trong link"
    print("    ✓ Pagination giữ filter")

    print("\nOK: events.html render thành công")