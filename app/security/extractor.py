"""Extractor — gom các chuỗi input từ HTTP request để đưa vào model.

Trả về list các dict:
    {
        "source": "args" | "form" | "json" | "view_args",
        "field":  "q", "username", ...,
        "value":  "chuỗi cần kiểm tra",
        "truncated": True/False,
    }

Quy tắc an toàn:
- Bỏ qua password/token/secret/auth field.
- Bỏ qua file upload (bytes).
- Giới hạn số field + độ dài.
- Không phân tích header (không cần cho SQLi detection).
"""
from __future__ import annotations

import logging
from typing import Iterable

from flask import Request

logger = logging.getLogger(__name__)


# Field mà giá trị là dữ liệu nhạy cảm → KHÔNG đưa vào model
DEFAULT_AUTH_FIELDS = {
    "password", "passwd", "pass", "pwd",
    "secret", "token", "api_key", "apikey",
    "csrf_token", "authorization",
}


class InputExtractor:
    def __init__(
        self,
        auth_fields: Iterable[str] = DEFAULT_AUTH_FIELDS,
        max_fields: int = 20,
        max_input_length: int = 4096,
    ):
        self.auth_fields = {f.lower() for f in auth_fields}
        self.max_fields = max_fields
        self.max_input_length = max_input_length

    def _is_auth_field(self, name: str) -> bool:
        return name.lower() in self.auth_fields

    def _normalize(self, value) -> str | None:
        """Chuyển value bất kỳ về chuỗi an toàn."""
        if value is None:
            return None
        if isinstance(value, (bytes, bytearray)):
            return None  # bỏ qua binary
        if isinstance(value, (int, float, bool)):
            return str(value)
        if isinstance(value, (list, tuple)):
            # Nếu là list, nối bằng dấu phẩy (giữ nguyên ngữ nghĩa)
            return ", ".join(str(v) for v in value if v is not None)
        if isinstance(value, dict):
            # Nếu là nested dict, bỏ qua — không đệ quy để tránh DoS
            return None
        return str(value)

    def _push(self, out: list[dict], source: str, field: str,
              raw_value, truncated_counter: list[int]):
        if len(out) >= self.max_fields:
            return
        if self._is_auth_field(field):
            return
        text = self._normalize(raw_value)
        if not text or not text.strip():
            return
        truncated = False
        if len(text) > self.max_input_length:
            text = text[: self.max_input_length]
            truncated = True
            truncated_counter[0] += 1
        out.append({
            "source": source,
            "field": field,
            "value": text,
            "truncated": truncated,
        })

    def extract(self, req: Request) -> dict:
        """Trả về dict: {"items": [...], "truncated_count": N, "total_fields": M}."""
        items: list[dict] = []
        truncated_counter = [0]

        # 1. Query string
        for k, v in req.args.items(multi=True):
            self._push(items, "args", k, v, truncated_counter)
            if len(items) >= self.max_fields:
                break

        # 2. Form data
        if len(items) < self.max_fields and req.form:
            for k, v in req.form.items(multi=True):
                self._push(items, "form", k, v, truncated_counter)
                if len(items) >= self.max_fields:
                    break

        # 3. JSON body (chỉ khi content-type là JSON)
        if len(items) < self.max_fields and req.is_json:
            try:
                body = req.get_json(silent=True)
            except Exception:
                body = None
            if isinstance(body, dict):
                for k, v in body.items():
                    self._push(items, "json", k, v, truncated_counter)
                    if len(items) >= self.max_fields:
                        break

        # 4. View args (path parameters)
        view_args = getattr(req, "view_args", None)
        if len(items) < self.max_fields and view_args:
            for k, v in view_args.items():
                self._push(items, "view_args", k, v, truncated_counter)
                if len(items) >= self.max_fields:
                    break

        return {
            "items": items,
            "truncated_count": truncated_counter[0],
            "total_fields": len(items),
        }

    @staticmethod
    def summarize_for_log(items: list[dict], max_len: int = 500) -> str:
        """Tạo summary an toàn để lưu DB (truncate, mask value dài)."""
        if not items:
            return ""
        parts = []
        total = 0
        for it in items:
            piece = f"{it['source']}.{it['field']}={it['value']}"
            if total + len(piece) > max_len:
                remaining = max_len - total
                if remaining > 0:
                    parts.append(piece[:remaining] + "...")
                break
            parts.append(piece)
            total += len(piece) + 1
        return " | ".join(parts)