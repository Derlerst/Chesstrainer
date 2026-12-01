"""Czyste funkcje oceny ruchów: win%, klasyfikacja, fazy gry, tagi. Bez silnika i bazy - łatwe do testów."""

from __future__ import annotations

import math
from dataclasses import dataclass

import chess

CLASS_ORDER = ["best", "excellent", "good", "inaccuracy", "mistake", "blunder"]

# Progi straty win% (z perspektywy grającego). Wartości startowe, do kalibracji na partiach użytkownika.
THRESHOLDS = {"excellent": 2.0, "good": 5.0, "inaccuracy": 10.0, "mistake": 20.0}

PIECE_VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def win_percent_white(cp: int | None, mate: int | None) -> float:
    """Szansa wygranej białych 0-100. Krzywa logistyczna stosowana przez Lichess."""
    if mate is not None:
        return 100.0 if mate > 0 else 0.0
    if cp is None:
        return 50.0
    cp = max(-1000, min(1000, cp))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def for_color(white_win: float, color: str) -> float:
    return white_win if color == "white" else 100.0 - white_win


def move_accuracy(win_loss: float) -> float:
    """Dokładność pojedynczego ruchu 0-100 (formuła Lichess oparta na stracie win%)."""
    value = 103.1668 * math.exp(-0.04354 * max(0.0, win_loss)) - 3.1669
    return max(0.0, min(100.0, value))


def base_classification(win_loss: float, is_best: bool) -> str:
    if is_best or win_loss <= 0.0:
        return "best"
    if win_loss <= THRESHOLDS["excellent"]:
        return "excellent"
    if win_loss <= THRESHOLDS["good"]:
        return "good"
    if win_loss <= THRESHOLDS["inaccuracy"]:
        return "inaccuracy"
    if win_loss <= THRESHOLDS["mistake"]:
        return "mistake"
    return "blunder"


def downgrade(cls: str) -> str:
    """Obniża wagę błędu o jeden poziom (np. blunder -> mistake). Nie dotyczy dobrych ruchów."""
    idx = CLASS_ORDER.index(cls)
    if idx <= CLASS_ORDER.index("good"):
        return cls
    return CLASS_ORDER[idx - 1]


@dataclass
class MoveContext:
    color: str
    win_before: float  # perspektywa grającego
    win_after: float
    is_best: bool
    mover_mate_before: int | None = None  # >0: grający miał mata w N przed ruchem
    mate_against_after: int | None = None  # >0: przeciwnik ma mata w N po ruchu
    mover_mate_after: int | None = None
    second_line_gap: float | None = None  # różnica win% między 1. a 2. linią MultiPV
    new_hanging_piece: bool = False
    clock_fraction: float | None = None  # pozostały czas / czas bazowy


def classify_move(ctx: MoveContext) -> tuple[str, list[str], float]:
    """Zwraca (klasa, tagi, strata win%). Kontekst zmienia ocenę, nie tylko liczba."""
    loss = max(0.0, ctx.win_before - ctx.win_after)
    cls = base_classification(loss, ctx.is_best)
    tags: list[str] = []

    if ctx.mover_mate_before is not None and ctx.mover_mate_before > 0 and not ctx.is_best:
        if ctx.mover_mate_after is None or ctx.mover_mate_after <= 0:
            tags.append("missed_mate")
            if ctx.win_after < 70:
                cls = "blunder"
    if ctx.mate_against_after is not None and ctx.mate_against_after > 0:
        if ctx.mover_mate_before is None or ctx.mover_mate_before <= 0:
            if ctx.win_before > 10:  # mat już wisiał wcześniej - nie podwajamy winy
                tags.append("allowed_mate")
                cls = "blunder"

    # Pozycja rozstrzygnięta przed i po ruchu: kara mniejsza (np. +12 -> +8 to nie blunder w praktyce).
    decided = (ctx.win_before > 95 and ctx.win_after > 95) or (ctx.win_before < 5 and ctx.win_after < 5)
    if decided and "missed_mate" not in tags:
        cls = downgrade(cls)

    if ctx.win_before >= 80 and ctx.win_after <= 60:
        tags.append("missed_win")

    if ctx.second_line_gap is not None and ctx.second_line_gap > 20 and not ctx.is_best:
        tags.append("hard_to_find")

    if ctx.new_hanging_piece and CLASS_ORDER.index(cls) >= CLASS_ORDER.index("mistake"):
        tags.append("hanging_piece")

    if ctx.clock_fraction is not None and ctx.clock_fraction < 0.10:
        tags.append("time_trouble")

    return cls, tags, loss


# ---------------------------------------------------------------- fazy gry


def non_pawn_material(board: chess.Board) -> int:
    total = 0
    for piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        total += PIECE_VALUE[piece_type] * (
            len(board.pieces(piece_type, chess.WHITE)) + len(board.pieces(piece_type, chess.BLACK))
        )
    return total


def detect_phases(fens: list[str]) -> list[str]:
    """Faza dla każdej pozycji przed ruchem. Fazy są monotoniczne: debiut -> gra środkowa -> końcówka.

    Start: 62 pkt materiału figur (bez pionów i królów).
    Końcówka: <= 26 pkt (np. W+G vs W+S) lub brak hetmanów i <= 32 pkt.
    Debiut: pierwsze 24 półruchy, o ile nie zniknęło więcej niż ~12 pkt materiału.
    """
    phases: list[str] = []
    current = "opening"
    for ply, fen in enumerate(fens):
        board = chess.Board(fen)
        npm = non_pawn_material(board)
        queens = len(board.pieces(chess.QUEEN, chess.WHITE)) + len(board.pieces(chess.QUEEN, chess.BLACK))
        if current != "endgame" and (npm <= 26 or (queens == 0 and npm <= 32)):
            current = "endgame"
        elif current == "opening" and (ply >= 24 or npm < 50):
            current = "middlegame"
        phases.append(current)
    return phases


# ---------------------------------------------------------------- wiszące figury


def hanging_pieces(board: chess.Board, color: chess.Color) -> set[chess.Square]:
    """Figury (bez pionów i króla) koloru `color` atakowane i niebronione lub atakowane przez tańszą figurę."""
    result: set[chess.Square] = set()
    for square, piece in board.piece_map().items():
        if piece.color != color or piece.piece_type in (chess.PAWN, chess.KING):
            continue
        attackers = board.attackers(not color, square)
        if not attackers:
            continue
        defenders = board.attackers(color, square)
        cheapest = min(PIECE_VALUE[board.piece_type_at(a)] or 0 for a in attackers)  # type: ignore[index]
        if not defenders or cheapest < PIECE_VALUE[piece.piece_type]:
            result.add(square)
    return result


def creates_hanging_piece(fen_before: str, uci: str) -> bool:
    board = chess.Board(fen_before)
    color = board.turn
    before = hanging_pieces(board, color)
    move = chess.Move.from_uci(uci)
    moved_to = move.to_square
    board.push(move)
    after = hanging_pieces(board, color)
    # nowa wisząca figura albo właśnie przestawiona figura stoi pod biciem
    return bool(after - before) or moved_to in after


def pv_to_san(fen: str, pv: list[str], limit: int = 10) -> list[str]:
    """Zamiana wariantu UCI na SAN z walidacją legalności każdego ruchu."""
    board = chess.Board(fen)
    out: list[str] = []
    for uci in pv[:limit]:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            break
        if not board.is_legal(move):
            break
        out.append(board.san(move))
        board.push(move)
    return out


def fen_key(fen: str) -> str:
    """FEN bez liczników półruchów i ruchów - klucz cache ewaluacji."""
    return " ".join(fen.split(" ")[:4])
