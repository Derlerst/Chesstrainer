from datetime import UTC, datetime

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import token_digest
from app.models import User, UserSession

SESSION_COOKIE = "cc_session"


def current_user(db: Session = Depends(get_db), cc_session: str | None = Cookie(default=None)) -> User:
    if not cc_session:
        raise HTTPException(401, "Nie zalogowano")
    sess = db.get(UserSession, token_digest(cc_session))
    if sess is None or sess.expires_at < datetime.now(UTC):
        raise HTTPException(401, "Sesja wygasła")
    user = db.get(User, sess.user_id)
    if user is None:
        raise HTTPException(401, "Nie zalogowano")
    return user
