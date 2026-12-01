"""Test render dashboard/index.html — URL đúng là /dashboard/."""
import sys
from app import create_app

app = create_app()
app.config["LOGIN_DISABLED"] = True   # bypass @login_required cho test
app.config["WTF_CSRF_ENABLED"] = False

with app.test_client() as c:
    r = c.get("/dashboard/", follow_redirects=False)
    print("[debug] GET /dashboard/ status =", r.status_code,
          "-> Location:", r.headers.get("Location"))

    body = r.get_data(as_text=True)
    print("[debug] len(body) =", len(body))
    print("[debug] 600 ký tự đầu body:")
    print("-" * 60)
    print(body[:600])
    print("-" * 60)

    markers = [
        "Dashboard t\u1ed5ng quan",
        "chart-timeline",
        "chart-risk",
        "Top 5 IP t\u1ea5n c\u00f4ng",
        "stat-total-events",
        "stat-total-sqli",
        "stat-total-normal",
        "stat-total-blocked",
    ]
    missing = [m for m in markers if m not in body]
    if missing:
        print("\n[FAIL] Thiếu marker:", missing)
        sys.exit(1)
    print("\nOK: dashboard/index.html render thành công")