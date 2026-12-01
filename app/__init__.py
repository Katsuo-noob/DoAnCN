import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from app.config import get_config
from app.extensions import csrf, db, login_manager, migrate


def create_app(config_class=None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class or get_config())

    _setup_logging(app)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    with app.app_context():
        from app import models  # noqa: F401
        # ... sau khi register_blueprint(api_bp, ...)

    # Khởi tạo ModelManager (load model 1 lần)
    from app.deep_learning.model_manager import ModelManager
    ModelManager().init_app(app)

    from app.security.middleware import register_middleware
    register_middleware(app)
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.security import security_bp
    from app.routes.api import api_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(dashboard_bp, url_prefix="/dashboard")
    app.register_blueprint(security_bp, url_prefix="/security")
    app.register_blueprint(api_bp, url_prefix="/api")

    return app


def _setup_logging(app: Flask):
    log_dir = Path(app.config["BASE_DIR"]) / "logs"
    log_dir.mkdir(exist_ok=True)
    fmt = logging.Formatter(
        "[%(asctime)s] %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    file_h = RotatingFileHandler(
        log_dir / "app.log", maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_h.setFormatter(fmt)
    if not app.logger.handlers:
        app.logger.addHandler(console)
        app.logger.addHandler(file_h)
    app.logger.setLevel(logging.INFO)

    @app.errorhandler(403)
    def forbidden(e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "forbidden"}), 403
        return render_template("base.html", error="403 - Bị từ chối"), 403