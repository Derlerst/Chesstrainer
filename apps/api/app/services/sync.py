"""Synchronizacja partii z Chess.com i Lichess: pierwsza pełna, potem przyrostowa."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.chesslib.pgn import PgnError, parse_one
from app.integrations.chesscom import ChessComClient, archive_month, game_external_id
from app.integrations.http import ApiError
from app.integrations.lichess import LICHESS_PERF_TO_CLASS, LichessClient
from app.models import ChesscomArchive, Game, GameSource, Platform, PlatformAccount, SyncRun, SyncStatus
from app.services.ingest import ingest_game

log = logging.getLogger(__name__)
COMMIT_EVERY = 50


class SyncBusy(Exception):
    pass


def _usernames(db: Session, user_id: uuid.UUID) -> set[str]:
    rows = db.scalars(select(PlatformAccount.username).where(PlatformAccount.user_id == user_id)).all()
    return {r.lower() for r in rows}


def _lock_key(account_id: uuid.UUID) -> int:
    return int(account_id.int % (2**63 - 1))


def sync_account(
    db: Session,
    account_id: uuid.UUID,
    trigger: str = "manual",
    chesscom: ChessComClient | None = None,
    lichess: LichessClient | None = None,
) -> SyncRun:
    account = db.get(PlatformAccount, account_id)
    if account is None:
        raise ValueError("Nie ma takiego konta")

    # Blokada na osobnym połączeniu: sesja ORM oddaje połączenie do puli po każdym commit.
    lock_conn = db.get_bind().connect()
    got_lock = lock_conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _lock_key(account.id)}).scalar()
    if not got_lock:
        lock_conn.close()
        raise SyncBusy("Synchronizacja tego konta już trwa")

    if account.last_synced_at is None and trigger != "manual":
        trigger = "initial"
    run = SyncRun(account_id=account.id, trigger=trigger, status=SyncStatus.running)
    db.add(run)
    db.commit()

    try:
        if account.platform == Platform.chesscom:
            _sync_chesscom(db, account, run, chesscom or ChessComClient())
        else:
            _sync_lichess(db, account, run, lichess or LichessClient())
        run.status = SyncStatus.ok
        account.last_synced_at = datetime.now(UTC)
    except ApiError as exc:
        db.rollback()
        run.status = SyncStatus.error
        run.error = str(exc)
        run.http_status = exc.status
    except Exception as exc:  # zapisujemy każdy błąd w historii synchronizacji
        log.exception("sync failed")
        db.rollback()
        run.status = SyncStatus.error
        run.error = f"Nieoczekiwany błąd: {exc}"
    finally:
        run.finished_at = datetime.now(UTC)
        db.add(run)
        db.add(account)
        db.commit()
        lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _lock_key(account.id)})
        lock_conn.close()
    return run


# ---------------------------------------------------------------- Chess.com


def _sync_chesscom(db: Session, account: PlatformAccount, run: SyncRun, client: ChessComClient) -> None:
    profile = client.profile(account.username)
    account.platform_user_id = str(profile.get("player_id") or "") or None
    try:
        profile["stats"] = client.stats(account.username)
    except ApiError:
        pass
    account.profile = profile
    db.commit()

    usernames = _usernames(db, account.user_id)
    archive_urls = client.archives(account.username)
    known = {a.month: a for a in db.scalars(select(ChesscomArchive).where(ChesscomArchive.account_id == account.id))}
    # Zawsze sprawdzamy dwa ostatnie miesiące (partie kończą się na przełomie miesiąca, daily trwają długo).
    recent = {archive_month(u) for u in archive_urls[-2:]}

    pending = 0
    for url in archive_urls:
        month = archive_month(url)
        state = known.get(month)
        if state is not None and month not in recent:
            continue
        result = client.month(url, state.etag if state else None, state.last_modified if state else None)
        if state is None:
            state = ChesscomArchive(account_id=account.id, month=month, url=url)
            db.add(state)
        state.fetched_at = datetime.now(UTC)
        if result.status == 304:
            continue
        state.etag = result.etag
        state.last_modified = result.last_modified
        state.game_count = len(result.games)

        for g in result.games:
            run.fetched += 1
            if g.get("rules", "chess") != "chess" or not g.get("pgn"):
                run.skipped += 1
                continue
            try:
                parsed = parse_one(g["pgn"])
            except PgnError:
                run.skipped += 1
                continue
            accuracies = g.get("accuracies")
            outcome, _ = ingest_game(
                db,
                user_id=account.user_id,
                parsed=parsed,
                source=GameSource.chesscom,
                usernames=usernames,
                external_id=game_external_id(g),
                account_id=account.id,
                url=g.get("url"),
                rated=g.get("rated"),
                time_class=g.get("time_class"),
                platform_accuracy=accuracies,
                raw={k: v for k, v in g.items() if k != "pgn"},
            )
            if outcome == "inserted":
                run.inserted += 1
            else:
                run.duplicates += 1
            pending += 1
            if pending >= COMMIT_EVERY:
                db.commit()
                pending = 0
        db.commit()


# ---------------------------------------------------------------- Lichess


def _sync_lichess(db: Session, account: PlatformAccount, run: SyncRun, client: LichessClient) -> None:
    profile = client.user(account.username)
    account.platform_user_id = profile.get("id")
    account.profile = profile
    db.commit()

    usernames = _usernames(db, account.user_id)
    last = db.scalar(select(func.max(Game.played_at)).where(Game.account_id == account.id))
    since_ms = int(last.timestamp() * 1000) if last else None

    pending = 0
    for g in client.export_games(account.username, since_ms):
        run.fetched += 1
        if g.get("variant", "standard") not in ("standard", "fromPosition") or not g.get("pgn"):
            run.skipped += 1
            continue
        try:
            parsed = parse_one(g["pgn"])
        except PgnError:
            run.skipped += 1
            continue
        if g.get("createdAt"):
            parsed.played_at = datetime.fromtimestamp(g["createdAt"] / 1000, tz=UTC)
        players = g.get("players", {})
        accuracy = {
            color: players.get(color, {}).get("analysis", {}).get("accuracy")
            for color in ("white", "black")
            if players.get(color, {}).get("analysis", {}).get("accuracy") is not None
        }
        outcome, _ = ingest_game(
            db,
            user_id=account.user_id,
            parsed=parsed,
            source=GameSource.lichess,
            usernames=usernames,
            external_id=g.get("id"),
            account_id=account.id,
            url=f"https://lichess.org/{g['id']}" if g.get("id") else None,
            rated=g.get("rated"),
            time_class=LICHESS_PERF_TO_CLASS.get(g.get("speed") or g.get("perf") or "", None),
            platform_accuracy=accuracy or None,
            raw={k: v for k, v in g.items() if k not in ("pgn", "moves", "analysis", "clocks")},
        )
        if outcome == "inserted":
            run.inserted += 1
        else:
            run.duplicates += 1
        pending += 1
        if pending >= COMMIT_EVERY:
            db.commit()
            pending = 0
    db.commit()
