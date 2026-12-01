"""Lichess API (https://lichess.org/api).

- jedno zapytanie naraz; po HTTP 429 czekamy pełną minutę,
- eksport partii jako strumień NDJSON, wznawiany parametrem `since`.
"""

from __future__ import annotations

import json
from collections.abc import Iterator

from app.integrations.http import ApiError, PoliteClient

BASE = "https://lichess.org"


class LichessClient:
    def __init__(self, http: PoliteClient | None = None, token: str | None = None):
        self.http = http or PoliteClient("lichess.org", backoff_429=[60, 60, 120])
        self.token = token

    def _headers(self, accept: str = "application/json") -> dict:
        headers = {"Accept": accept}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def user(self, username: str) -> dict:
        r = self.http.get(f"{BASE}/api/user/{username}", headers=self._headers())
        if r.status_code == 404:
            raise ApiError(f"Nie znaleziono gracza Lichess „{username}”", 404)
        if r.status_code != 200:
            raise ApiError(f"Lichess: HTTP {r.status_code}", r.status_code)
        data = r.json()
        if data.get("disabled") or data.get("closed"):
            raise ApiError(f"Konto Lichess „{username}” jest zamknięte", 410)
        return data

    def export_games(self, username: str, since_ms: int | None = None) -> Iterator[dict]:
        params = {
            "pgnInJson": "true",
            "clocks": "true",
            "opening": "true",
            "evals": "true",
            "accuracy": "true",
            "sort": "dateAsc",
            "finished": "true",
        }
        if since_ms:
            params["since"] = str(since_ms)
        with self.http.stream_lines(
            f"{BASE}/api/games/user/{username}", params=params, headers=self._headers("application/x-ndjson")
        ) as lines:
            for line in lines:
                line = line.strip()
                if line:
                    yield json.loads(line)


LICHESS_PERF_TO_CLASS = {
    "ultraBullet": "ultrabullet",
    "bullet": "bullet",
    "blitz": "blitz",
    "rapid": "rapid",
    "classical": "classical",
    "correspondence": "daily",
}
