from datetime import datetime, timedelta, timezone

from app import create_app
from app.extensions import db
from app.models.security_event import SecurityEvent
from app.security.logger import get_security_logger

app = create_app()
with app.app_context():
    sl = get_security_logger()

    # Xoá sạch event cũ để test sạch (chỉ trong script test)
    n_before = SecurityEvent.query.count()

    # Ghi 1 event SQLi
    eid = sl.log_event(
        source_ip="203.0.113.42",
        method="GET",
        endpoint="/search",
        prediction="SQL_INJECTION",
        label=1,
        confidence=0.9876,
        model_name="cnn_1d",
        inference_time_ms=32.4,
        risk_level="critical",
        action="alert",
        input_summary="args.q=' OR 1=1 --",
        user_agent="Mozilla/5.0 test",
        notes="Test event",
    )
    print("Ghi event OK, id =", eid)

    # Ghi 1 event NORMAL (để test count)
    sl.log_event(
        source_ip="203.0.113.42",
        method="GET",
        endpoint="/search",
        prediction="NORMAL",
        label=0,
        confidence=0.02,
        model_name="cnn_1d",
        inference_time_ms=31.0,
        risk_level="low",
        action="allow",
    )

    n_after = SecurityEvent.query.count()
    print("Tổng events trước/sau:", n_before, "->", n_after)

    # Count theo IP
    cnt = sl.count_events_by_ip("203.0.113.42")
    print("Events của 203.0.113.42:", cnt)

    cnt_critical = sl.count_events_by_ip(
        "203.0.113.42", risk_level="critical",
        since=datetime.now(timezone.utc) - timedelta(minutes=5),
    )
    print("Critical events trong 5 phút:", cnt_critical)

    # In 3 event gần nhất
    recent = SecurityEvent.query.order_by(SecurityEvent.id.desc()).limit(3).all()
    print("\n3 events gần nhất:")
    for ev in recent:
        print(f"  id={ev.id}  ip={ev.source_ip}  {ev.prediction}  "
              f"conf={ev.confidence:.4f}  risk={ev.risk_level}  action={ev.action}")