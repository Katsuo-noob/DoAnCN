import os
import sys

from app import create_app
from app.extensions import db
from app.models.system_setting import SystemSetting
from app.models.user import User


def main() -> int:
    app = create_app()
    with app.app_context():
        db.create_all()

        # Seed admin
        username = os.getenv("ADMIN_USERNAME", "admin")
        email = os.getenv("ADMIN_EMAIL", "admin@example.com")
        password = os.getenv("ADMIN_PASSWORD", "Admin@123456")
        if not User.query.filter_by(username=username).first():
            u = User(username=username, email=email)
            u.set_password(password)
            db.session.add(u)
            print(f"✅ Tạo admin: {username}")
        else:
            print(f"User {username} đã tồn tại")

        # Seed settings mặc định
        defaults = {
            "active_model":         ("cnn_1d", "string", "Model DL đang active"),
            "monitor_mode":         ("true",   "bool",   "true=Monitor, false=Enforce"),
            "risk_low_max":         ("0.50",   "float",  "Ngưỡng Low/Medium"),
            "risk_medium_max":      ("0.70",   "float",  "Ngưỡng Medium/High"),
            "risk_high_max":        ("0.90",   "float",  "Ngưỡng High/Critical"),
            "block_threshold":      ("3",      "int",    "Số critical events để block"),
            "block_window_minutes": ("5",      "int",    "Cửa sổ đếm (phút)"),
            "block_duration_minutes":("15",    "int",    "Thời gian block (phút)"),
        }
        for key, (val, vtype, desc) in defaults.items():
            if not SystemSetting.query.get(key):
                db.session.add(SystemSetting(
                    key=key, value=val, value_type=vtype, description=desc,
                ))
                print(f"  + setting: {key} = {val}")

        db.session.commit()
        print("✅ Seed xong")
    return 0


if __name__ == "__main__":
    sys.exit(main())