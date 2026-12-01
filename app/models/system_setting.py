from datetime import datetime, timezone
from app.extensions import db


class SystemSetting(db.Model):
    __tablename__ = "system_settings"
    key = db.Column(db.String(64), primary_key=True)
    value = db.Column(db.String(512), nullable=False)
    value_type = db.Column(db.String(20), default="string", nullable=False)
    description = db.Column(db.String(255))
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    