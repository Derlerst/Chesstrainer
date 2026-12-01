"""Wspólna kolejka powtórek na dziś: pozycje z partii, linie debiutowe, końcówki."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import current_user
from app.models import EndgameProgress, RepertoireLine, TrainingPosition, User

router = APIRouter(prefix="/api/review", tags=["review"])


@router.get("/today")
def today(db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = datetime.now(UTC)

    def count(q) -> int:
        return db.scalar(select(func.count()).select_from(q.subquery())) or 0

    training = count(
        select(TrainingPosition.id).where(TrainingPosition.user_id == user.id, TrainingPosition.due_at <= now)
    )
    openings = count(
        select(RepertoireLine.id).where(
            RepertoireLine.user_id == user.id, RepertoireLine.enabled.is_(True), RepertoireLine.due_at <= now
        )
    )
    flagged = count(
        select(RepertoireLine.id).where(
            RepertoireLine.user_id == user.id,
            RepertoireLine.priority_reason.is_not(None),
            RepertoireLine.due_at <= now,
        )
    )
    endgames = count(
        select(EndgameProgress.exercise_key).where(EndgameProgress.user_id == user.id, EndgameProgress.due_at <= now)
    )
    return {
        "training": training,
        "openings": openings,
        "openings_from_games": flagged,
        "endgames": endgames,
        "total": training + openings + endgames,
    }
