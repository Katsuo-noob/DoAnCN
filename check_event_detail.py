"""Test render dashboard/event_detail.html."""
import sys
from app import create_app
from app.models.security_event import SecurityEvent

app = create_app()
app.config["LOGIN_DISABLED"] = True
app.config["WTF_CSRF_ENABLED"] = False

# Lấy 1 event có thật trong DB
with app.app_context():
    ev = SecurityEvent.query.first()
    assert ev is not None, "DB chưa có event — chạy scripts_demo_data.py trước"
    ev_id = ev.id
    ev_pred = ev.prediction
    ev_ip = ev.source_ip

print(f"[info] Test với event #{ev_id}, prediction={ev_pred}, ip={ev_ip}")

with app.test_client() as c:
    # Case 1 — event tồn tại
    r = c.get(f"/security/events/{ev_id}")
    print("[1] GET /security/events/%d = %d" % (ev_id, r.status_code))
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert f"Chi tiết sự kiện #{ev_id}" in body
    assert "Request ID" in body
    assert "Input Summary" in body
    assert "Quay lại danh sách" in body
    assert ev_ip in body
    print("    ✓ Render chi tiết OK")

    # Case 2 — event không tồn tại -> 404
    r = c.get("/security/events/999999999")
    print("[2] GET /security/events/999999999 =", r.status_code)
    assert r.status_code == 404, f"Kỳ vọng 404, nhận {r.status_code}"
    print("    ✓ 404 đúng")

    print("\nOK: event_detail.html render thành công")