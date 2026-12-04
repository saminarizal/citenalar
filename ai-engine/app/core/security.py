"""Proteksi API lokal (ADR-0005).

- Token sesi acak 256-bit, dibandingkan constant-time.
- Header Host harus persis loopback:port (mitigasi DNS rebinding).
"""

from __future__ import annotations

import hmac
import secrets
from collections.abc import Awaitable, Callable, Iterable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from app.core.errors import ErrorCode, error_response

TOKEN_BYTES = 32


def new_session_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


class LocalAuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, token: str, allowed_hosts: Iterable[str]) -> None:
        super().__init__(app)
        if len(token) < 32:
            raise ValueError("session token too short")
        self._token = token.encode()
        self._allowed_hosts = frozenset(h.lower() for h in allowed_hosts)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("x-request-id")
        host = request.headers.get("host", "").lower()
        if host not in self._allowed_hosts:
            return error_response(421, ErrorCode.FORBIDDEN_HOST, "Host not allowed", request_id)

        auth = request.headers.get("authorization", "")
        scheme, _, presented = auth.partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(presented.encode(), self._token):
            return error_response(401, ErrorCode.UNAUTHORIZED, "Missing or invalid session token", request_id)

        return await call_next(request)
