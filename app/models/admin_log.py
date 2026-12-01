from datetime import datetime, timezone
from app.extensions import db


class AdminLog(db.Model):
    __tablename__ = "admin_logs"
    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    timestamp = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
    username = db.Column(db.String(64), nullable=False, index=True)
    action = db.Column(db.String(64), nullable=False, index=True)
    target = db.Column(db.String(255))
    detail = db.Column(db.Text)
    source_ip = db.Column(db.String(45))