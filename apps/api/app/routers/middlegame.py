from fastapi import APIRouter, Depends

from app.content.middlegame import PRINCIPLES
from app.core.deps import current_user
from app.models import User

router = APIRouter(prefix="/api/middlegame", tags=["middlegame"])


@router.get("/principles")
def principles(_: User = Depends(current_user)):
    return PRINCIPLES
