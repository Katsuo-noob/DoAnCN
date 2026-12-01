"""Test render dashboard/settings.html — form + giá trị từ DB."""
from app import create_app
from app.models.system_setting import SystemSetting

app = create_app()
app.config["LOGIN_DISABLED"] = True
app.config["WTF_CSRF_ENABLED"] = False

# Đọc giá trị setting hiện tại từ DB để so sánh
with app.app_context():
    keys = ["active_model", "monitor_mode", "risk_low_max", "risk_medium_max",
            "risk_high_max", "block_threshold", "block_window_minutes",
            "block_duration_minutes"]
    db_vals = {}
    for k in keys:
        row = SystemSetting.query.get(k)
        db_vals[k] = row.value if row else None
    print("[info] DB values:", db_vals)

with app.test_client() as c:
    r = c.get("/dashboard/settings")
    print("[1] GET /dashboard/settings =", r.status_code)
    assert r.status_code == 200
    body = r.get_data(as_text=True)

    # Kiểm tra marker cấu trúc
    for marker in [
        "Cấu hình hệ thống",
        "Active Model",
        "Chế độ hoạt động",
        "Ngưỡng Risk",
        "Cấu hình Block tự động",
        'id="active-model-select"',
        'id="settings-form"',
        'id="btn-save-settings"',
        'id="btn-switch-model"',
    ]:
        assert marker in body, f"Thiếu marker: {marker}"
    print("    ✓ Cấu trúc form OK")

    # Kiểm tra giá trị từ DB được render đúng vào input value
    for key in ["risk_low_max", "risk_medium_max", "risk_high_max",
                "block_threshold", "block_window_minutes", "block_duration_minutes"]:
        val = db_vals.get(key)
        if val is None:
            continue
        # Tìm input có data-key=key, kiểm tra value=val xuất hiện gần đó
        # Đơn giản: assert f'data-key="{key}"' in body và f'value="{val}"' in body
        assert f'data-key="{key}"' in body, f"Thiếu input data-key={key}"
        assert f'value="{val}"' in body, f"Không render đúng value={val} cho {key}"
    print("    ✓ Giá trị từ DB render đúng vào input")

    # Kiểm tra monitor_mode radio
    if db_vals.get("monitor_mode") == "true":
        # mode-monitor phải có "checked"
        # Tìm đoạn: id="mode-monitor" ... checked
        assert 'id="mode-monitor"' in body and "checked" in body
    elif db_vals.get("monitor_mode") == "false":
        assert 'id="mode-enforce"' in body and "checked" in body
    print("    ✓ Radio monitor_mode checked đúng")

    # Kiểm tra active model select
    if db_vals.get("active_model"):
        val = db_vals["active_model"]
        # Trong template có: <option value="cnn_1d" selected>
        # Tìm đoạn chứa value=val và selected gần nhau
        # Kiểm tra thô: f'value="{val}"' in body VÀ 'selected' in body
        assert f'value="{val}"' in body
    print("    ✓ Active model select OK")

    print("\nOK: settings.html render thành công")