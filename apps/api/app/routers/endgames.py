from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import current_user
from app.engine.analyzer import EngineSession
from app.models import User
from app.services.activity import log_activity
from app.services.endgames import course, engine_hint, exercise, play_move, record_result

router = APIRouter(prefix="/api/endgames", tags=["endgames"])


class MoveIn(BaseModel):
    fen: str = Field(max_length=100)
    uci: str = Field(min_length=4, max_length=5)
    moves_made: int = Field(default=0, ge=0, le=200)


class HintIn(BaseModel):
    fen: str = Field(max_length=100)


class ResultIn(BaseModel):
    success: bool
    moves: int = Field(ge=0, le=500)
    hints_used: int = Field(default=0, ge=0, le=100)
    time_ms: int | None = Field(default=None, ge=0)


@contextmanager
def _engine() -> Iterator[EngineSession]:
    session = EngineSession()
    try:
        session.__enter__()
    except (FileNotFoundError, PermissionError) as exc:
        raise HTTPException(503, "Stockfish jest niedostępny na serwerze (sprawdź STOCKFISH_PATH)") from exc
    try:
        yield session
    finally:
        session.__exit__(None, None, None)


def _exercise(key: str) -> dict:
    try:
        return exercise(key)
    except KeyError as exc:
        raise HTTPException(404, "Nie ma takiego ćwiczenia") from exc


@router.get("")
def get_course(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return course(db, user.id)


@router.get("/{key}")
def get_exercise(key: str, user: User = Depends(current_user)):
    ex = _exercise(key)
    # lekcja dopiero po próbie - nie zdradzamy rozwiązania przed samodzielnym myśleniem
    out = {k: ex[k] for k in ("key", "level", "title", "fen", "goal", "max_moves", "hint")}
    return {**out, "color": "white" if " w " in ex["fen"] else "black"}


@router.post("/{key}/move")
def move(key: str, body: MoveIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ex = _exercise(key)
    with _engine() as engine:
        try:
            res = play_move(db, ex, body.fen, body.uci, body.moves_made, engine)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    db.commit()
    if res["status"] != "continue":
        res["lesson"] = ex["lesson"]
    return res


@router.post("/{key}/hint")
def hint(key: str, body: HintIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _exercise(key)
    with _engine() as engine:
        san = engine_hint(db, body.fen, engine)
    db.commit()
    return {"move": san}


@router.post("/{key}/result")
def result(key: str, body: ResultIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ex = _exercise(key)
    p = record_result(db, user.id, key, body.success, body.moves, body.hints_used, body.time_ms)
    log_activity(db, user.id, "endgames", key, body.success and body.hints_used == 0, body.time_ms, ex["level"])
    db.commit()
    return {"attempts": p.attempts, "successes": p.successes, "best_moves": p.best_moves, "next_review": p.due_at}
