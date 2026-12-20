"""Process-local, bounded and default-redacted telemetry for the demo console."""
from __future__ import annotations

import contextvars
import os
import re
import secrets
import threading
import time
from collections import deque
from contextlib import contextmanager
from typing import Any

TRACE_ID = contextvars.ContextVar("emi_trace_id", default="")
SAFE_TEXT_LIMIT = 180
BUFFER_SIZE = max(50, min(5000, int(os.getenv("OBSERVABILITY_BUFFER_SIZE", "500"))))
_BUFFER: deque[dict[str, Any]] = deque(maxlen=BUFFER_SIZE)
_LOCK = threading.Lock()
_SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_ -]?key|token|password|secret|authorization)\s*[:=]\s*[^\s,;]+"),
    re.compile(r"\b\d{10,}\b"),
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I),
    re.compile(r"\b\d{4}\b"),
    re.compile(r"(?i)bearer\s+[^\s]+"),
]
_FORBIDDEN_KEYS = re.compile(r"(?i)(transcript|audio|prompt|message|content|account|customer|name|phone|email|pan|birth|secret|token|password|authorization|cookie|traceback|stack)")


def safe_text(value: Any) -> str:
    """Return short diagnostics with likely secrets/PII masked; never accept payload dumps."""
    text = str(value)[:SAFE_TEXT_LIMIT]
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


def safe_fields(fields: dict[str, Any] | None = None) -> dict[str, Any]:
    """Allow only known non-sensitive scalar telemetry; reject suspicious keys by default."""
    allowed = {"route", "method", "status", "duration_ms", "provider", "model", "stage",
               "span", "tool_name", "error_type", "error_code", "input_bytes",
               "transcript_chars", "reply_chars", "segment_count", "round_count",
               "tool_count", "message_count", "schema_count", "prompt_tokens",
               "completion_tokens", "success", "buffer_size"}
    clean: dict[str, Any] = {}
    for key, value in (fields or {}).items():
        normalized = str(key).lower()
        if _FORBIDDEN_KEYS.search(normalized) or normalized not in allowed:
            continue
        if isinstance(value, (bool, int, float)) or value is None:
            clean[normalized] = value
        elif isinstance(value, str):
            clean[normalized] = safe_text(value)
    return clean


def new_trace_id() -> str:
    return secrets.token_hex(12)


def record(event: str, fields: dict[str, Any] | None = None, trace_id: str | None = None) -> dict[str, Any]:
    item = {"at": time.time(), "trace_id": trace_id or TRACE_ID.get() or new_trace_id(),
            "event": safe_text(event), **safe_fields(fields)}
    with _LOCK:
        _BUFFER.append(item)
    return item


def snapshot(limit: int = 100) -> list[dict[str, Any]]:
    with _LOCK:
        rows = list(_BUFFER)
    return rows[-max(1, min(500, int(limit))):]


def trace_snapshot(trace_id: str, limit: int = 200) -> list[dict[str, Any]]:
    return [item for item in snapshot(500) if item["trace_id"] == trace_id][-limit:]


@contextmanager
def span(name: str, fields: dict[str, Any] | None = None):
    started = time.perf_counter()
    record("span.start", {"stage": name, **(fields or {})})
    try:
        yield
        record("span.end", {"stage": name, "duration_ms": round((time.perf_counter() - started) * 1000),
                            "success": True, **(fields or {})})
    except Exception as exc:
        record("span.error", {"stage": name, "duration_ms": round((time.perf_counter() - started) * 1000),
                              "success": False, "error_type": type(exc).__name__, **(fields or {})})
        raise
