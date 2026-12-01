"""Ugruntowanie odpowiedzi trenera: fakty wejściowe z silnika i kontrola ruchów w odpowiedzi.

Zasada: Claude może wymienić tylko ruch, który dostał w danych wejściowych. Każdy ruch zapisuje
w znacznikach [[SAN]]. Po odpowiedzi sprawdzamy wszystkie znaczniki oraz „gołe” ruchy figur poza
znacznikami. Odpowiedź z nieznanym ruchem jest odrzucana (jedna poprawka, potem błąd).
"""

from __future__ import annotations

import re

import chess

from app.engine.classify import pv_to_san

MARKED = re.compile(r"\[\[([^\[\]]{1,12})\]\]")
# Ruchy figur, roszady i bicia pionem zapisane poza znacznikami. Same pola („pion na e4”) są dozwolone.
BARE_MOVE = re.compile(
    r"(?<![\w\[])(?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?|[a-h]x[a-h][1-8]|O-O(?:-O)?)[+#]?(?![\w\]])"
)


def normalize_san(san: str) -> str:
    return san.strip().rstrip("+#!?")


def allowed_set(*lines: list[str] | None) -> set[str]:
    out: set[str] = set()
    for line in lines:
        for san in line or []:
            out.add(normalize_san(san))
    return out


def _strings(obj) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in _strings(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in _strings(v)]
    return []


def validate_moves(obj, allowed: set[str]) -> list[str]:
    """Zwraca listę ruchów spoza dozwolonego zbioru (pusta = odpowiedź poprawna)."""
    bad: list[str] = []
    for text in _strings(obj):
        for m in MARKED.findall(text):
            if normalize_san(m) not in allowed:
                bad.append(m)
        rest = MARKED.sub(" ", text)
        for m in BARE_MOVE.findall(rest):
            bad.append(m)
    return sorted(set(bad))


def san_line(fen: str, pv: list[str] | None, limit: int = 8) -> list[str]:
    return pv_to_san(fen, pv or [], limit)


def fen_after(fen: str, uci: str) -> str:
    board = chess.Board(fen)
    board.push_uci(uci)
    return board.fen()


def move_number_label(fen: str) -> str:
    board = chess.Board(fen)
    return f"{board.fullmove_number}{'.' if board.turn == chess.WHITE else '...'}"


def board_ascii(fen: str) -> str:
    """Diagram tekstowy: ułatwia modelowi orientację, ale nie zastępuje faktów z silnika."""
    return str(chess.Board(fen))


def threat_after_null(fen: str, engine_line: list[str]) -> list[str]:
    """SAN groźby przeciwnika (wariant silnika po „ruchu pustym”)."""
    board = chess.Board(fen)
    if board.is_check():
        return []
    board.push(chess.Move.null())
    return pv_to_san(board.fen(), engine_line, 4)


def null_move_fen(fen: str) -> str | None:
    board = chess.Board(fen)
    if board.is_check():
        return None
    board.push(chess.Move.null())
    return board.fen()
