from datetime import datetime, timezone
from app.extensions import db


class BlockedIP(db.Model):
    __tablename__ = "blocked_ips"
    id = db.Column(db.Integer, primary_key=True)
    ip_address = db.Column(db.String(45), nullable=False, index=True)
    reason = db.Column(db.String(255), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    expires_at = db.Column(db.DateTime(timezone=True), index=True)
    status = db.Column(
        db.String(20), default="active", nullable=False, index=True
    )
    removed_by = db.Column(db.String(64))
    removed_at = db.Column(db.DateTime(timezone=True))