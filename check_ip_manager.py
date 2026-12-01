from datetime import datetime, timedelta, timezone

from app import create_app
from app.extensions import db
from app.models.blocked_ip import BlockedIP
from app.models.security_event import SecurityEvent
from app.security.ip_manager import IPManager, get_ip_manager
from app.security.logger import get_security_logger

app = create_app()
with app.app_context():
    # Xoá sạch dữ liệu test cũ của IP test
    TEST_IP = "198.51.100.99"
    SecurityEvent.query.filter_by(source_ip=TEST_IP).delete()
    BlockedIP.query.filter_by(ip_address=TEST_IP).delete()
    db.session.commit()

    sl = get_security_logger()
    ipm = IPManager(critical_threshold=3, window_minutes=5, block_duration_minutes=15)

    print("=== Test 1: IP ban đầu chưa bị block ===")
    print("  is_blocked:", ipm.is_blocked(TEST_IP))

    print("\n=== Test 2: Ghi 2 critical events (chưa đủ 3) ===")
    for i in range(2):
        sl.log_event(
            source_ip=TEST_IP, method="GET", endpoint="/search",
            prediction="SQL_INJECTION", label=1, confidence=0.95,
            model_name="cnn_1d", inference_time_ms=30.0,
            risk_level="critical", action="block",
        )
        r = ipm.record_event_and_maybe_block(TEST_IP, "critical")
        print(f"  Lần {i+1}: blocked={r.blocked}, newly={r.newly_blocked}, reason={r.reason}")

    print("\n=== Test 3: Ghi critical event thứ 3 → block ===")
    sl.log_event(
        source_ip=TEST_IP, method="GET", endpoint="/search",
        prediction="SQL_INJECTION", label=1, confidence=0.97,
        model_name="cnn_1d", inference_time_ms=30.0,
        risk_level="critical", action="block",
    )
    r = ipm.record_event_and_maybe_block(TEST_IP, "critical")
    print(f"  blocked={r.blocked}, newly={r.newly_blocked}, expires={r.expires_at}")

    print("\n=== Test 4: Kiểm tra IP đã bị block ===")
    blocked_row = ipm.is_blocked(TEST_IP)
    print(f"  is_blocked trả về id={blocked_row.id if blocked_row else None}, "
          f"status={blocked_row.status if blocked_row else None}")

    print("\n=== Test 5: Gọi lại record → không tạo block mới ===")
    r = ipm.record_event_and_maybe_block(TEST_IP, "critical")
    print(f"  blocked={r.blocked}, newly={r.newly_blocked} (phải False)")

    print("\n=== Test 6: Danh sách active blocks ===")
    for b in ipm.list_active_blocks():
        print(f"  {b.ip_address}  status={b.status}  expires={b.expires_at}")

    print("\n=== Test 7: Unblock ===")
    ok, msg = ipm.unblock(TEST_IP, removed_by="admin")
    print(f"  unblock: {ok} - {msg}")
    print(f"  is_blocked sau unblock: {ipm.is_blocked(TEST_IP)}")

    print("\n=== Test 8: Hết hạn tự động ===")
    # Ghi 1 block với expires quá khứ
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.session.add(BlockedIP(
        ip_address="203.0.113.250", reason="test expiry",
        status="active", expires_at=past,
    ))
    db.session.commit()
    n = ipm.expire_stale()
    print(f"  expire_stale() cập nhật {n} dòng")
    b = BlockedIP.query.filter_by(ip_address="203.0.113.250").first()
    print(f"  status sau expire: {b.status if b else None}")