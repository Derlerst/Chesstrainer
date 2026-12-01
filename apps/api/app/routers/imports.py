from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chesslib.pgn import iter_pgn
from app.core.db import get_db
from app.core.deps import current_user
from app.models import GameSource, ImportBatch, PlatformAccount, User
from app.schemas import ImportResult
from app.services.ingest import ingest_game

router = APIRouter(prefix="/api/imports", tags=["imports"])

MAX_BYTES = 20 * 1024 * 1024
MAX_ERRORS_STORED = 200


def import_text(db: Session, user: User, text: str, filename: str | None, extra_names: set[str]) -> ImportBatch:
    usernames = {
        u.lower() for u in db.scalars(select(PlatformAccount.username).where(PlatformAccount.user_id == user.id)).all()
    } | extra_names
    batch = ImportBatch(user_id=user.id, filename=filename, errors=[])
    db.add(batch)
    db.flush()
    errors: list[dict] = []
    for index, parsed, error in iter_pgn(text):
        batch.total += 1
        if parsed is None:
            batch.invalid += 1
            if len(errors) < MAX_ERRORS_STORED:
                errors.append({"game": index, "file": filename, "error": error})
            continue
        outcome, _ = ingest_game(
            db,
            user_id=user.id,
            parsed=parsed,
            source=GameSource.pgn_import,
            usernames=usernames,
            import_batch_id=batch.id,
        )
        if outcome == "inserted":
            batch.inserted += 1
        else:
            batch.duplicates += 1
    batch.errors = errors
    db.commit()
    return batch


@router.post("", response_model=ImportResult)
async def import_pgn(
    files: list[UploadFile] | None = File(default=None),
    text: str | None = Form(default=None),
    my_name: str | None = Form(default=None, description="Twoja nazwa w PGN, jeśli inna niż konta platform"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    chunks: list[tuple[str | None, str]] = []
    for f in files or []:
        data = await f.read()
        if len(data) > MAX_BYTES:
            raise HTTPException(413, f"Plik {f.filename} jest większy niż 20 MB")
        chunks.append((f.filename, data.decode("utf-8", errors="replace")))
    if text and text.strip():
        chunks.append(("wklejony tekst", text))
    if not chunks:
        raise HTTPException(400, "Dodaj plik .pgn lub wklej tekst PGN")
    extra = {my_name.strip().lower()} if my_name and my_name.strip() else set()

    total = ImportResult(id=None, total=0, inserted=0, duplicates=0, invalid=0, errors=[])  # type: ignore[arg-type]
    for filename, content in chunks:
        batch = import_text(db, user, content, filename, extra)
        total.id = batch.id
        total.total += batch.total
        total.inserted += batch.inserted
        total.duplicates += batch.duplicates
        total.invalid += batch.invalid
        total.errors.extend(batch.errors)
    return total
