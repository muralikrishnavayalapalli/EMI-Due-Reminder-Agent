"""One id for each HTTP request. It is in the response header, in every log line and in every event."""
import logging
import secrets
import time
from contextvars import ContextVar

request_id: ContextVar[str] = ContextVar("request_id", default="")
logger = logging.getLogger("emi_agent")


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get() or "-"
        return True


def setup_logging() -> None:
    if logger.handlers:
        return
    formatter = logging.Formatter("%(asctime)sZ %(levelname)s request=%(request_id)s %(message)s")
    formatter.converter = time.gmtime
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.addFilter(RequestIdFilter())
    logger.setLevel(logging.INFO)


class RequestIdMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        new_id, start, status = secrets.token_hex(6), time.perf_counter(), 500
        token = request_id.set(new_id)

        async def send_with_id(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message.get("headers", []), (b"x-request-id", new_id.encode())]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            if scope["path"] != "/health":  # called every few seconds
                ms = round((time.perf_counter() - start) * 1000)
                logger.info("%s %s %s %dms", scope["method"], scope["path"], status, ms)
            request_id.reset(token)
