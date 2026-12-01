from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.chesslib.pgn import parse_one
from app.main import app
from app.models import ActivityLog, CoachReport, Game, GameSource, MoveEval, TrainingPlan, User
from app.services.ingest import ingest_game
from app.services.progress import _allocate, error_bucket, week_start, weekly_tick

PGN = """[White "Derlesrt"]
[Black "Rywal"]
[Result "0-1"]
[WhiteElo "700"]
[BlackElo "720"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. d3 Nf6 5. O-O O-O 6. Nc3 d6 7. h3 h6 8. a3 {last} 0-1
"""


def test_error_bucket():
    assert error_bucket("good", "opening", []) is None
    assert error_bucket("blunder", "endgame", []) == "tactics"
    assert error_bucket("mistake", "middlegame", ["hanging_piece"]) == "tactics"
    assert error_bucket("mistake", "opening", []) == "openings"
    assert error_bucket("mistake", "endgame", []) == "endgames"


def test_allocation_favours_weakest_area():
    mins = _allocate(480, {"tactics": 0.6, "openings": 0.1, "middlegame": 0.2, "endgames": 0.1})
    assert sum(mins.values()) == 480
    assert 85 <= mins["play"] <= 110  # ok. 20%, reszta z zaokrągleń do 5 min
    assert mins["tactics"] == max(v for k, v in mins.items() if k != "play")
    assert min(mins.values()) >= 35  # każdy obszar dostaje minimum


def _analysed_game(db, user, played_at: datetime, blunder_plies=(7, 11), last="a6") -> Game:
    _, gid = ingest_game(
        db,
        user_id=user.id,
        parsed=parse_one(PGN.replace("{last}", last)),
        source=GameSource.pgn_import,
        usernames={"derlesrt"},
    )
    game = db.scalar(select(Game).options(selectinload(Game.moves)).where(Game.id == gid))
    game.played_at = played_at
    for mv in game.moves:
        color = "white" if mv.ply % 2 == 1 else "black"
        cls = "blunder" if mv.ply in blunder_plies else "good"
        db.add(
            MoveEval(
                game_id=game.id,
                ply=mv.ply,
                color=color,
                win_before=50,
                win_after=20 if cls == "blunder" else 50,
                win_loss=30 if cls == "blunder" else 0,
                classification=cls,
                phase="opening" if mv.ply <= 10 else "middlegame",
                tags=["hanging_piece"] if cls == "blunder" else [],
            )
        )
    db.commit()
    return game


@pytest.fixture
def client():
    return TestClient(app)


def _register(client):
    r = client.post("/api/auth/register", json={"email": "alex@example.com", "password": "bardzo-tajne-haslo"})
    assert r.status_code == 201


def test_plan_history_reports(client, db):
    _register(client)
    user = db.scalar(select(User))
    now = datetime.now(UTC)
    _analysed_game(db, user, now - timedelta(days=1))
    _analysed_game(db, user, now - timedelta(days=40), blunder_plies=(7, 11, 15), last="a5")

    plan = client.get("/api/progress/plan").json()
    assert plan["weekly_minutes"] == 480
    assert sum(a["minutes"] for a in plan["areas"]) == 480
    assert plan["areas"][0]["area"] == "tactics"  # same podstawki -> taktyka na pierwszym miejscu
    assert "błędów w partiach" in plan["areas"][0]["reason"]
    assert all(a["tasks"] for a in plan["areas"])

    # nauka trafia do dziennika i do postępu planu
    line = client.get("/api/openings/drill/next", params={"color": "white"}).json()["line"]
    client.post(f"/api/openings/lines/{line['id']}/result", json={"mistakes": 0, "time_ms": 120_000})
    db.expire_all()
    assert db.scalar(select(ActivityLog)).area == "openings"
    plan = client.get("/api/progress/plan").json()
    assert plan["progress"]["minutes"]["openings"] == 2

    # zmiana liczby godzin przelicza plan
    plan = client.put("/api/progress/plan/settings", json={"weekly_hours": 5}).json()
    assert plan["weekly_minutes"] == 300 and sum(a["minutes"] for a in plan["areas"]) == 300

    hist = client.get("/api/progress/history").json()
    assert len(hist["weeks"]) == 26
    assert hist["weeks"][-1]["study_minutes"] == 2
    assert sum(w["games"] for w in hist["weeks"]) == 2
    assert hist["adaptive"]["endgame_level"] == 1

    rec = client.get("/api/progress/recurring").json()
    tactics = next(a for a in rec["areas"] if a["key"] == "tactics")
    assert tactics["count"] == 2 and tactics["recent"] == 25.0 and tactics["before"] == 37.5
    assert tactics["trend"] == "no_data" and rec["enough_data"] is False  # 8 ruchów to za mało na trend
    assert rec["tags"][0]["key"] == "hanging_piece"

    road = client.get("/api/progress/roadmap").json()
    assert road["checkpoint"]["date"].endswith("-04-30")
    assert len(road["quarters"]) == 4
    assert road["checkpoint"]["criteria"][0]["start"] is not None

    rep = client.post("/api/progress/reports").json()
    assert rep["content"]["highlights"] and rep["facts"]["done_total"] == 2
    assert len(client.get("/api/progress/reports").json()) == 1
    # bez klucza API komentarz trenera zwraca 503, raport z reguł zostaje
    assert client.post(f"/api/progress/reports/{rep['id']}/coach").status_code == 503


def test_new_lines_limit(client, db):
    _register(client)
    seen = []
    for _ in range(4):
        line = client.get("/api/openings/drill/next", params={"color": "black"}).json()
        if line["line"] is None:
            break
        seen.append(line["line"]["id"])
        client.post(f"/api/openings/lines/{line['line']['id']}/result", json={"mistakes": 0, "time_ms": 1000})
    assert len(seen) == 2  # domyślny limit 2 nowe linie dziennie przy małej historii
    assert client.get("/api/openings/drill/next", params={"color": "black"}).json()["new_limit"] == 2


def test_weekly_tick(db, user):
    assert weekly_tick(db, user) is False  # plan nie wystartował
    user.plan_started_at = datetime.now(UTC) - timedelta(days=14)
    db.commit()
    assert weekly_tick(db, user) is True
    db.commit()
    last = (week_start(user) - timedelta(weeks=1)).isoformat()
    rep = db.scalar(select(CoachReport).where(CoachReport.kind == "weekly"))
    assert rep.facts["week_start"] == last
    assert db.scalar(select(TrainingPlan)).week_start == week_start(user)
    assert weekly_tick(db, user) is False  # idempotentne
    assert isinstance(week_start(user), date)


def test_trend_thresholds():
    from app.services.progress import _trend

    assert _trend(4.0, 5.0) == "better"
    assert _trend(6.0, 5.0) == "worse"
    assert _trend(5.2, 5.0) == "same"
    assert _trend(None, 5.0) == "no_data"
