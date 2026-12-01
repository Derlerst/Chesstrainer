"""Etap 4: postępy, powtarzające się błędy, plan tygodnia, plan 12-miesięczny, raporty tygodniowe."""

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.coach.errors import coach_errors, require_llm
from app.coach.llm import CoachLLM, get_llm
from app.coach.prompts import WEEKLY_SCHEMA
from app.coach.service import generate_grounded
from app.core.db import get_db
from app.core.deps import current_user
from app.models import CoachReport, User
from app.services.progress import (
    adaptive,
    build_plan,
    current_plan,
    history,
    make_weekly_report,
    plan_out,
    recurring_errors,
    roadmap,
    week_start,
)

router = APIRouter(prefix="/api/progress", tags=["progress"])


class PlanSettings(BaseModel):
    weekly_hours: float = Field(ge=1, le=40)


def _report_out(r: CoachReport) -> dict:
    return {
        "id": r.id,
        "week_start": r.facts.get("week_start"),
        "facts": r.facts,
        "content": r.content,
        "created_at": r.created_at,
    }


@router.get("/history")
def get_history(weeks: int = 26, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {"weeks": history(db, user, max(4, min(weeks, 104))), "adaptive": adaptive(db, user)}


@router.get("/recurring")
def get_recurring(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return recurring_errors(db, user)


@router.get("/plan")
def get_plan(db: Session = Depends(get_db), user: User = Depends(current_user)):
    plan = current_plan(db, user)
    db.commit()
    return plan_out(db, user, plan)


@router.post("/plan/rebuild")
def rebuild_plan(db: Session = Depends(get_db), user: User = Depends(current_user)):
    plan = build_plan(db, user)
    db.commit()
    return plan_out(db, user, plan)


@router.put("/plan/settings")
def plan_settings(body: PlanSettings, db: Session = Depends(get_db), user: User = Depends(current_user)):
    user.weekly_hours = body.weekly_hours
    plan = build_plan(db, user)
    db.commit()
    return plan_out(db, user, plan)


@router.get("/roadmap")
def get_roadmap(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return roadmap(db, user)


@router.get("/reports")
def list_reports(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(
        select(CoachReport)
        .where(CoachReport.user_id == user.id, CoachReport.kind == "weekly")
        .order_by(CoachReport.created_at.desc())
        .limit(26)
    ).all()
    return sorted((_report_out(r) for r in rows), key=lambda r: r["week_start"] or "", reverse=True)


@router.post("/reports")
def create_report(week: date | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Raport za wskazany tydzień (domyślnie bieżący, częściowy). Worker robi to sam w poniedziałek."""
    start = week - timedelta(days=week.weekday()) if week else week_start(user)
    r = make_weekly_report(db, user, start)
    db.commit()
    return _report_out(r)


@router.post("/reports/{rid}/coach")
def coach_comment(
    rid: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    llm: CoachLLM | None = Depends(get_llm),
):
    r = db.get(CoachReport, rid)
    if r is None or r.user_id != user.id or r.kind != "weekly":
        raise HTTPException(404, "Nie ma takiego raportu")
    task = (
        "Napisz komentarz trenera do tygodnia zawodnika na podstawie danych. Wymagająco i rzeczowo: co poszło gorzej, "
        "czego zabrakło w planie, na czym skupić się w przyszłym tygodniu. Nie chwal za samo granie. "
        "Nie podawaj żadnych ruchów ani wariantów - tu ich nie ma. Liczby bierz wyłącznie z danych."
    )
    facts = {**r.facts, "highlights": r.content.get("highlights", [])}
    with coach_errors():
        result = generate_grounded(require_llm(llm), task, facts, WEEKLY_SCHEMA, set())
    r.content = {**r.content, "coach": result.data, "coach_model": result.model}
    db.commit()
    return _report_out(r)
