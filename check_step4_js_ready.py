"""Kiểm tra cấu trúc cần thiết để events.js hoạt động."""
from app import create_app

app = create_app()
app.config["LOGIN_DISABLED"] = True

with app.test_client() as c:
    # 1. base.html render có meta csrf-token
    r = c.get("/dashboard/settings")
    body = r.get_data(as_text=True)
    assert 'name="csrf-token"' in body, "Thiếu meta csrf-token"
    print("✓ base.html có meta csrf-token")

    # 2. events.js tồn tại & có hàm khởi tạo
    r = c.get("/static/js/events.js")
    assert r.status_code == 200, f"events.js 404 (status={r.status_code})"
    js = r.get_data(as_text=True)
    for fn in ["initUnblockButtons", "initBlockModal",
               "initSettingsForm", "initSwitchModel"]:
        assert fn in js, f"events.js thiếu {fn}"
    print("✓ events.js có đủ 4 init handler")

    # 3. dashboard.js tồn tại
    r = c.get("/static/js/dashboard.js")
    assert r.status_code == 200
    print("✓ dashboard.js serve OK")

    # 4. blocked_ips.html render có nút unblock (nếu có IP active)
    r = c.get("/security/blocked-ips?status=active")
    assert r.status_code == 200
    print("✓ blocked_ips render OK")

    # 5. settings.html render có btn-save
    r = c.get("/dashboard/settings")
    body = r.get_data(as_text=True)
    assert 'id="btn-save-settings"' in body
    assert 'id="btn-switch-model"' in body
    print("✓ settings form có btn-save + btn-switch-model")

    print("\nOK: Bước 4 sẵn sàng test end-to-end")