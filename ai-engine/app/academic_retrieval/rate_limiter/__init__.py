"""Token bucket + batas konkurensi per provider/kelas endpoint (docs/05 §3, NFR-09)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class RatePolicy:
    """Kebijakan konservatif di bawah batas resmi provider."""

    rate_per_s: float
    concurrency: int = 1
    burst: int = 1

    def __post_init__(self) -> None:
        if self.rate_per_s <= 0 or self.concurrency < 1 or self.burst < 1:
            raise ValueError("invalid rate policy")


class AsyncTokenBucket:
    def __init__(
        self, rate_per_s: float, burst: int = 1, clock: Clock = time.monotonic, sleep: Sleep = asyncio.sleep
    ):
        self._rate = rate_per_s
        self._capacity = float(burst)
        self._tokens = float(burst)
        self._clock = clock
        self._sleep = sleep
        self._last = clock()
        self._lock = asyncio.Lock()

    def _refill(self) -> None:
        now = self._clock()
        self._tokens = min(self._capacity, self._tokens + (now - self._last) * self._rate)
        self._last = now

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                self._refill()
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                await self._sleep((1.0 - self._tokens) / self._rate)


class RateLimiter:
    """Gabungan token bucket (laju) dan semaphore (konkurensi)."""

    def __init__(self, policy: RatePolicy, clock: Clock = time.monotonic, sleep: Sleep = asyncio.sleep):
        self.policy = policy
        self._bucket = AsyncTokenBucket(policy.rate_per_s, policy.burst, clock, sleep)
        self._sem = asyncio.Semaphore(policy.concurrency)

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        async with self._sem:
            await self._bucket.acquire()
            yield
