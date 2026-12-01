from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import SESSION_COOKIE, current_user
from app.core.security import hash_password, new_session_token, token_digest, verify_password
from app.models import User, UserSession
from app.schemas import AuthStatus, Credentials, LoginIn, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _registration_open(db: Session) -> tuple[bool, bool]:
    has_users = (db.scalar(select(func.count()).select_from(User)) or 0) > 0
    return has_users, (not has_users) or get_settings().allow_registration


def _start_session(db: Session, user: User, response: Response) -> None:
    s = get_settings()
    token = new_session_token()
    db.add(
        UserSession(
            token_hash=token_digest(token),
            user_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(days=s.session_days),
        )
    )
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure,
        max_age=s.session_days * 86400,
        path="/",
    )


@router.get("/status", response_model=AuthStatus)
def status(db: Session = Depends(get_db)):
    has_users, open_ = _registration_open(db)
    return AuthStatus(has_users=has_users, registration_open=open_)


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: Credentials, response: Response, db: Session = Depends(get_db)):
    _, open_ = _registration_open(db)
    if not open_:
        raise HTTPException(403, "Rejestracja jest zamknięta")
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(409, "Konto z tym adresem już istnieje")
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), display_name=body.display_name)
    db.add(user)
    db.commit()
    _start_session(db, user, response)
    return user


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if user is None or not verify_password(user.password_hash, body.password):
        raise HTTPException(401, "Nieprawidłowy e-mail lub hasło")
    _start_session(db, user, response)
    return user


@router.post("/logout", status_code=204)
def logout(response: Response, db: Session = Depends(get_db), cc_session: str | None = Cookie(default=None)):
    if cc_session:
        sess = db.get(UserSession, token_digest(cc_session))
        if sess:
            db.delete(sess)
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
