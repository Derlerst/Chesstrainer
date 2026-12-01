"""Dziennik nauki: jedna pozycja na każde ukończone zadanie (trening, linia debiutowa, końcówka)."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models import ActivityLog

MAX_ITEM_MS = 15 * 60 * 1000  # karta zostawiona otwarta na noc nie liczy się jako 8 godzin nauki


def log_activity(
    db: Session,
    user_id: uuid.UUID,
    area: str,
    ref: str | None,
    success: bool,
    duration_ms: int | None,
    difficulty: int | None = None,
) -> ActivityLog:
    row = ActivityLog(
        user_id=user_id,
        area=area,
        ref=ref,
        success=success,
        duration_ms=min(max(duration_ms or 0, 0), MAX_ITEM_MS),
        difficulty=difficulty,
    )
    db.add(row)
    return row
