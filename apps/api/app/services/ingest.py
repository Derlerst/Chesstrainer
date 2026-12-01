"""Zapis partii do bazy z deduplikacją i kolejkowaniem analizy."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.chesslib.pgn import ParsedGame, user_result
from app.models import AnalysisJob, Game, GameMove, GameSource, JobStatus

IngestOutcome = Literal["inserted", "duplicate"]


def analysis_priority(played_at: datetime | None, boost: bool = False) -> int:
    """Mniejsza liczba = wcześniej. Najnowsze partie analizujemy najpierw."""
    if boost:
        return 0
    if played_at is None:
        return 900
    days = max(0, (datetime.now(UTC) - played_at).days)
    return 10 + min(days, 880)


def enqueue_analysis(db: Session, game_id: uuid.UUID, priority: int) -> AnalysisJob:
    existing = db.scalar(
        select(AnalysisJob).where(
            AnalysisJob.game_id == game_id, AnalysisJob.status.in_([JobStatus.queued, JobStatus.running])
        )
    )
    if existing:
        if priority < existing.priority:
            existing.priority = priority
        return existing
    job = AnalysisJob(game_id=game_id, priority=priority)
    db.add(job)
    return job


def ingest_game(
    db: Session,
    *,
    user_id: uuid.UUID,
    parsed: ParsedGame,
    source: GameSource,
    usernames: set[str],
    external_id: str | None = None,
    account_id: uuid.UUID | None = None,
    import_batch_id: uuid.UUID | None = None,
    url: str | None = None,
    rated: bool | None = None,
    time_class: str | None = None,
    platform_accuracy: dict | None = None,
    raw: dict | None = None,
    enqueue: bool = True,
) -> tuple[IngestOutcome, uuid.UUID]:
    conditions = [(Game.user_id == user_id) & (Game.moves_hash == parsed.moves_hash)]
    if external_id:
        conditions.append((Game.source == source) & (Game.external_id == external_id))
    existing = db.scalar(select(Game.id).where(or_(*conditions)).limit(1))
    if existing:
        return "duplicate", existing

    color = parsed.user_color(usernames)
    game = Game(
        user_id=user_id,
        account_id=account_id,
        import_batch_id=import_batch_id,
        source=source,
        external_id=external_id,
        url=_game_url(url, parsed),
        played_at=parsed.played_at,
        time_class=time_class or parsed.time_class,
        time_control=parsed.time_control,
        rated=rated if rated is not None else _rated_from_headers(parsed),
        user_color=color,
        white_name=parsed.white_name,
        black_name=parsed.black_name,
        white_rating=parsed.white_rating,
        black_rating=parsed.black_rating,
        result=parsed.result,
        user_result=user_result(parsed.result, color),
        termination=parsed.termination,
        eco=parsed.eco,
        opening_name=parsed.opening_name,
        initial_fen=parsed.initial_fen,
        ply_count=parsed.ply_count,
        moves_hash=parsed.moves_hash,
        pgn=parsed.pgn,
        platform_accuracy=platform_accuracy,
        raw=raw,
    )
    game.moves = [
        GameMove(
            ply=m.ply,
            san=m.san,
            uci=m.uci,
            fen_before=m.fen_before,
            clock_ms=m.clock_ms,
            time_spent_ms=m.time_spent_ms,
        )
        for m in parsed.moves
    ]
    try:
        with db.begin_nested():
            db.add(game)
            db.flush()
    except IntegrityError:
        # wyścig z innym procesem: partia już jest
        existing = db.scalar(select(Game.id).where(or_(*conditions)).limit(1))
        return "duplicate", existing  # type: ignore[return-value]

    if enqueue and color is not None:
        enqueue_analysis(db, game.id, analysis_priority(parsed.played_at))
    return "inserted", game.id


def _game_url(url: str | None, parsed: ParsedGame) -> str | None:
    for candidate in (url, parsed.headers.get("Link"), parsed.headers.get("Site")):
        if candidate and candidate.startswith("http") and candidate.rstrip("/").count("/") > 2:
            return candidate
    return None


def _rated_from_headers(parsed: ParsedGame) -> bool | None:
    event = (parsed.headers.get("Event") or "").lower()
    if "unrated" in event or "casual" in event:
        return False
    if "rated" in event:
        return True
    return None
