from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import current_user
from app.models import User
from app.services.stats import dashboard

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return dashboard(db, user)
