"""CDP-Client: WebSocket, id/response-Matching, Reconnect/Backoff, Sanitizing."""

from .client import BROWSER_PING, PAGE_PING, CdpClient
from .connection import close_all, get_client
from .errors import (
    CdpConnectionError,
    CdpError,
    CdpEvaluationError,
    CdpProtocolError,
    CdpTimeoutError,
)
from .retry import RetryPolicy
from .run_lock import RunLockHeld
from .sanitize import require_finite, safe_string

__all__ = [
    "BROWSER_PING",
    "PAGE_PING",
    "CdpClient",
    "CdpConnectionError",
    "CdpError",
    "CdpEvaluationError",
    "CdpProtocolError",
    "CdpTimeoutError",
    "RetryPolicy",
    "RunLockHeld",
    "close_all",
    "get_client",
    "require_finite",
    "safe_string",
]
