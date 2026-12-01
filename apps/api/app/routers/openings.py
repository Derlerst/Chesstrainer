import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.content.openings import OPENINGS
from app.core.db import get_db
from app.core.deps import current_user
from app.models import RepertoireLine, User
from app.services.activity import log_activity
from app.services.progress import new_lines_per_day, new_lines_started_today
from app.services.repertoire import next_line, record_drill, repertoire_report, seed_repertoire

router = APIRouter(prefix="/api/openings", tags=["openings"])


class DrillResult(BaseModel):
    mistakes: int = Field(ge=0, le=100)
    mistake_ply: int | None = Field(default=None, ge=1, le=200)
    time_ms: int | None = Field(default=None, ge=0)


class LinePatch(BaseModel):
    enabled: bool


def _line_out(r: RepertoireLine) -> dict:
    now = datetime.now(UTC)
    return {
        "id": r.id,
        "opening_key": r.opening_key,
        "line_key": r.line_key,
        "color": r.color,
        "name": r.name,
        "kind": r.kind,
        "moves_san": r.moves_san,
        "moves_uci": r.moves_uci,
        "comment": r.comment,
        "enabled": r.enabled,
        "attempts": r.attempts,
        "successes": r.successes,
        "due_at": r.due_at,
        "due": r.due_at is None or r.due_at <= now,
        "is_new": r.due_at is None,
        "priority_reason": r.priority_reason,
    }


def _owned_line(db: Session, user: User, lid: uuid.UUID) -> RepertoireLine:
    r = db.get(RepertoireLine, lid)
    if r is None or r.user_id != user.id:
        raise HTTPException(404, "Nie ma takiej linii")
    return r


@router.get("")
def list_openings(db: Session = Depends(get_db), user: User = Depends(current_user)):
    seed_repertoire(db, user.id)
    db.commit()
    lines = db.scalars(select(RepertoireLine).where(RepertoireLine.user_id == user.id)).all()
    by_opening: dict[str, list] = {}
    for r in lines:
        by_opening.setdefault(r.opening_key, []).append(_line_out(r))
    out = []
    for op in OPENINGS:
        content = {k: v for k, v in op.items() if k != "lines"}
        order = [line["key"] for line in op["lines"]]
        rows = sorted(
            by_opening.get(op["key"], []), key=lambda x: order.index(x["line_key"]) if x["line_key"] in order else 99
        )
        out.append({**content, "lines": rows})
    return out


@router.get("/drill/next")
def drill_next(
    color: str | None = None,
    opening: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    seed_repertoire(db, user.id)
    db.commit()
    started, limit = new_lines_started_today(db, user), new_lines_per_day(db, user.id)
    line = next_line(db, user.id, color, opening, allow_new=started < limit)
    return {"line": _line_out(line) if line else None, "new_today": started, "new_limit": limit}


@router.post("/lines/{lid}/result")
def drill_result(lid: uuid.UUID, body: DrillResult, db: Session = Depends(get_db), user: User = Depends(current_user)):
    line = _owned_line(db, user, lid)
    quality = record_drill(line, body.mistakes, body.mistake_ply)
    log_activity(db, user.id, "openings", line.line_key, body.mistakes == 0, body.time_ms)
    db.commit()
    return {"quality": quality, "next_review": line.due_at}


@router.patch("/lines/{lid}")
def patch_line(lid: uuid.UUID, body: LinePatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    line = _owned_line(db, user, lid)
    line.enabled = body.enabled
    db.commit()
    return _line_out(line)


@router.get("/report")
def report(db: Session = Depends(get_db), user: User = Depends(current_user)):
    seed_repertoire(db, user.id)
    db.commit()
    return repertoire_report(db, user)
