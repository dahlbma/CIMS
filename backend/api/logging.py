from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Callable

from fastapi import FastAPI, Request, Response


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in (
            "request_id",
            "method",
            "path",
            "status_code",
            "duration_ms",
        ):
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_structured_logging(level: str) -> None:
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    try:
        root.setLevel(level)
    except ValueError as exc:
        raise RuntimeError(f"Invalid CIMS_LOG_LEVEL: {level!r}.") from exc


def install_request_logging(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_logging(
        request: Request,
        call_next: Callable,
    ) -> Response:
        started = time.perf_counter()
        request_id = request.headers.get("X-Request-ID") or str(
            uuid.uuid4()
        )
        request.state.request_id = request_id
        logger = logging.getLogger("cims.http")
        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "Unhandled request failure.",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "duration_ms": round(
                        (time.perf_counter() - started) * 1_000, 3
                    ),
                },
            )
            raise
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "Request completed.",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round(
                    (time.perf_counter() - started) * 1_000, 3
                ),
            },
        )
        return response
