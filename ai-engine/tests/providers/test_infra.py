from __future__ import annotations

import asyncio

import httpx
import pytest

from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.http_client import ProviderHttpClient, RequestLog, RetryPolicy, parse_retry_after
from app.academic_retrieval.metadata_normalizer import (
    normalize_doi,
    normalize_title,
    reconstruct_inverted_abstract,
    strip_markup,
    year_from_parts,
)
from app.academic_retrieval.provider_health import BreakerState, CircuitBreaker
from app.academic_retrieval.providers.base_provider import ProviderStatus
from app.academic_retrieval.rate_limiter import AsyncTokenBucket, RatePolicy
from app.core.errors import ErrorCode

from .helpers import Recorder, json_response


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.t

    async def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.t += s


async def test_token_bucket_spaces_requests() -> None:
    clock = FakeClock()
    bucket = AsyncTokenBucket(rate_per_s=2.0, burst=1, clock=clock, sleep=clock.sleep)
    for _ in range(3):
        await bucket.acquire()
    # 3 request pada 2 rps dengan burst 1: dua jeda masing-masing 0,5 s
    assert clock.sleeps == pytest.approx([0.5, 0.5])


def test_rate_policy_validation() -> None:
    with pytest.raises(ValueError):
        RatePolicy(0)


def test_circuit_breaker_opens_and_half_opens() -> None:
    clock = FakeClock()
    br = CircuitBreaker(failure_threshold=2, reset_after_s=10, clock=clock)
    br.record_failure()
    assert br.state is BreakerState.CLOSED
    br.record_failure()
    assert br.state is BreakerState.OPEN and not br.allow()
    clock.t = 10
    assert br.state is BreakerState.HALF_OPEN
    assert br.allow() is True
    assert br.allow() is False  # hanya satu probe
    br.record_success()
    assert br.state is BreakerState.CLOSED


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10.1038/nature14539", "10.1038/nature14539"),
        ("https://doi.org/10.1038/NATURE14539", "10.1038/nature14539"),
        ("doi:10.1145/3448250.", "10.1145/3448250"),
        (" http://dx.doi.org/10.1000/xyz ", "10.1000/xyz"),
        ("not a doi", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_doi(raw: str | None, expected: str | None) -> None:
    assert normalize_doi(raw) == expected


def test_normalize_title_and_markup() -> None:
    assert normalize_title("<i>Deep</i>  Learning: A Review!") == "deep learning a review"
    assert strip_markup("<jats:p>Hello &amp; world</jats:p>") == "Hello & world"
    assert reconstruct_inverted_abstract({"world": [1], "Hello": [0]}) == "Hello world"
    assert year_from_parts([[2015, 5, 27]]) == 2015
    assert year_from_parts([[None]]) is None


def test_parse_retry_after() -> None:
    assert parse_retry_after("7") == 7.0
    assert parse_retry_after(None) is None
    assert parse_retry_after("garbage") is None


def _client(rec: Recorder, sleeps: list[float], retries: int = 3) -> ProviderHttpClient:
    async def sleep(s: float) -> None:
        sleeps.append(s)

    return ProviderHttpClient(
        "test",
        {"default": RatePolicy(1000, 10, 10)},
        transport=rec.transport,
        sleep=sleep,
        retry=RetryPolicy(max_retries=retries, jitter=lambda: 0.5),
        log=RequestLog(),
    )


async def test_retry_honours_retry_after_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(_: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return (
            json_response({}, 429, {"Retry-After": "2"}) if calls["n"] == 1 else json_response({"ok": True})
        )

    sleeps: list[float] = []
    rec = Recorder(handler)
    resp = await _client(rec, sleeps).request("GET", "https://x.test/a")
    assert resp is not None and resp.json() == {"ok": True}
    assert sleeps == [2.0]


async def test_5xx_retries_then_unavailable_and_breaker_counts() -> None:
    rec = Recorder(lambda _: json_response({}, 503))
    sleeps: list[float] = []
    client = _client(rec, sleeps, retries=2)
    with pytest.raises(ProviderError) as ei:
        await client.request("GET", "https://x.test/a")
    assert ei.value.code is ErrorCode.PROVIDER_UNAVAILABLE
    assert ei.value.status is ProviderStatus.UNAVAILABLE
    assert len(rec.requests) == 3  # 1 + 2 retry
    assert sleeps == [1.0, 2.0]  # backoff eksponensial (jitter 0.5 → faktor 1.0)


async def test_401_not_retried() -> None:
    rec = Recorder(lambda _: json_response({"error": "bad key"}, 401))
    with pytest.raises(ProviderError) as ei:
        await _client(rec, []).request("GET", "https://x.test/a")
    assert ei.value.status is ProviderStatus.AUTHENTICATION_REQUIRED
    assert len(rec.requests) == 1


async def test_404_allowed_returns_none() -> None:
    rec = Recorder(lambda _: json_response({}, 404))
    assert await _client(rec, []).request("GET", "https://x.test/a", allow_404=True) is None


async def test_request_log_redacts_secrets() -> None:
    rec = Recorder(lambda _: json_response({}))
    log = RequestLog()
    client = ProviderHttpClient("t", {"default": RatePolicy(1000, 1)}, transport=rec.transport, log=log)
    await client.request("GET", "https://x.test/a", params={"api_key": "SECRET123", "q": "x"})
    entry = log.recent()[-1]
    assert "SECRET123" not in entry.url and "api_key=%2A%2A%2A" in entry.url
    assert rec.requests[0].url.params["api_key"] == "SECRET123"  # tetap dikirim ke provider


async def test_open_breaker_short_circuits() -> None:
    rec = Recorder(lambda _: json_response({}))
    client = _client(rec, [])
    for _ in range(5):
        client.breaker.record_failure()
    with pytest.raises(ProviderError) as ei:
        await client.request("GET", "https://x.test/a")
    assert ei.value.code is ErrorCode.PROVIDER_UNAVAILABLE
    assert rec.requests == []


def test_event_loop_policy_sanity() -> None:
    assert asyncio.get_event_loop_policy() is not None
