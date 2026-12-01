"""Middleware bảo mật — pipeline: extract → inference → risk → action → log."""
from __future__ import annotations

import logging
import time
import uuid

from flask import Flask, abort, current_app, g, request

from app.security.client_ip import resolve_client_ip

logger = logging.getLogger(__name__)

# Danh sách endpoint bỏ qua (không kiểm tra SQLi)
_DEFAULT_SKIP_PREFIXES = (
    "/static/",
    "/health",
    "/api/health",
    "/auth/login",
    "/auth/logout",
    "/favicon.ico",
)

# Static extension
_DEFAULT_STATIC_EXTS = (
    ".css", ".js", ".png", ".jpg", ".jpeg", ".gif",
    ".ico", ".svg", ".woff", ".woff2", ".ttf", ".map",
)


def _should_skip(path: str, skip_endpoints: list[str], static_exts: list[str]) -> bool:
    # Prefix mặc định
    for p in _DEFAULT_SKIP_PREFIXES:
        if path.startswith(p):
            return True
    # Endpoint từ config
    for ep in skip_endpoints or []:
        if ep.endswith("/*"):
            if path.startswith(ep[:-1]):
                return True
        elif path == ep:
            return True
    # Static extension
    lower = path.lower()
    for ext in (static_exts or _DEFAULT_STATIC_EXTS):
        if lower.endswith(ext):
            return True
    return False


def _get_monitor_mode() -> bool:
    """Đọc monitor_mode từ DB; fallback config."""
    try:
        from app.models.system_setting import SystemSetting
        row = SystemSetting.query.get("monitor_mode")
        if row is not None:
            return row.value.lower() in ("true", "1", "yes", "on")
    except Exception as e:
        logger.debug("Không đọc được monitor_mode từ DB: %s", e)
    try:
        return bool(current_app.config.get("MONITOR_MODE", True))
    except Exception:
        return True


def register_middleware(app: Flask) -> None:
    """Gắn before_request + after_request hooks."""

    cfg_yaml = app.config.get("YAML", {}).get("security", {})
    skip_endpoints = cfg_yaml.get("skip_endpoints", [])
    static_exts = cfg_yaml.get("skip_static_extensions", [])
    max_input_len = int(cfg_yaml.get("max_input_length", 4096))
    max_fields = int(cfg_yaml.get("max_fields_per_request", 20))
    auth_fields = cfg_yaml.get("auth_field_names", [])
    log_input_max = int(cfg_yaml.get("log_input_max_length", 500))

    # Import trễ để tránh circular
    from app.deep_learning.model_manager import ModelManager
    from app.security.extractor import InputExtractor
    from app.security.ip_manager import get_ip_manager
    from app.security.logger import get_security_logger
    from app.security.risk_engine import get_risk_engine

    extractor = InputExtractor(
        auth_fields=auth_fields,
        max_fields=max_fields,
        max_input_length=max_input_len,
    )
    security_logger = get_security_logger()

    # ---------- BEFORE REQUEST ----------
    @app.before_request
    def _security_pipeline():
        # Gắn request_id cho tracing
        g.request_id = str(uuid.uuid4())[:16]
        g.security_context = {
            "request_id": g.request_id,
            "skipped": False,
            "degraded": False,
            "ip": None,
            "prediction": None,
            "label": 0,
            "confidence": 0.0,
            "risk_level": "low",
            "action": "allow",
            "model_name": None,
            "inference_time_ms": 0.0,
            "max_input_confidence": 0.0,
            "n_inputs": 0,
            "blocked_by_ip": False,
        }

        path = request.path

        # 1. Skip
        if _should_skip(path, skip_endpoints, static_exts):
            g.security_context["skipped"] = True
            return None

        # 2. Resolve IP
        try:
            ip = resolve_client_ip(current_app)
        except Exception as e:
            logger.warning("Không resolve được IP: %s", e)
            ip = "unknown"
        g.security_context["ip"] = ip

        # 3. IP đang bị block?
        ip_is_blocked = False
        try:
            ipm = get_ip_manager()
            if ip != "unknown" and ipm.is_blocked(ip):
                ip_is_blocked = True
        except Exception as e:
            logger.debug("Lỗi check IP blocked (bỏ qua): %s", e)

        if ip_is_blocked:
            g.security_context["blocked_by_ip"] = True
            g.security_context["action"] = "block"
            g.security_context["risk_level"] = "critical"
            logger.warning("Chặn request từ IP đang bị block: %s %s", ip, path)
            abort(403)
            
        # 4. Extract inputs
        try:
            extracted = extractor.extract(request)
            items = extracted["items"]
            g.security_context["n_inputs"] = len(items)
        except Exception as e:
            logger.exception("Lỗi extract inputs: %s", e)
            g.security_context["degraded"] = True
            return None

        if not items:
            return None  # không có gì để kiểm tra

        # 5. Inference
        mm = ModelManager()
        svc = mm.get_service()
        if not svc.is_ready:
            logger.warning("Model chưa sẵn sàng — degraded mode")
            g.security_context["degraded"] = True
            return None

        try:
            texts = [it["value"] for it in items]
            predictions = svc.predict_batch(texts)
        except Exception as e:
            logger.exception("Lỗi inference: %s", e)
            g.security_context["degraded"] = True
            return None

        # 6. Chọn input có confidence SQLi cao nhất làm đại diện
        sqlis = [p for p in predictions if p["label"] == 1]
        if sqlis:
            worst = max(sqlis, key=lambda p: p["confidence"])
        else:
            worst = max(predictions, key=lambda p: p["confidence"])

        g.security_context.update({
            "prediction": worst["prediction"],
            "label": worst["label"],
            "confidence": worst["confidence"],
            "max_input_confidence": worst["confidence"],
            "model_name": worst["model_name"],
            "inference_time_ms": worst["inference_time_ms"],
        })

        # 7. Risk evaluation
        try:
            engine = get_risk_engine()
            decision = engine.evaluate(worst["label"], worst["confidence"])
        except Exception as e:
            logger.exception("Lỗi risk engine: %s", e)
            decision = None

        if decision is None:
            g.security_context["degraded"] = True
            return None

        g.security_context["risk_level"] = decision.risk_level
        monitor_mode = _get_monitor_mode()
        g.security_context["monitor_mode"] = monitor_mode

        # 8. Quyết định action thực tế
        # RiskEngine trả action = "block" cho critical, nhưng chỉ enforce nếu !monitor_mode
        final_action = decision.action
        if decision.action == "block" and monitor_mode:
            final_action = "alert"  # Monitor mode: chỉ alert
        g.security_context["action"] = final_action

        # 9. Log event
        summary = ""
        try:
            summary = InputExtractor.summarize_for_log(items, max_len=log_input_max)
        except Exception:
            pass

        try:
            security_logger.log_event(
                source_ip=ip,
                method=request.method,
                endpoint=path,
                prediction=worst["prediction"],
                label=worst["label"],
                confidence=worst["confidence"],
                model_name=worst["model_name"],
                inference_time_ms=worst["inference_time_ms"],
                risk_level=decision.risk_level,
                action=final_action,
                input_summary=summary,
                request_id=g.request_id,
                user_agent=request.headers.get("User-Agent"),
                notes=decision.reason,
            )
        except Exception as e:
            logger.exception("Lỗi log event: %s", e)

        # 10. Cập nhật IPManager (chỉ khi critical)
        if decision.risk_level == "critical" and ip != "unknown":
            try:
                ipm = get_ip_manager()
                ipm.record_event_and_maybe_block(ip, decision.risk_level)
            except Exception as e:
                logger.exception("Lỗi IPManager: %s", e)

        # 11. Enforce: block nếu critical và !monitor_mode
        if final_action == "block":
            logger.warning(
                "BLOCK request %s %s từ %s (risk=%s, conf=%.3f)",
                request.method, path, ip, decision.risk_level, worst["confidence"],
            )
            abort(403)

        return None

    # ---------- AFTER REQUEST ----------
    @app.after_request
    def _add_headers(response):
        ctx = getattr(g, "security_context", None)
        if not ctx:
            return response
        response.headers["X-Request-Id"] = ctx.get("request_id", "")
        if not ctx.get("skipped") and ctx.get("model_name"):
            response.headers["X-Detection-Model"] = ctx["model_name"]
            response.headers["X-Detection-Result"] = ctx.get("prediction") or ""
            response.headers["X-Detection-Risk"] = ctx.get("risk_level") or ""
            response.headers["X-Detection-Confidence"] = f"{ctx.get('confidence', 0.0):.4f}"
            response.headers["X-Detection-Action"] = ctx.get("action") or ""
        return response

    # ---------- ERROR HANDLER 403 ----------
    @app.errorhandler(403)
    def _handle_forbidden(err):
        from flask import jsonify
        ctx = getattr(g, "security_context", {}) or {}
        if request.path.startswith("/api/"):
            return jsonify({
                "error": "forbidden",
                "reason": "security_policy",
                "request_id": ctx.get("request_id"),
                "risk_level": ctx.get("risk_level"),
            }), 403
        return (
            "<h1>403 — Yêu cầu bị từ chối bởi hệ thống bảo mật</h1>"
            f"<p>Request ID: {ctx.get('request_id', '?')}</p>",
            403,
        )

    logger.info(
        "Middleware khởi tạo: skip=%d endpoints, max_input_len=%d, max_fields=%d",
        len(skip_endpoints), max_input_len, max_fields,
    )