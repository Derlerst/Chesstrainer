from fastapi import FastAPI

from app.routers import accounts, auth, coach, games, imports, stats, training

app = FastAPI(title="Personal Chess Coach API", version="0.2.0")

for r in (
    auth.router,
    accounts.router,
    imports.router,
    games.router,
    stats.router,
    training.router,
    coach.router,
):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True}
