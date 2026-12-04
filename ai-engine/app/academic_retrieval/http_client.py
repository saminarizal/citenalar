"""HTTP client bersama untuk provider akademik.

- Rate limit + konkurensi per kelas endpoint (RatePolicy).
- Retry dengan exponential backoff + jitter untuk 429/5xx/timeout; menghormati Retry-After.
- Circuit breaker per provider.
- Pemetaan status HTTP → ProviderError (docs/05 §5).
- Log transparansi request keluar tanpa secret (NFR-02, FR-SYS-08).
"""

from __future__ import annotations

import asyncio
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from app import __version__
from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.provider_health import CircuitBreaker
from app.academic_retrieval.providers.base_provider import ProviderStatus
from app.academic_retrieval.rate_limiter import RateLimiter, RatePolicy
from app.core.errors import ErrorCode

USER_AGENT = f"CiteNalar/{__version__} (+https://github.com/saminarizal/citenalar)"
SECRET_PARAMS = frozenset({"api_key", "apikey", "apiKey", "insttoken", "x-els-apikey", "x-api-key"})
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})

Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class OutgoingRequest:
    at: str
    provider: str
    method: str
    url: str  # tanpa parameter rahasia
    status: int | None
    latency_ms: int
    attempt: int


class RequestLog:
    """Ring buffer request keluar untuk panel transparansi."""

    def __init__(self, maxlen: int = 500) -> None:
        self._items: deque[OutgoingRequest] = deque(maxlen=maxlen)

    def add(self, item: OutgoingRequest) -> None:
        self._items.append(item)

    def recent(self, limit: int = 100) -> list[OutgoingRequest]:
        return list(self._items)[-limit:]


def redact_params(params: Mapping[str, Any] | None) -> dict[str, Any]:
    if not params:
        return {}
    return {k: ("***" if k.lower() in {p.lower() for p in SECRET_PARAMS} else v) for k, v in params.items()}


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    now = now or datetime.now(UTC)
    return max(0.0, (when - now).total_seconds())


@dataclass
class RetryPolicy:
    max_retries: int = 3
    base_delay_s: float = 1.0
    max_delay_s: float = 60.0
    jitter: Callable[[], float] = field(default=random.random)  # bukan kriptografi

    def delay(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return float(min(self.max_delay_s, retry_after))
        backoff = self.base_delay_s * (2 ** (attempt - 1))
        return float(min(self.max_delay_s, backoff * (0.5 + float(self.jitter()))))


StatusMapper = Callable[[int, httpx.Response], ProviderError | None]


class ProviderHttpClient:
    def __init__(
        self,
        provider_id: str,
        policies: Mapping[str, RatePolicy],
        *,
        timeout_s: float = 20.0,
        retry: RetryPolicy | None = None,
        breaker: CircuitBreaker | None = None,
        log: RequestLog | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
        status_mapper: StatusMapper | None = None,
    ) -> None:
        if "default" not in policies:
            raise ValueError("policies must include 'default'")
        self.provider_id = provider_id
        self._limiters = {name: RateLimiter(p, sleep=sleep) for name, p in policies.items()}
        self._retry = retry or RetryPolicy()
        self.breaker = breaker or CircuitBreaker()
        self._log = log or RequestLog()
        self._sleep = sleep
        self._status_mapper = status_mapper
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_s),
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            transport=transport,
            follow_redirects=True,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _error(self, http_status: int | None, resp: httpx.Response | None, message: str) -> ProviderError:
        if resp is not None and http_status is not None and self._status_mapper is not None:
            mapped = self._status_mapper(http_status, resp)
            if mapped is not None:
                return mapped
        retry_after = parse_retry_after(resp.headers.get("Retry-After")) if resp is not None else None
        pid = self.provider_id
        match http_status:
            case 400:
                return ProviderError(pid, ErrorCode.QUERY_UNSUPPORTED, ProviderStatus.CONNECTED, message, 400)
            case 401:
                return ProviderError(
                    pid,
                    ErrorCode.PROVIDER_AUTH_REQUIRED,
                    ProviderStatus.AUTHENTICATION_REQUIRED,
                    message,
                    401,
                )
            case 403:
                return ProviderError(
                    pid,
                    ErrorCode.PROVIDER_AUTH_REQUIRED,
                    ProviderStatus.AUTHENTICATION_REQUIRED,
                    message,
                    403,
                )
            case 429:
                return ProviderError(
                    pid,
                    ErrorCode.PROVIDER_RATE_LIMITED,
                    ProviderStatus.RATE_LIMITED,
                    message,
                    429,
                    retry_after,
                )
            case _:
                return ProviderError(
                    pid,
                    ErrorCode.PROVIDER_UNAVAILABLE,
                    ProviderStatus.UNAVAILABLE,
                    message,
                    http_status,
                    retry_after,
                )

    async def request(
        self,
        method: str,
        url: str,
        *,
        endpoint_class: str = "default",
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: Any = None,
        allow_404: bool = False,
    ) -> httpx.Response | None:
        """Kirim request dengan rate limit, retry, dan breaker.

        Return None hanya bila `allow_404` dan provider menjawab 404 (mis. DOI tidak ada).
        """
        if not self.breaker.allow():
            raise ProviderError(
                self.provider_id,
                ErrorCode.PROVIDER_UNAVAILABLE,
                ProviderStatus.UNAVAILABLE,
                f"{self.provider_id} sementara dinonaktifkan setelah kegagalan berulang.",
                retry_after_s=self.breaker.retry_after_s(),
            )
        limiter = self._limiters.get(endpoint_class, self._limiters["default"])
        safe_url = url + ("?" + urlencode(redact_params(params), doseq=True) if params else "")
        attempt = 0
        while True:
            attempt += 1
            t0 = time.perf_counter()
            resp: httpx.Response | None = None
            try:
                async with limiter.slot():
                    resp = await self._client.request(
                        method, url, params=params, headers=headers, json=json_body
                    )
            except httpx.TimeoutException as exc:
                err: ProviderError | None = self._error(
                    None, None, f"{self.provider_id}: timeout ({exc.__class__.__name__})"
                )
            except httpx.TransportError as exc:
                err = self._error(None, None, f"{self.provider_id}: koneksi gagal ({exc.__class__.__name__})")
            else:
                err = None
            latency = int((time.perf_counter() - t0) * 1000)
            self._log.add(
                OutgoingRequest(
                    at=datetime.now(UTC).isoformat(),
                    provider=self.provider_id,
                    method=method,
                    url=safe_url,
                    status=resp.status_code if resp is not None else None,
                    latency_ms=latency,
                    attempt=attempt,
                )
            )

            if resp is not None:
                if resp.status_code < 400:
                    self.breaker.record_success()
                    return resp
                if resp.status_code == 404 and allow_404:
                    self.breaker.record_success()
                    return None
                err = self._error(resp.status_code, resp, _short_body(resp, self.provider_id))

            assert err is not None
            retryable = err.http_status in RETRYABLE_STATUS or err.http_status is None
            if err.http_status is None or (err.http_status is not None and err.http_status >= 500):
                self.breaker.record_failure()
            if not retryable or attempt > self._retry.max_retries:
                raise err
            await self._sleep(self._retry.delay(attempt, err.retry_after_s))


def _short_body(resp: httpx.Response, provider_id: str) -> str:
    text = resp.text[:300].replace("\n", " ") if resp.content else ""
    return f"{provider_id}: HTTP {resp.status_code} {text}".strip()
