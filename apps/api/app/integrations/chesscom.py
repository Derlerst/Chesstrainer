"""Chess.com Published-Data API (https://www.chess.com/news/view/published-data-api).

- dane publiczne, bez klucza; zapytania szeregowo (równoległe mogą dostać 429),
- endpointy odświeżają się najwyżej raz na 24 h; korzystamy z ETag / Last-Modified (304),
- 404 = brak danych, 410 = dane nigdy nie będą dostępne.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.integrations.http import ApiError, PoliteClient

BASE = "https://api.chess.com/pub"


@dataclass
class MonthResult:
    status: int  # 200 / 304
    games: list[dict]
    etag: str | None
    last_modified: str | None


class ChessComClient:
    def __init__(self, http: PoliteClient | None = None):
        self.http = http or PoliteClient("api.chess.com", backoff_429=[30, 60, 120])

    def profile(self, username: str) -> dict:
        r = self.http.get(f"{BASE}/player/{username.lower()}")
        if r.status_code == 404:
            raise ApiError(f"Nie znaleziono gracza Chess.com „{username}”", 404)
        if r.status_code != 200:
            raise ApiError(f"Chess.com: HTTP {r.status_code}", r.status_code)
        return r.json()

    def stats(self, username: str) -> dict:
        r = self.http.get(f"{BASE}/player/{username.lower()}/stats")
        if r.status_code != 200:
            raise ApiError(f"Chess.com stats: HTTP {r.status_code}", r.status_code)
        return r.json()

    def archives(self, username: str) -> list[str]:
        r = self.http.get(f"{BASE}/player/{username.lower()}/games/archives")
        if r.status_code == 404:
            raise ApiError(f"Nie znaleziono gracza Chess.com „{username}”", 404)
        if r.status_code != 200:
            raise ApiError(f"Chess.com archives: HTTP {r.status_code}", r.status_code)
        return list(r.json().get("archives", []))

    def month(self, archive_url: str, etag: str | None = None, last_modified: str | None = None) -> MonthResult:
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        r = self.http.get(archive_url, headers=headers)
        if r.status_code == 304:
            return MonthResult(304, [], etag, last_modified)
        if r.status_code in (404, 410):
            return MonthResult(r.status_code, [], None, None)
        if r.status_code != 200:
            raise ApiError(f"Chess.com {archive_url}: HTTP {r.status_code}", r.status_code)
        return MonthResult(200, list(r.json().get("games", [])), r.headers.get("ETag"), r.headers.get("Last-Modified"))


def archive_month(url: str) -> str:
    """.../games/2024/05 -> 2024-05"""
    parts = url.rstrip("/").split("/")
    return f"{parts[-2]}-{parts[-1]}"


def game_external_id(game: dict) -> str:
    if game.get("uuid"):
        return str(game["uuid"])
    return str(game.get("url", "")).rstrip("/").rsplit("/", 1)[-1]
