
from flask import Flask, request


def resolve_client_ip(app: Flask) -> str:
    remote = request.remote_addr or ""
    trusted = set(app.config.get("TRUSTED_PROXIES", []) or [])
    if remote and remote in trusted:
        xff = request.headers.get("X-Forwarded-For", "")
        for ip in [p.strip() for p in xff.split(",") if p.strip()]:
            if ip not in trusted:
                return ip
    return remote or "unknown"