"""Klient HTTP z wymaganym User-Agent, serializacją zapytań i obsługą HTTP 429."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager

import httpx

from app.core.config import get_settings


class ApiError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class RateLimited(ApiError):
    pass


_host_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _host_lock(host: str) -> threading.Lock:
    with _locks_guard:
        return _host_locks.setdefault(host, threading.Lock())


class PoliteClient:
    """Jedno zapytanie naraz na host (wymóg Lichess, zalecenie Chess.com)."""

    def __init__(
        self,
        host: str,
        backoff_429: Sequence[float],
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        settings = get_settings()
        self.host = host
        self.backoff_429 = list(backoff_429)
        self.sleep = sleep
        self.client = client or httpx.Client(
            timeout=httpx.Timeout(settings.http_timeout_s, connect=15.0),
            headers={"User-Agent": settings.http_user_agent, "Accept-Encoding": "gzip"},
            follow_redirects=True,
        )
        self.client.headers.setdefault("User-Agent", settings.http_user_agent)

    def _wait_for_retry(self, attempt: int, response: httpx.Response | None) -> bool:
        if attempt >= len(self.backoff_429):
            return False
        delay = self.backoff_429[attempt]
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after and retry_after.isdigit():
                delay = max(delay, float(retry_after))
        self.sleep(delay)
        return True

    def get(self, url: str, *, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
        attempt = 0
        network_failures = 0
        with _host_lock(self.host):
            while True:
                try:
                    response = self.client.get(url, params=params, headers=headers)
                except httpx.TransportError as exc:
                    network_failures += 1
                    if network_failures > 3:
                        raise ApiError(f"Błąd sieci: {exc}") from exc
                    self.sleep(2**network_failures)
                    continue
                if response.status_code == 429:
                    if self._wait_for_retry(attempt, response):
                        attempt += 1
                        continue
                    raise RateLimited("Przekroczony limit zapytań (HTTP 429)", 429)
                return response

    @contextmanager
    def stream_lines(
        self, url: str, *, params: dict | None = None, headers: dict | None = None
    ) -> Iterator[Iterator[str]]:
        attempt = 0
        with _host_lock(self.host):
            while True:
                with self.client.stream("GET", url, params=params, headers=headers) as response:
                    if response.status_code == 429:
                        response.read()
                        if self._wait_for_retry(attempt, response):
                            attempt += 1
                            continue
                        raise RateLimited("Przekroczony limit zapytań (HTTP 429)", 429)
                    if response.status_code >= 400:
                        response.read()
                        raise ApiError(f"HTTP {response.status_code}: {response.text[:200]}", response.status_code)
                    yield response.iter_lines()
                    return
