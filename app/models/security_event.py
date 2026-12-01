from datetime import datetime, timezone
from app.extensions import db


class SecurityEvent(db.Model):
    __tablename__ = "security_events"
    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    timestamp = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
    request_id = db.Column(db.String(64), index=True)
    source_ip = db.Column(db.String(45), nullable=False, index=True)
    method = db.Column(db.String(10), nullable=False)
    endpoint = db.Column(db.String(255), index=True)
    user_agent = db.Column(db.String(512))
    input_summary = db.Column(db.Text)
    prediction = db.Column(db.String(20), nullable=False)
    label = db.Column(db.SmallInteger, nullable=False)
    confidence = db.Column(db.Float, nullable=False)
    model_name = db.Column(db.String(30), nullable=False)
    inference_time_ms = db.Column(db.Float)
    risk_level = db.Column(db.String(20), nullable=False, index=True)
    action = db.Column(db.String(20), nullable=False, index=True)
    notes = db.Column(db.Text)