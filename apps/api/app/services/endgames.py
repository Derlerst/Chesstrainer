"""Kurs końcówek: rozgrywanie pozycji przeciw Stockfishowi z kontrolą celu po każdym ruchu."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import chess
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.content.endgames import EXERCISES, LEVELS
from app.engine.analyzer import EngineSession
from app.engine.classify import for_color, pv_to_san
from app.models import EndgameProgress
from app.services.training import apply_sm2

BY_KEY = {e["key"]: e for e in EXERCISES}

WIN_KEEP = 65.0  # cel wygrany: poniżej tej szansy wygranej uznajemy, że wygrana uciekła
DRAW_KEEP = 15.0  # cel remisowy: poniżej - pozycja przegrana
PROMOTED_SAFE = 90.0


def exercise(key: str) -> dict:
    ex = BY_KEY.get(key)
    if ex is None:
        raise KeyError(key)
    return ex


def _color(ex: dict) -> str:
    return "white" if chess.Board(ex["fen"]).turn == chess.WHITE else "black"


def _draw_by_rule(board: chess.Board) -> bool:
    return board.is_stalemate() or board.is_insufficient_material() or board.is_fifty_moves()


def play_move(db: Session, ex: dict, fen: str, uci: str, moves_made: int, engine: EngineSession) -> dict:
    """Ruch użytkownika + odpowiedź silnika. moves_made = liczba ruchów użytkownika przed tym ruchem."""
    me = _color(ex)
    board = chess.Board(fen)
    if (board.turn == chess.WHITE) != (me == "white"):
        raise ValueError("Teraz nie jest Twój ruch")
    try:
        move = chess.Move.from_uci(uci)
    except ValueError as exc:
        raise ValueError("Nieprawidłowy zapis ruchu") from exc
    if not board.is_legal(move):
        raise ValueError("Ruch nielegalny")
    s = engine.settings
    nodes = s.training_nodes
    before = board.fen()
    user_san = board.san(move)
    board.push(move)
    n = moves_made + 1
    goal = ex["goal"]
    out: dict = {"user_san": user_san, "moves_made": n, "reply": None, "fen": board.fen()}

    def finish(status: str, message: str, best_from: str | None = None) -> dict:
        out.update(status=status, message=message, fen=board.fen())
        if best_from is not None:
            line = engine.analyse(db, best_from, nodes, 1)[0]
            out["best_was"] = pv_to_san(best_from, line.pv[:1])[0] if line.pv else None
        return out

    if board.is_checkmate():
        return finish("success", "Mat. Cel osiągnięty.")
    if _draw_by_rule(board):
        if goal == "draw":
            return finish("success", "Remis z przepisów. Obrona się udała.")
        return finish("fail", "Pat albo remis z przepisów - wygrana uciekła.", before)

    line = engine.analyse(db, board.fen(), nodes, 1)[0]
    win = for_color(line.win_white, me)
    out["win"] = round(win, 1)
    if goal in ("mate", "promote"):
        if move.promotion and goal == "promote" and win >= PROMOTED_SAFE:
            return finish("success", "Pion przeszedł, a pozycja jest wygrana.")
        if win < WIN_KEEP:
            return finish("fail", "Po tym ruchu wygranej już nie ma (według Stockfisha).", before)
    elif win < DRAW_KEEP:
        return finish("fail", "Po tym ruchu pozycja jest przegrana (według Stockfisha).", before)

    if not line.pv:
        return finish("fail", "Brak odpowiedzi silnika.")
    reply = chess.Move.from_uci(line.pv[0])
    out["reply"] = {"uci": reply.uci(), "san": board.san(reply)}
    board.push(reply)
    if board.is_checkmate():
        return finish("fail", "Dostałeś mata.")
    if _draw_by_rule(board):
        return finish("success" if goal == "draw" else "fail", "Remis z przepisów.")
    if n >= ex["max_moves"]:
        if goal == "draw":
            return finish("success", f"Utrzymałeś pozycję przez {n} ruchów.")
        return finish("fail", f"Limit {ex['max_moves']} ruchów minął. Spróbuj krótszej drogi.")
    out.update(status="continue", message="", fen=board.fen())
    return out


def engine_hint(db: Session, fen: str, engine: EngineSession) -> str | None:
    line = engine.analyse(db, fen, engine.settings.training_nodes, 1)[0]
    return pv_to_san(fen, line.pv[:1])[0] if line.pv else None


def record_result(
    db: Session, user_id: uuid.UUID, key: str, success: bool, moves: int, hints: int, time_ms: int | None
) -> EndgameProgress:
    exercise(key)
    prog = db.get(EndgameProgress, (user_id, key))
    if prog is None:
        prog = EndgameProgress(
            user_id=user_id, exercise_key=key, attempts=0, successes=0, hints_used=0, total_time_ms=0
        )
        prog.ease, prog.interval_days, prog.repetitions = 2.5, 0, 0
        db.add(prog)
    now = datetime.now(UTC)
    quality = 1 if not success else 5 if hints == 0 else 3
    apply_sm2(prog, quality, now)
    prog.attempts += 1
    prog.successes += int(success)
    prog.hints_used += hints
    prog.total_time_ms += time_ms or 0
    if success and (prog.best_moves is None or moves < prog.best_moves):
        prog.best_moves = moves
    prog.last_attempt_at = now
    db.flush()
    return prog


def course(db: Session, user_id: uuid.UUID) -> dict:
    progress = {
        p.exercise_key: p for p in db.scalars(select(EndgameProgress).where(EndgameProgress.user_id == user_id))
    }
    now = datetime.now(UTC)
    levels = []
    for lv in LEVELS:
        items = []
        for ex in (e for e in EXERCISES if e["level"] == lv["level"]):
            p = progress.get(ex["key"])
            items.append(
                {
                    "key": ex["key"],
                    "title": ex["title"],
                    "fen": ex["fen"],
                    "goal": ex["goal"],
                    "max_moves": ex["max_moves"],
                    "color": _color(ex),
                    "attempts": p.attempts if p else 0,
                    "successes": p.successes if p else 0,
                    "best_moves": p.best_moves if p else None,
                    "due": bool(p and p.due_at and p.due_at <= now),
                }
            )
        done = sum(1 for i in items if i["successes"] > 0)
        levels.append({**lv, "exercises": items, "done": done, "total": len(items)})
    return {"levels": levels}
