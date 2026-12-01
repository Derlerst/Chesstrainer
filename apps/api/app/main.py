from fastapi import FastAPI

from app.routers import accounts, auth, games, imports, stats

app = FastAPI(title="Personal Chess Coach API", version="0.1.0")

for r in (auth.router, accounts.router, imports.router, games.router, stats.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True}
