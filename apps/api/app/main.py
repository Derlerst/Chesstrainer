from fastapi import FastAPI

from app.routers import (
    accounts,
    auth,
    coach,
    endgames,
    games,
    imports,
    middlegame,
    openings,
    progress,
    review,
    stats,
    training,
)

app = FastAPI(title="Personal Chess Coach API", version="0.3.0")

for r in (
    auth.router,
    accounts.router,
    imports.router,
    games.router,
    stats.router,
    training.router,
    coach.router,
    openings.router,
    endgames.router,
    review.router,
    middlegame.router,
    progress.router,
):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True}
