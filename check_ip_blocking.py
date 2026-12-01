"""Test IP blocking end-to-end (sliding window 3 critical / 5 phút)."""
import urllib.parse

from app import create_app
from app.extensions import db
from app.models.blocked_ip import BlockedIP
from app.models.security_event import SecurityEvent
from app.models.system_setting import SystemSetting

app = create_app()

TEST_IP = "127.0.0.1"

with app.app_context():
    row = db.session.get(SystemSetting, "monitor_mode")
    if row:
        row.value = "true"
    else:
        db.session.add(SystemSetting(
            key="monitor_mode", value="true", value_type="bool",
        ))

    # Xóa HẾT block + event của IP test (mọi status)
    SecurityEvent.query.filter_by(source_ip=TEST_IP).delete()
    BlockedIP.query.filter_by(ip_address=TEST_IP).delete()
    db.session.commit()
    print(f"Đã xóa hết dữ liệu cũ của IP {TEST_IP}")
    print("Monitor Mode = true")

    from app.security.risk_engine import reset_cache as reset_risk
    from app.security.ip_manager import reset_cache as reset_ip
    reset_risk()
    reset_ip()

client = app.test_client()

print("\n" + "=" * 70)
print("TEST IP BLOCKING END-TO-END")
print("=" * 70)

payload = urllib.parse.quote("' UNION SELECT null, version() --")

# ---- Gửi 3 request critical để kích hoạt block ----
print("\n=== Gửi 3 request SQLi critical (ngưỡng = 3) ===")
for i in range(1, 4):
    r = client.get(f"/?q={payload}")
    print(f"  Request {i}: status={r.status_code}, "
          f"risk={r.headers.get('X-Detection-Risk')}, "
          f"action={r.headers.get('X-Detection-Action')}")

# ---- Kiểm tra IP đã bị block chưa ----
print("\n=== Kiểm tra DB blocked_ips ===")
with app.app_context():
    blocked = (
        BlockedIP.query
        .filter_by(ip_address=TEST_IP, status="active")
        .order_by(BlockedIP.id.desc())
        .first()
    )
    if blocked:
        print(f"  ✅ IP {TEST_IP} ĐÃ BỊ BLOCK")
        print(f"     id={blocked.id}, reason={blocked.reason}, "
              f"expires={blocked.expires_at}")
    else:
        print(f"  ❌ IP {TEST_IP} CHƯA bị block — kiểm tra logic!")

print("\n=== Request thứ 4: input BÌNH THƯỜNG (nhưng IP đã block) ===")
# Kiểm tra IP có thực sự bị block không
with app.app_context():
    from app.security.ip_manager import IPManager
    ipm_check = IPManager()
    blocked_check = ipm_check.is_blocked(TEST_IP)
    print(f"  is_blocked trực tiếp từ DB: {blocked_check}")
    if blocked_check:
        print(f"    expires={blocked_check.expires_at}, status={blocked_check.status}")

r = client.get("/?q=hello")
print(f"  Status: {r.status_code} (kỳ vọng 403)")
print(f"  Body[:200]: {r.get_data(as_text=True)[:200]}")
print(f"  Headers X-Detection-Action: {r.headers.get('X-Detection-Action')}")

# ---- Gỡ block IP ----
print("\n=== Gỡ block IP (admin unblock) ===")
with app.app_context():
    from app.models.blocked_ip import BlockedIP

    active = BlockedIP.query.filter_by(ip_address=TEST_IP, status="active").all()
    print(f"  Trước unblock: {len(active)} block active")
    for b in active:
        print(f"    id={b.id}, status={b.status}, expires={b.expires_at}")

    from app.security.ip_manager import IPManager
    ipm = IPManager()
    ok, msg = ipm.unblock(TEST_IP, removed_by="admin-test")
    print(f"  unblock: {ok} - {msg}")

    active2 = BlockedIP.query.filter_by(ip_address=TEST_IP, status="active").all()
    print(f"  Sau unblock: {len(active2)} block active")
    for b in active2:
        print(f"    id={b.id}, status={b.status}, expires={b.expires_at}")

from app.security.ip_manager import reset_cache as reset_ip
reset_ip()

# ---- Request thứ 5 ----
print("\n=== Request thứ 5 sau unblock: GET /?q=hello ===")
r = client.get("/?q=hello")
print(f"  Status: {r.status_code} (kỳ vọng 200)")