"""Rozpoznawanie motywów taktycznych w najlepszym ruchu. Czyste funkcje na python-chess, bez silnika.

Heurystyki są celowo zachowawcze: lepiej nie nadać tematu niż nadać fałszywy. Motywy służą do
kategoryzacji zadań i jako fakt dla trenera (np. „najlepszy ruch daje widełki”), nigdy jako ocena pozycji.
"""

from __future__ import annotations

import chess

from app.engine.classify import PIECE_VALUE, hanging_pieces

THEMES = [
    "mate",  # maty
    "fork",  # widełki / podwójny atak figurą
    "pin",  # związanie
    "discovered_attack",  # atak z odsłony
    "double_attack",  # podwójny atak (dwa cele, różne figury)
    "sacrifice",  # ofiara
    "hanging_piece",  # bicie wiszącej figury
    "defense",  # obrona przed groźbą
    "endgame",  # taktyka / technika w końcówce
    "positional",  # brak motywu taktycznego - decyzja strategiczna
]


def _valuable_targets(board: chess.Board, attacker_sq: chess.Square, color: chess.Color) -> set[chess.Square]:
    """Cele atakowane z pola: król, albo figura cenniejsza od atakującej lub niebroniona (bez pionów)."""
    piece = board.piece_at(attacker_sq)
    if piece is None:
        return set()
    own_value = PIECE_VALUE[piece.piece_type] or 100
    out: set[chess.Square] = set()
    for sq in board.attacks(attacker_sq):
        target = board.piece_at(sq)
        if target is None or target.color == color or target.piece_type == chess.PAWN:
            continue
        if target.piece_type == chess.KING:
            out.add(sq)
        elif PIECE_VALUE[target.piece_type] > own_value or not board.attackers(not color, sq):
            out.add(sq)
    return out


def _en_prise(board: chess.Board, sq: chess.Square, color: chess.Color) -> bool:
    """Figura na `sq` może zostać zbita ze stratą (król nie bije bronionej figury)."""
    piece = board.piece_at(sq)
    defenders = board.attackers(color, sq)
    attackers = [a for a in board.attackers(not color, sq) if board.piece_type_at(a) != chess.KING or not defenders]
    if piece is None or not attackers:
        return False
    if not defenders:
        return True
    return min(PIECE_VALUE[board.piece_type_at(a)] or 0 for a in attackers) < PIECE_VALUE[piece.piece_type]  # type: ignore[index]


def detect_motifs(fen: str, best_line: list[str], mover_mates: bool, phase: str, played_tags: list[str]) -> list[str]:
    """Motywy najlepszego ruchu (best_line[0], UCI) w pozycji `fen`."""
    if not best_line:
        return []
    board = chess.Board(fen)
    color = board.turn
    move = chess.Move.from_uci(best_line[0])
    if not board.is_legal(move):
        return []
    themes: list[str] = []
    is_capture = board.is_capture(move)
    captured_hanging = is_capture and move.to_square in hanging_pieces(board, not color)
    enemy_pinned_before = {
        sq for sq, p in board.piece_map().items() if p.color != color and board.is_pinned(not color, sq)
    }
    # cele atakowane przed ruchem przez pozostałe figury (do wykrycia odsłony)
    before_attacks = {
        sq: _valuable_targets(board, sq, color)
        for sq, p in board.piece_map().items()
        if p.color == color and sq != move.from_square
    }
    moved_piece = board.piece_at(move.from_square)
    gives_check = board.gives_check(move)
    board.push(move)

    if mover_mates:
        themes.append("mate")

    targets = _valuable_targets(board, move.to_square, color)
    if len(targets) >= 2 and move.to_square not in hanging_pieces(board, color):
        themes.append("fork")

    for sq, p in board.piece_map().items():
        if p.color == color or sq in enemy_pinned_before or not board.is_pinned(not color, sq):
            continue
        if move.to_square in board.pin(not color, sq):  # związanie (do króla) powstałe tym ruchem
            themes.append("pin")
            break

    discovered = any(
        _valuable_targets(board, sq, color) - before_attacks.get(sq, set())
        for sq, p in board.piece_map().items()
        if p.color == color and sq != move.to_square
    )
    if discovered:
        themes.append("discovered_attack")
        if targets and "fork" not in themes:
            themes.append("double_attack")

    if (
        moved_piece is not None
        and moved_piece.piece_type not in (chess.PAWN, chess.KING)
        and not board.is_checkmate()
        and _en_prise(board, move.to_square, color)
        and not captured_hanging
    ):
        captured = 0
        if is_capture:
            board.pop()
            cap = board.piece_at(move.to_square)
            captured = PIECE_VALUE[cap.piece_type] if cap else 1
            board.push(move)
        if captured < PIECE_VALUE[moved_piece.piece_type]:
            themes.append("sacrifice")

    if captured_hanging and "sacrifice" not in themes:
        themes.append("hanging_piece")

    tactical = bool(themes) or gives_check or is_capture
    if not tactical and ("hanging_piece" in played_tags or "allowed_mate" in played_tags):
        themes.append("defense")
    if phase == "endgame":
        themes.append("endgame")
    if not themes or themes == ["endgame"] and not tactical:
        themes.append("positional")
    # zachowaj kolejność THEMES, bez duplikatów
    return [t for t in THEMES if t in themes]


def piece_name_pl(piece_type: int) -> str:
    return {
        chess.PAWN: "pion",
        chess.KNIGHT: "skoczek",
        chess.BISHOP: "goniec",
        chess.ROOK: "wieża",
        chess.QUEEN: "hetman",
        chess.KING: "król",
    }[piece_type]


def tactical_inventory(fen: str) -> dict:
    """Szachy, bicia i wiszące figury w pozycji - fakty z reguł gry, bez oceny silnika."""
    board = chess.Board(fen)
    color = board.turn
    checks, captures = [], []
    for m in board.legal_moves:
        san = board.san(m)
        if board.gives_check(m):
            checks.append(san)
        if board.is_capture(m):
            captures.append(san)
    return {
        "in_check": board.is_check(),
        "checks": checks,
        "captures": captures,
        "my_hanging": [chess.square_name(s) for s in sorted(hanging_pieces(board, color))],
        "their_hanging": [chess.square_name(s) for s in sorted(hanging_pieces(board, not color))],
    }
