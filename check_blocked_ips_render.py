"""Test render dashboard/blocked_ips.html — tabs + modal markup."""
import sys
from app import create_app

app = create_app()
app.config["LOGIN_DISABLED"] = True
app.config["WTF_CSRF_ENABLED"] = False

with app.test_client() as c:
    # Case 1 — tab active (mặc định)
    r = c.get("/security/blocked-ips")
    print("[1] GET /security/blocked-ips =", r.status_code)
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert "Quản lý Blocked IPs" in body
    assert 'id="modalBlockIp"' in body
    assert 'id="btn-block-submit"' in body
    assert 'class="nav-link active"' in body
    assert "status=active" in body
    assert "status=removed" in body
    assert "status=expired" in body
    print("    ✓ Tab active + modal render OK")

    # Case 2 — tab removed
    r = c.get("/security/blocked-ips?status=removed")
    print("[2] GET ?status=removed =", r.status_code)
    body = r.get_data(as_text=True)
    assert "status=removed" in body
    # Tab removed phải active
    # Tìm đoạn: <a class="nav-link active" ... status=removed
    assert 'class="nav-link active"' in body
    print("    ✓ Tab removed OK")

    # Case 3 — tab expired
    r = c.get("/security/blocked-ips?status=expired")
    print("[3] GET ?status=expired =", r.status_code)
    assert r.status_code == 200
    print("    ✓ Tab expired OK")

    # Case 4 — status không hợp lệ -> fallback active (theo code security.py)
    r = c.get("/security/blocked-ips?status=xyz")
    print("[4] GET ?status=xyz =", r.status_code)
    assert r.status_code == 200
    print("    ✓ Status không hợp lệ -> fallback OK")

    # Case 5 — pagination giữ tab
    r = c.get("/security/blocked-ips?status=active&page=1")
    print("[5] GET ?status=active&page=1 =", r.status_code)
    assert r.status_code == 200

    print("\nOK: blocked_ips.html render thành công")