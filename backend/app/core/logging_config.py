import logging
import re
import time
import uuid
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("banksathi.api")

_LOG_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Redact credentials inside database / HTTP URLs (e.g. postgresql://user:secret@host)
    (re.compile(r"((?:postgres(?:ql)?(?:\+\w+)?|https?)://[^:\s/]+:)([^@\s]+)(@)", re.IGNORECASE), r"\1***\3"),
    # Redact Bearer tokens and raw JWTs
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"), "[REDACTED_JWT]"),
    # Redact key=value / JSON credentials, OTPs, PINs, CVVs
    (
        re.compile(
            r"((?:password|passwd|secret|token|api[_-]?key|verify[_-]?key|otp|pin|cvv)\s*[:=]\s*['\"]?)([^'\",\s}]+)",
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
    # Redact Aadhaar-like 12-digit sequences & Indian PANs
    (re.compile(r"\b\d{4}[\s-]\d{4}[\s-]\d{4}\b"), "XXXX-XXXX-XXXX"),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "XXXXX****X"),
)


def redact_sensitive_log_text(text: str) -> str:
    masked = text
    for pattern, replacement in _LOG_REDACTION_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


class SensitiveDataRedactionFilter(logging.Filter):
    """Prevents credentials, tokens, OTPs, and PII from leaking into application logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            redacted = redact_sensitive_log_text(rendered)
            if redacted != rendered:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    root_logger = logging.getLogger()
    for handler in root_logger.handlers:
        if not any(isinstance(f, SensitiveDataRedactionFilter) for f in handler.filters):
            handler.addFilter(SensitiveDataRedactionFilter())
    # Avoid verbose per-request httpx logs leaking upstream URLs/headers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


class RequestTimingLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time-Ms"] = str(duration_ms)
        logger.info(
            "req_id=%s method=%s path=%s status=%s latency_ms=%s",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response
