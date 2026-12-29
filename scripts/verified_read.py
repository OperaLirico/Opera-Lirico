"""REA bounded recovery for idempotent reads. Domain validators own acceptance."""
import ssl
import time
from http.client import IncompleteRead, RemoteDisconnected
from urllib.error import HTTPError, URLError


class EvidenceGap(ValueError):
    """Only raise for a specific, expected condition with an approved alternate."""


def retryable(error):
    # A server-selected retry time belongs to a later sweep, never a tight local loop.
    if isinstance(error, HTTPError):
        return error.code in {408, 500, 502, 503, 504} and (error.headers or {}).get("Retry-After") is None
    cause = error.reason if isinstance(error, URLError) else error
    if isinstance(cause, ssl.SSLError):
        return False
    return isinstance(cause, (TimeoutError, ConnectionError, IncompleteRead, RemoteDisconnected)) or (
        isinstance(error, URLError) and isinstance(cause, OSError))


def verified_read(read, verify, *, failures, alternate=None, attempts=2):
    """Return one verified result. Never merge partial responses or replay writes.

    Pass zero-argument read functions and a validator that raises on failure.
    The trace contains only exception classes or HTTP codes, never URLs or bodies.
    """
    if type(attempts) is not int or not 1 <= attempts <= 3:
        raise ValueError("Expected a request budget between 1 and 3")
    for attempt in range(attempts):
        try:
            raw = read()
        except (URLError, OSError, IncompleteRead, RuntimeError) as exc:
            failures.append(f"HTTP {exc.code}" if isinstance(exc, HTTPError) else type(exc).__name__)
            if attempt + 1 == attempts or not retryable(exc):
                raise
        else:
            try:
                return verify(raw)
            except EvidenceGap:
                failures.append("EvidenceGap")
                if alternate is None or attempt + 1 == attempts:
                    raise
                read, alternate = alternate, None
        time.sleep(2 ** attempt)
