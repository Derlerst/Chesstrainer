"""Worker: kolejka analiz (Postgres, SKIP LOCKED) + harmonogram synchronizacji.

Uruchomienie: python -m app.worker.main
"""

from __future__ import annotations

import logging
import signal
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, text, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.db import session_factory
from app.engine.analyzer import EngineSession, analyse_game
from app.models import AnalysisJob, Game, JobStatus, Platform, PlatformAccount, User
from app.services.progress import weekly_tick
from app.services.repertoire import flag_deviation
from app.services.sync import SyncBusy, sync_account
from app.services.training import sync_user_positions

log = logging.getLogger("worker")
_stop = False


def _handle_stop(*_):
    global _stop
    _stop = True


CLAIM_SQL = text(
    """
    UPDATE analysis_jobs SET status = 'running', started_at = now(), attempts = attempts + 1
    WHERE id = (
        SELECT id FROM analysis_jobs WHERE status = 'queued'
        ORDER BY priority, queued_at
        FOR UPDATE SKIP LOCKED LIMIT 1
    )
    RETURNING id
    """
)


def reset_stale_jobs(db: Session) -> None:
    db.execute(update(AnalysisJob).where(AnalysisJob.status == JobStatus.running).values(status=JobStatus.queued))
    db.commit()


def process_one_job(db: Session, engine: EngineSession) -> bool:
    job_id = db.execute(CLAIM_SQL).scalar()
    db.commit()
    if job_id is None:
        return False
    job = db.get(AnalysisJob, job_id)
    assert job is not None
    try:
        game = db.scalar(select(Game).options(selectinload(Game.moves)).where(Game.id == job.game_id))
        if game is None:
            raise ValueError("Partia nie istnieje")
        analyse_game(db, game, engine)
        sync_user_positions(db, game.user_id)
        flag_deviation(db, game)
        job.status = JobStatus.done
        job.error = None
    except Exception as exc:
        log.exception("analysis failed for job %s", job_id)
        db.rollback()
        job = db.get(AnalysisJob, job_id)
        assert job is not None
        job.status = JobStatus.failed if job.attempts >= 3 else JobStatus.queued
        job.error = str(exc)[:2000]
    job.finished_at = datetime.now(UTC)
    job.engine_settings = {"engine": engine.version}
    db.commit()
    return True


def accounts_due(db: Session) -> list[PlatformAccount]:
    s = get_settings()
    now = datetime.now(UTC)
    accounts = db.scalars(
        select(PlatformAccount).where(
            or_(PlatformAccount.sync_requested_at.is_not(None), PlatformAccount.auto_sync.is_(True))
        )
    ).all()
    due = []
    for a in accounts:
        if a.sync_requested_at is not None or a.last_synced_at is None:
            due.append(a)
            continue
        interval = s.chesscom_sync_interval_min if a.platform == Platform.chesscom else s.lichess_sync_interval_min
        if now - a.last_synced_at >= timedelta(minutes=interval):
            due.append(a)
    return due


def run_due_syncs(db: Session) -> None:
    for account in accounts_due(db):
        trigger = "manual" if account.sync_requested_at else "auto"
        account.sync_requested_at = None
        db.commit()
        try:
            run = sync_account(db, account.id, trigger=trigger)
            log.info("sync %s/%s: %s, +%d", account.platform.value, account.username, run.status.value, run.inserted)
        except SyncBusy:
            pass


def run_weekly(db: Session) -> None:
    """Raport za zakończony tydzień i plan na nowy - raz na godzinę sprawdzamy, czy czegoś brakuje."""
    for user in db.scalars(select(User).where(User.plan_started_at.is_not(None))):
        try:
            if weekly_tick(db, user):
                db.commit()
                log.info("weekly report/plan for %s", user.id)
        except Exception:
            db.rollback()
            log.exception("weekly tick failed for %s", user.id)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)
    settings = get_settings()
    Session_ = session_factory()
    with Session_() as db:
        reset_stale_jobs(db)
    last_sync_check = 0.0
    last_weekly_check = 0.0
    with EngineSession(settings) as engine:
        log.info("worker started, engine=%s", engine.version)
        while not _stop:
            with Session_() as db:
                if time.monotonic() - last_sync_check > 15:
                    run_due_syncs(db)
                    last_sync_check = time.monotonic()
                if time.monotonic() - last_weekly_check > 3600:
                    run_weekly(db)
                    last_weekly_check = time.monotonic()
                worked = process_one_job(db, engine)
            if not worked:
                time.sleep(settings.worker_poll_s)


if __name__ == "__main__":
    main()
