"""Test Enforce Mode: SQLi critical phải bị 403."""
import urllib.parse

from app import create_app
from app.extensions import db
from app.models.blocked_ip import BlockedIP
from app.models.security_event import SecurityEvent
from app.models.system_setting import SystemSetting

TEST_IP = "127.0.0.1"

app = create_app()

with app.app_context():
    # Reset dữ liệu IP test
    SecurityEvent.query.filter_by(source_ip=TEST_IP).delete()
    BlockedIP.query.filter_by(ip_address=TEST_IP).delete()
    
    # Đặt Enforce Mode
    row = db.session.get(SystemSetting, "monitor_mode")
    if row is None:
        row = SystemSetting(key="monitor_mode", value="false", value_type="bool")
        db.session.add(row)
    else:
        row.value = "false"
    db.session.commit()
    print("Đã reset + đặt monitor_mode = false")

    # Reset cache
    from app.security.risk_engine import reset_cache as reset_risk
    from app.security.ip_manager import reset_cache as reset_ip
    reset_risk()
    reset_ip()

client = app.test_client()

print("\n=== Test 1: GET /?q=hello (bình thường) ===")
r = client.get("/?q=hello")
print(f"  Status: {r.status_code} (kỳ vọng 200)")
print(f"  Body[:100]: {r.get_data(as_text=True)[:100]}")

print("\n=== Test 2: GET /?q=' OR 1=1 -- (SQLi critical) ===")
payload = urllib.parse.quote("' OR 1=1 --")
r = client.get(f"/?q={payload}")
print(f"  Status: {r.status_code} (kỳ vọng 403)")
print(f"  Body[:100]: {r.get_data(as_text=True)[:100]}")