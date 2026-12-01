"""Cấu hình Flask — đọc .env + config.yaml."""
import os
from pathlib import Path                                                                                

import yaml
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

_CONFIG_PATH = BASE_DIR / "config.yaml"
if not _CONFIG_PATH.exists():
    raise FileNotFoundError(f"Thiếu config.yaml tại {_CONFIG_PATH}")

with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
    YAML_CONFIG = yaml.safe_load(f)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure")
    WTF_CSRF_SECRET_KEY = os.getenv("WTF_CSRF_SECRET_KEY", SECRET_KEY)

    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'dev.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 300}

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False

    MAX_CONTENT_LENGTH = 2 * 1024 * 1024
    WTF_CSRF_TIME_LIMIT = None

    MODEL_ACTIVE = os.getenv("MODEL_ACTIVE", YAML_CONFIG["model"]["active"])
    MODEL_DIR = str(BASE_DIR / os.getenv("MODEL_DIR", "artifacts"))

    MONITOR_MODE = os.getenv("MONITOR_MODE", "true").lower() == "true"
    TRUSTED_PROXIES = [
        p.strip() for p in os.getenv("TRUSTED_PROXIES", "").split(",") if p.strip()
    ]

    YAML = YAML_CONFIG
    BASE_DIR = str(BASE_DIR)                  # Đường dẫn gốc dạng chuỗi
    # Dùng biến Path gốc để tính toán, rồi mới ép về str
    _BASE_PATH = Path(__file__).resolve().parent.parent
    DATASET_DIR = str(_BASE_PATH / "dataset")
    ARTIFACTS_DIR = str(_BASE_PATH / "artifacts")
    REPORTS_DIR = str(_BASE_PATH / "reports")


class DevConfig(Config):
    DEBUG = True


class ProdConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False


_MAP = {"development": DevConfig, "production": ProdConfig, "testing": TestConfig}


def get_config():
    return _MAP.get(os.getenv("FLASK_ENV", "development").lower(), DevConfig)