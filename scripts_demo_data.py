"""Script tạo dữ liệu demo cho Dashboard — KHÔNG dùng cho báo cáo khoa học.

Sinh ~200 SecurityEvent phân bố trong 7 ngày gần nhất.
Sinh thêm 3-5 BlockedIP để demo trang quản lý block.

Cách dùng:
    python scripts_demo_data.py           # sinh dữ liệu
    python scripts_demo_data.py --clear   # xoá dữ liệu demo cũ
"""
import argparse
import random
import sys
from datetime import datetime, timedelta, timezone

from app import create_app
from app.extensions import db
from app.models.admin_log import AdminLog
from app.models.blocked_ip import BlockedIP
from app.models.security_event import SecurityEvent

# ---- Cấu hình demo ----
N_EVENTS = 200
DAYS_BACK = 7
N_BLOCKED_IPS = 4

# --- IP giả lập (dùng IP documentation RFC 5737, không ảnh hưởng thật) ---
IPS = [
    "203.0.113.42", "203.0.113.88", "203.0.113.120",
    "198.51.100.17", "198.51.100.55", "198.51.100.99",
    "192.0.2.10", "192.0.2.33", "192.0.2.66", "192.0.2.88",
    "192.0.2.150", "198.51.100.200",
    "10.0.0.5", "10.0.0.10",   # internal
    "127.0.0.1",                 # local (có thể là admin test)
]

# --- Input mẫu ---
NORMAL_INPUTS = [
    "hello world",
    "product search: iphone",
    "user@example.com",
    "Nguyễn Văn A",
    "123 Nguyễn Huệ, Q1",
    "Laptop Dell XPS",
    "order-12345",
    "Search: laptop gaming",
    "Samsung Galaxy S24",
    "It's a nice day",
    "Địa chỉ: 45 Lê Lợi",
]

SQLI_INPUTS = [
    "' OR 1=1 --",
    "' UNION SELECT null, version() --",
    "admin' or '1'='1",
    "'; DROP TABLE users; --",
    "1' AND SLEEP(5) --",
    "' OR 'x'='x",
    "1 OR 1=1#",
    "') OR ('1'='1",
    "'/**/OR/**/1=1--",
    "1 AND (SELECT * FROM users)",
    "' OR BENCHMARK(10000000,MD5(1))--",
    "1' UNION SELECT 1,2,3--",
]

ENDPOINTS = [
    ("GET", "/search"),
    ("GET", "/product"),
    ("GET", "/api/items"),
    ("POST", "/login"),
    ("POST", "/cart/add"),
    ("POST", "/api/checkout"),
]

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120",
    "Mozilla/5.0 (Macintosh) Safari/17",
    "curl/7.88",
    "Python-requests/2.31",
    "sqlmap/1.7",
]


def _rand_dt(days_back: int) -> datetime:
    """Random datetime trong `days_back` ngày gần nhất."""
    now = datetime.now(timezone.utc)
    delta = timedelta(
        days=random.uniform(0, days_back),
        hours=random.uniform(0, 24),
        minutes=random.uniform(0, 60),
    )
    return now - delta


def _make_event(dt: datetime) -> SecurityEvent:
    """Sinh 1 event ngẫu nhiên."""
    ip = random.choice(IPS)
    method, endpoint = random.choice(ENDPOINTS)
    ua = random.choice(USER_AGENTS)

    # Quyết định label (70% Normal, 30% SQLi)
    is_sqli = random.random() < 0.30

    if is_sqli:
        summary = random.choice(SQLI_INPUTS)
        # Confidence phân bố thực tế: đa số cao (model tốt), đôi khi thấp
        confidence = random.choices(
            [random.uniform(0.5, 0.7), random.uniform(0.7, 0.9), random.uniform(0.9, 1.0)],
            weights=[10, 20, 70],  # 70% critical
        )[0]
        prediction = "SQL_INJECTION"
        label = 1

        # Risk theo confidence + trọng số thực tế
        if confidence >= 0.90:
            risk = "critical"
            action = "block" if random.random() < 0.4 else "alert"  # 40% bị block (enforce giả lập)
        elif confidence >= 0.70:
            risk = "high"
            action = "alert"
        elif confidence >= 0.50:
            risk = "medium"
            action = "alert"
        else:
            risk = "low"
            action = "allow"
    else:
        summary = random.choice(NORMAL_INPUTS)
        confidence = random.uniform(0.0, 0.15)
        prediction = "NORMAL"
        label = 0
        risk = "low"
        action = "allow"

    return SecurityEvent(
        timestamp=dt,
        source_ip=ip,
        method=method,
        endpoint=endpoint,
        user_agent=ua[:512],
        input_summary=summary[:500],
        prediction=prediction,
        label=label,
        confidence=round(confidence, 4),
        model_name="cnn_1d",
        inference_time_ms=round(random.uniform(28.0, 45.0), 2),
        risk_level=risk,
        action=action,
        notes=f"demo event ({risk})",
    )


def clear_demo_data():
    """Xoá toàn bộ event + block có notes bắt đầu 'demo'."""
    n_ev = SecurityEvent.query.filter(
        SecurityEvent.notes.like("demo%")
    ).delete(synchronize_session=False)
    n_bl = BlockedIP.query.filter(
        BlockedIP.reason.like("demo%")
    ).delete(synchronize_session=False)
    n_al = AdminLog.query.filter(
        AdminLog.detail.like("demo%")
    ).delete(synchronize_session=False)
    db.session.commit()
    print(f"Đã xoá: {n_ev} events, {n_bl} blocked_ips, {n_al} admin_logs (demo)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--clear", action="store_true",
                        help="Xoá dữ liệu demo cũ thay vì sinh mới")
    parser.add_argument("--events", type=int, default=N_EVENTS)
    parser.add_argument("--days", type=int, default=DAYS_BACK)
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        if args.clear:
            clear_demo_data()
            return 0

        # Xoá dữ liệu demo cũ (nếu có) trước khi sinh mới
        clear_demo_data()

        print(f"Sinh {args.events} events trong {args.days} ngày...")
        events = []
        for _ in range(args.events):
            events.append(_make_event(_rand_dt(args.days)))
        db.session.add_all(events)

        # Sinh blocked IP demo
        print(f"Sinh {N_BLOCKED_IPS} blocked IPs...")
        now = datetime.now(timezone.utc)
        blocked_ips_pool = random.sample(IPS, N_BLOCKED_IPS)
        for ip in blocked_ips_pool:
            reason = random.choice([
                "demo: 3 critical events trong 5 phút",
                "demo: 5 critical events trong 5 phút",
                "demo: tấn công SQLi liên tục",
            ])
            expires = now + timedelta(minutes=random.choice([15, 30, 60]))
            db.session.add(BlockedIP(
                ip_address=ip,
                reason=reason,
                created_at=now - timedelta(minutes=random.randint(1, 30)),
                expires_at=expires,
                status="active",
            ))

        # Sinh admin logs demo
        print("Sinh admin logs...")
        admin_actions = [
            ("LOGIN", "admin", "demo: đăng nhập thành công"),
            ("UNBLOCK_IP", "203.0.113.42", "demo: gỡ block IP"),
            ("CHANGE_SETTING", "monitor_mode", "demo: đổi monitor → enforce"),
            ("SWITCH_MODEL", "cnn_bilstm", "demo: chuyển sang BiLSTM"),
        ]
        for action, target, detail in admin_actions:
            db.session.add(AdminLog(
                timestamp=now - timedelta(minutes=random.randint(5, 300)),
                username="admin",
                action=action,
                target=target,
                detail=detail,
                source_ip="127.0.0.1",
            ))

        db.session.commit()

        # In thống kê
        total = SecurityEvent.query.count()
        n_sqli = SecurityEvent.query.filter_by(prediction="SQL_INJECTION").count()
        n_normal = SecurityEvent.query.filter_by(prediction="NORMAL").count()
        n_critical = SecurityEvent.query.filter_by(risk_level="critical").count()
        n_blocked = BlockedIP.query.filter_by(status="active").count()

        print("\n" + "=" * 50)
        print("ĐÃ SINH DỮ LIỆU DEMO")
        print("=" * 50)
        print(f"  Tổng events:       {total}")
        print(f"  → SQL_INJECTION:   {n_sqli}")
        print(f"  → NORMAL:          {n_normal}")
        print(f"  → Critical risk:   {n_critical}")
        print(f"  → Blocked IPs:     {n_blocked}")
        print("=" * 50)
    return 0


if __name__ == "__main__":
    sys.exit(main())