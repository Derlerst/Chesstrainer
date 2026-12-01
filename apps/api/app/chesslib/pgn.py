"""Parsowanie i normalizacja PGN (python-chess)."""

from __future__ import annotations

import hashlib
import io
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime

import chess
import chess.pgn

SUPPORTED_VARIANTS = {"", "standard", "from position", "fromposition"}


@dataclass
class ParsedMove:
    ply: int
    san: str
    uci: str
    fen_before: str
    clock_ms: int | None = None
    time_spent_ms: int | None = None


@dataclass
class ParsedGame:
    headers: dict[str, str]
    moves: list[ParsedMove]
    initial_fen: str | None  # None = pozycja standardowa
    result: str
    pgn: str
    moves_hash: str
    played_at: datetime | None
    time_control: str | None
    time_class: str | None
    white_name: str | None
    black_name: str | None
    white_rating: int | None
    black_rating: int | None
    eco: str | None
    opening_name: str | None
    termination: str | None
    warnings: list[str] = field(default_factory=list)

    @property
    def ply_count(self) -> int:
        return len(self.moves)

    def user_color(self, usernames: set[str]) -> str | None:
        names = {u.lower() for u in usernames}
        if self.white_name and self.white_name.lower() in names:
            return "white"
        if self.black_name and self.black_name.lower() in names:
            return "black"
        return None


class PgnError(ValueError):
    pass


def compute_moves_hash(initial_fen: str | None, ucis: list[str]) -> str:
    start = initial_fen or chess.STARTING_FEN
    return hashlib.sha256((start + "|" + " ".join(ucis)).encode()).hexdigest()


def classify_time_control(tc: str | None) -> str | None:
    """Klasyfikacja tempa wg szacowanego czasu partii: baza + 40 x przyrost (jak Lichess)."""
    if not tc or tc in {"-", "?"}:
        return "daily" if tc == "-" else None
    if "/" in tc:  # np. "1/86400" = daily na Chess.com
        return "daily"
    m = re.fullmatch(r"(\d+)(?:\+(\d+))?", tc)
    if not m:
        return None
    base, inc = int(m.group(1)), int(m.group(2) or 0)
    est = base + 40 * inc
    if est < 30:
        return "ultrabullet"
    if est < 180:
        return "bullet"
    if est < 480:
        return "blitz"
    if est < 1500:
        return "rapid"
    return "classical"


def _increment_ms(tc: str | None) -> int:
    if not tc:
        return 0
    m = re.fullmatch(r"\d+\+(\d+)", tc)
    return int(m.group(1)) * 1000 if m else 0


def _int_or_none(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _parse_date(headers: dict[str, str]) -> datetime | None:
    date = headers.get("UTCDate") or headers.get("Date")
    time = headers.get("UTCTime") or headers.get("StartTime") or "00:00:00"
    if not date or "?" in date:
        return None
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y.%m.%d"):
        try:
            value = f"{date} {time}" if "%H" in fmt else date
            return datetime.strptime(value, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def _clean(value: str | None) -> str | None:
    if value is None or value in {"?", "", "-"}:
        return None
    return value


def from_python_chess(game: chess.pgn.Game) -> ParsedGame:
    if game.errors:
        raise PgnError(f"Błąd w zapisie ruchów: {game.errors[0]}")
    headers = dict(game.headers)
    variant = headers.get("Variant", "").strip().lower()
    if variant not in SUPPORTED_VARIANTS:
        raise PgnError(f"Nieobsługiwany wariant: {headers.get('Variant')}")

    board = game.board()
    if board.chess960:
        raise PgnError("Chess960 nie jest obsługiwane")
    initial_fen = None if board.fen() == chess.STARTING_FEN else board.fen()
    tc = _clean(headers.get("TimeControl"))
    inc = _increment_ms(tc)

    moves: list[ParsedMove] = []
    last_clock: dict[bool, int | None] = {chess.WHITE: None, chess.BLACK: None}
    ply = 0
    for node in game.mainline():
        ply += 1
        move = node.move
        if not board.is_legal(move):
            raise PgnError(f"Nielegalny ruch w półruchu {ply}: {move.uci()}")
        color = board.turn
        clock = node.clock()
        clock_ms = int(round(clock * 1000)) if clock is not None else None
        spent = None
        if clock_ms is not None and last_clock[color] is not None:
            spent = max(0, last_clock[color] - clock_ms + inc)
        last_clock[color] = clock_ms
        moves.append(
            ParsedMove(
                ply=ply,
                san=board.san(move),
                uci=move.uci(),
                fen_before=board.fen(),
                clock_ms=clock_ms,
                time_spent_ms=spent,
            )
        )
        board.push(move)

    if not moves:
        raise PgnError("Partia nie zawiera ruchów")

    result = headers.get("Result", "*")
    exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=True)
    pgn_text = game.accept(exporter)

    opening = _clean(headers.get("Opening"))
    eco_url = headers.get("ECOUrl")
    if not opening and eco_url:
        # Chess.com: https://www.chess.com/openings/Italian-Game-Two-Knights-Defense
        opening = eco_url.rstrip("/").rsplit("/", 1)[-1].replace("-", " ")[:200]

    return ParsedGame(
        headers=headers,
        moves=moves,
        initial_fen=initial_fen,
        result=result,
        pgn=pgn_text,
        moves_hash=compute_moves_hash(initial_fen, [m.uci for m in moves]),
        played_at=_parse_date(headers),
        time_control=tc,
        time_class=classify_time_control(tc),
        white_name=_clean(headers.get("White")),
        black_name=_clean(headers.get("Black")),
        white_rating=_int_or_none(headers.get("WhiteElo")),
        black_rating=_int_or_none(headers.get("BlackElo")),
        eco=_clean(headers.get("ECO")),
        opening_name=opening,
        termination=_clean(headers.get("Termination")),
    )


def parse_one(pgn_text: str) -> ParsedGame:
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    if game is None:
        raise PgnError("Pusty PGN")
    return from_python_chess(game)


def iter_pgn(text: str) -> Iterator[tuple[int, ParsedGame | None, str | None]]:
    """Zwraca (numer partii od 1, partia | None, błąd | None) dla każdej partii w tekście.

    Uszkodzona partia nie przerywa całego pliku.
    """
    stream = io.StringIO(text)
    index = 0
    while True:
        try:
            game = chess.pgn.read_game(stream)
        except Exception as exc:  # pragma: no cover - python-chess zwykle nie rzuca
            index += 1
            yield index, None, f"Nie można odczytać partii: {exc}"
            continue
        if game is None:
            break
        index += 1
        if not game.headers.get("White") and not any(True for _ in game.mainline_moves()) and not game.errors:
            # pusty fragment (np. śmieci między partiami)
            index -= 1
            continue
        try:
            yield index, from_python_chess(game), None
        except PgnError as exc:
            yield index, None, str(exc)


def user_result(result: str, color: str | None) -> str | None:
    if color is None:
        return None
    if result == "1/2-1/2":
        return "draw"
    if result == "1-0":
        return "win" if color == "white" else "loss"
    if result == "0-1":
        return "win" if color == "black" else "loss"
    return None
