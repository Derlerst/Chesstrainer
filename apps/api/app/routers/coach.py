import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.coach.errors import coach_errors, require_llm
from app.coach.llm import CoachLLM, get_llm
from app.coach.service import explain_move, make_diagnosis
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import current_user
from app.models import CoachReport, MoveExplanation, User
from app.routers.games import _owned_game

router = APIRouter(prefix="/api/coach", tags=["coach"])


def _explanation_out(exp: MoveExplanation) -> dict:
    return {"game_id": exp.game_id, "ply": exp.ply, "model": exp.model, "created_at": exp.created_at, **exp.content}


def _report_out(r: CoachReport) -> dict:
    return {"id": r.id, "model": r.model, "created_at": r.created_at, "content": r.content}


@router.get("/status")
def status(llm: CoachLLM | None = Depends(get_llm), user: User = Depends(current_user)):
    return {"configured": llm is not None, "model": get_settings().coach_model}


@router.get("/explain/{game_id}/{ply}")
def get_explanation(game_id: uuid.UUID, ply: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _owned_game(db, user, game_id)
    exp = db.get(MoveExplanation, (game_id, ply))
    return _explanation_out(exp) if exp else None


@router.post("/explain/{game_id}/{ply}")
def post_explanation(
    game_id: uuid.UUID,
    ply: int,
    refresh: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    llm: CoachLLM | None = Depends(get_llm),
):
    game = _owned_game(db, user, game_id)
    with coach_errors():
        exp = explain_move(db, require_llm(llm), game, ply, refresh=refresh)
    db.commit()
    return _explanation_out(exp)


@router.get("/diagnosis")
def get_diagnosis(db: Session = Depends(get_db), user: User = Depends(current_user)):
    r = db.scalar(
        select(CoachReport)
        .where(CoachReport.user_id == user.id, CoachReport.kind == "diagnosis")
        .order_by(CoachReport.created_at.desc())
        .limit(1)
    )
    return _report_out(r) if r else None


@router.post("/diagnosis")
def post_diagnosis(
    db: Session = Depends(get_db), user: User = Depends(current_user), llm: CoachLLM | None = Depends(get_llm)
):
    with coach_errors():
        r = make_diagnosis(db, require_llm(llm), user)
    db.commit()
    return _report_out(r)
