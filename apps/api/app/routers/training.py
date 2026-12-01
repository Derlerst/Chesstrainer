import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.coach.errors import coach_errors, require_llm
from app.coach.grounding import move_number_label
from app.coach.llm import CoachLLM, get_llm
from app.coach.service import attempt_feedback
from app.core.db import get_db
from app.core.deps import current_user
from app.engine.analyzer import EngineSession
from app.models import Game, TrainingAttempt, TrainingPosition, User
from app.services.activity import log_activity
from app.services.training import (
    apply_sm2,
    ensure_facts,
    error_type_for,
    evaluate_move,
    hint,
    next_position,
    quality_for,
    sync_user_positions,
    training_stats,
)

router = APIRouter(prefix="/api/training", tags=["training"])


class CheckIn(BaseModel):
    uci: str = Field(min_length=4, max_length=5)


class HintIn(BaseModel):
    level: int = Field(ge=1, le=2)


class CompleteIn(BaseModel):
    threats: str = Field(default="", max_length=2000)
    candidates: list[str] = Field(default_factory=list, max_length=6)
    chosen_uci: str | None = Field(default=None, max_length=5)
    plan: str = Field(default="", max_length=2000)
    evaluation: str = Field(default="", max_length=500)
    tries: int = Field(default=1, ge=1, le=50)
    hints_used: int = Field(default=0, ge=0, le=3)
    time_ms: int | None = Field(default=None, ge=0)
    gave_up: bool = False


def _owned_position(db: Session, user: User, pid: uuid.UUID) -> TrainingPosition:
    pos = db.get(TrainingPosition, pid)
    if pos is None or pos.user_id != user.id:
        raise HTTPException(404, "Nie ma takiej pozycji")
    return pos


def _position_out(db: Session, pos: TrainingPosition) -> dict:
    game = db.get(Game, pos.game_id)
    return {
        "id": pos.id,
        "fen": pos.fen,
        "color": pos.color,
        "phase": pos.phase,
        "move_label": move_number_label(pos.fen),
        "difficulty": pos.difficulty,
        "attempts": pos.attempts,
        "game": game
        and {
            "id": game.id,
            "played_at": game.played_at,
            "opponent": game.opponent_name,
            "opponent_rating": game.opponent_rating,
            "time_class": game.time_class,
            "opening": game.opening_name,
            "source": game.source.value,
        },
    }


def _solution_out(pos: TrainingPosition) -> dict:
    return {
        "solutions": pos.solutions,
        "themes": pos.themes,
        "played_san": pos.played_san,
        "played_uci": pos.played_uci,
        "played_win": pos.played_win,
        "best_win": pos.best_win,
        "refutation": pos.refutation,
        "classification": pos.classification,
        "ply": pos.ply,
        "facts": pos.facts,
    }


@router.get("/next")
def get_next(
    theme: str | None = None,
    phase: str | None = None,
    kind: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    sync_user_positions(db, user.id)
    db.commit()
    pos, meta = next_position(db, user, theme, phase, kind)
    return {"position": _position_out(db, pos) if pos else None, "queue": meta}


@router.get("/stats")
def get_stats(db: Session = Depends(get_db), user: User = Depends(current_user)):
    sync_user_positions(db, user.id)
    db.commit()
    return training_stats(db, user.id)


@router.post("/{pid}/check")
def check(pid: uuid.UUID, body: CheckIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    pos = _owned_position(db, user, pid)
    with EngineSession() as engine:
        try:
            res = evaluate_move(db, pos, body.uci, engine)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    db.commit()
    # Przy poprawnym ruchu nie zdradzamy reszty wariantu - pełne rozwiązanie dopiero po zakończeniu.
    return {k: res.get(k) for k in ("san", "correct", "loss", "win")} | {
        "reply": None if res["correct"] else res["reply"]
    }


@router.post("/{pid}/hint")
def get_hint(pid: uuid.UUID, body: HintIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    pos = _owned_position(db, user, pid)
    if body.level == 1 and not pos.facts:
        with EngineSession() as engine:
            ensure_facts(db, pos, engine)
        db.commit()
    return hint(pos, body.level)


@router.post("/{pid}/complete")
def complete(pid: uuid.UUID, body: CompleteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    pos = _owned_position(db, user, pid)
    with EngineSession() as engine:
        ensure_facts(db, pos, engine)
        try:
            candidates = [evaluate_move(db, pos, uci, engine) for uci in dict.fromkeys(body.candidates)]
            chosen = evaluate_move(db, pos, body.chosen_uci, engine) if body.chosen_uci else None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    solved = bool(chosen and chosen["correct"] and not body.gave_up)
    answers = {
        "threats": body.threats.strip(),
        "candidates": [c["uci"] for c in candidates],
        "candidates_eval": candidates,
        "chosen_eval": chosen,
        "plan": body.plan.strip(),
        "evaluation": body.evaluation.strip(),
    }
    quality = quality_for(solved, body.tries, body.hints_used)
    attempt = TrainingAttempt(
        user_id=user.id,
        position_id=pos.id,
        answers=answers,
        chosen_uci=body.chosen_uci,
        chosen_win=chosen["win"] if chosen else None,
        solved=solved,
        tries=body.tries,
        hints_used=body.hints_used,
        time_ms=body.time_ms,
        error_type=error_type_for(pos, chosen, solved, answers),
        quality=quality,
        difficulty=pos.difficulty,
    )
    now = datetime.now(UTC)
    apply_sm2(pos, quality, now)
    pos.attempts += 1
    pos.successes += int(solved)
    pos.last_attempt_at = now
    db.add(attempt)
    area = "positional" if "positional" in pos.themes else "tactics"
    log_activity(db, user.id, area, str(pos.id), solved, body.time_ms, pos.difficulty)
    db.commit()
    return {
        "attempt_id": attempt.id,
        "solved": solved,
        "quality": quality,
        "error_type": attempt.error_type,
        "candidates": candidates,
        "chosen": chosen,
        "next_review": pos.due_at,
        "solution": _solution_out(pos),
    }


@router.post("/attempts/{aid}/feedback")
def feedback(
    aid: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    llm: CoachLLM | None = Depends(get_llm),
):
    attempt = db.get(TrainingAttempt, aid)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(404, "Nie ma takiej próby")
    pos = db.get(TrainingPosition, attempt.position_id)
    assert pos is not None
    with coach_errors():
        fb = attempt_feedback(db, require_llm(llm), pos, attempt)
    db.commit()
    return fb


@router.get("/history")
def history(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(
        select(TrainingAttempt, TrainingPosition)
        .join(TrainingPosition, TrainingPosition.id == TrainingAttempt.position_id)
        .where(TrainingAttempt.user_id == user.id)
        .order_by(TrainingAttempt.created_at.desc())
        .limit(30)
    ).all()
    return [
        {
            "id": a.id,
            "created_at": a.created_at,
            "solved": a.solved,
            "tries": a.tries,
            "hints_used": a.hints_used,
            "time_ms": a.time_ms,
            "error_type": a.error_type,
            "themes": p.themes,
            "difficulty": a.difficulty,
            "position_id": p.id,
        }
        for a, p in rows
    ]
