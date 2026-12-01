import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import current_user
from app.integrations.chesscom import ChessComClient
from app.integrations.http import ApiError
from app.integrations.lichess import LichessClient
from app.models import Game, Platform, PlatformAccount, SyncRun, User
from app.schemas import AccountIn, AccountOut, AccountPatch, SyncRunOut

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


def _latest_ratings(db: Session, account_id: uuid.UUID) -> dict[str, int]:
    rows = db.execute(
        select(Game.time_class, Game.user_color, Game.white_rating, Game.black_rating)
        .where(Game.account_id == account_id, Game.user_color.is_not(None), Game.rated.is_not(False))
        .distinct(Game.time_class)
        .order_by(Game.time_class, Game.played_at.desc().nulls_last())
    ).all()
    out = {}
    for tc, color, w, b in rows:
        rating = w if color == "white" else b
        if tc and rating:
            out[tc] = rating
    return out


def _to_out(db: Session, a: PlatformAccount) -> AccountOut:
    last = db.scalar(select(SyncRun).where(SyncRun.account_id == a.id).order_by(SyncRun.started_at.desc()).limit(1))
    count = db.scalar(select(func.count()).select_from(Game).where(Game.account_id == a.id)) or 0
    return AccountOut(
        id=a.id,
        platform=a.platform,
        username=a.username,
        auto_sync=a.auto_sync,
        last_synced_at=a.last_synced_at,
        sync_pending=a.sync_requested_at is not None,
        game_count=count,
        last_run=SyncRunOut.model_validate(last) if last else None,
        ratings=_latest_ratings(db, a.id),
    )


def _owned(db: Session, user: User, account_id: uuid.UUID) -> PlatformAccount:
    a = db.get(PlatformAccount, account_id)
    if a is None or a.user_id != user.id:
        raise HTTPException(404, "Nie ma takiego konta")
    return a


@router.get("", response_model=list[AccountOut])
def list_accounts(db: Session = Depends(get_db), user: User = Depends(current_user)):
    accounts = db.scalars(
        select(PlatformAccount).where(PlatformAccount.user_id == user.id).order_by(PlatformAccount.platform)
    ).all()
    return [_to_out(db, a) for a in accounts]


@router.post("", response_model=AccountOut, status_code=201)
def add_account(body: AccountIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    exists = db.scalar(
        select(PlatformAccount).where(
            PlatformAccount.user_id == user.id,
            PlatformAccount.platform == body.platform,
            func.lower(PlatformAccount.username) == body.username.lower(),
        )
    )
    if exists:
        raise HTTPException(409, "To konto jest już dodane")
    # Weryfikacja, czy gracz istnieje - od razu czytelny błąd zamiast nieudanej synchronizacji.
    try:
        if body.platform == Platform.chesscom:
            profile = ChessComClient().profile(body.username)
            username = profile.get("username") or body.username
        else:
            profile = LichessClient().user(body.username)
            username = profile.get("username") or body.username
    except ApiError as exc:
        raise HTTPException(400 if exc.status == 404 else 502, str(exc)) from exc
    account = PlatformAccount(
        user_id=user.id, platform=body.platform, username=username, profile=profile, sync_requested_at=datetime.now(UTC)
    )
    db.add(account)
    db.commit()
    return _to_out(db, account)


@router.patch("/{account_id}", response_model=AccountOut)
def patch_account(
    account_id: uuid.UUID, body: AccountPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    a = _owned(db, user, account_id)
    a.auto_sync = body.auto_sync
    db.commit()
    return _to_out(db, a)


@router.delete("/{account_id}", status_code=204)
def delete_account(account_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = _owned(db, user, account_id)
    db.execute(update(Game).where(Game.account_id == a.id).values(account_id=None))
    db.delete(a)
    db.commit()


@router.post("/{account_id}/sync", response_model=AccountOut)
def request_sync(account_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = _owned(db, user, account_id)
    a.sync_requested_at = datetime.now(UTC)
    db.commit()
    return _to_out(db, a)


@router.get("/{account_id}/runs", response_model=list[SyncRunOut])
def sync_history(account_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = _owned(db, user, account_id)
    return db.scalars(
        select(SyncRun).where(SyncRun.account_id == a.id).order_by(SyncRun.started_at.desc()).limit(50)
    ).all()
