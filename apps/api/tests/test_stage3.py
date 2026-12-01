import shutil

import chess
import chess.engine
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.chesslib.pgn import parse_one
from app.content.endgames import EXERCISES, LEVELS
from app.content.middlegame import PRINCIPLES
from app.content.openings import OPENINGS
from app.core.config import get_settings
from app.main import app
from app.models import Game, GameSource, RepertoireLine, User
from app.services.ingest import ingest_game
from app.services.repertoire import build_tree, compare_game, flag_deviation, san_to_uci, seed_repertoire
from tests.conftest import fixture_text

needs_engine = pytest.mark.skipif(
    shutil.which(get_settings().stockfish_path) is None, reason="Stockfish nie jest zainstalowany"
)

WHITE_DEVIATION_PGN = """[White "Derlesrt"]
[Black "Rywal"]
[Result "0-1"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. d3 Nf6 0-1
"""


# ---------------------------------------------------------------- treść


def test_opening_lines_are_legal_and_unique():
    keys = set()
    for op in OPENINGS:
        assert op["color"] in ("white", "black")
        for field in ("summary", "ideas", "plans", "structures", "typical_mistakes", "middlegame"):
            assert op[field], (op["key"], field)
        for line in op["lines"]:
            assert line["key"] not in keys
            keys.add(line["key"])
            ucis = san_to_uci(line["moves"].split())  # ValueError przy nielegalnym ruchu
            # linia kończy się ruchem repertuaru (naszym), nie odpowiedzią przeciwnika
            ours_last = (len(ucis) % 2 == 1) if op["color"] == "white" else (len(ucis) % 2 == 0)
            assert ours_last, line["key"]


def test_endgame_content_is_consistent():
    levels = {lv["level"] for lv in LEVELS}
    assert levels == set(range(1, 9))
    assert {e["level"] for e in EXERCISES} == levels  # każdy poziom ma ćwiczenia
    for ex in EXERCISES:
        board = chess.Board(ex["fen"])
        assert board.is_valid(), ex["key"]
        assert ex["goal"] in ("mate", "promote", "draw")
        assert ex["hint"] and ex["lesson"]
    assert len(PRINCIPLES) == 10


@needs_engine
def test_endgame_goals_match_engine():
    eng = chess.engine.SimpleEngine.popen_uci(get_settings().stockfish_path)
    try:
        for ex in EXERCISES:
            board = chess.Board(ex["fen"])
            score = eng.analyse(board, chess.engine.Limit(nodes=400_000))["score"].pov(board.turn)
            cp = score.score(mate_score=100_000)
            if ex["goal"] == "draw":
                assert abs(cp) <= 80, (ex["key"], str(score))
            else:
                assert cp >= 150, (ex["key"], str(score))
    finally:
        eng.quit()


# ---------------------------------------------------------------- repertuar


def _game(db, user, pgn, usernames):
    _, gid = ingest_game(db, user_id=user.id, parsed=parse_one(pgn), source=GameSource.pgn_import, usernames=usernames)
    db.commit()
    return db.scalar(select(Game).options(selectinload(Game.moves)).where(Game.id == gid))


def test_seed_and_compare(db, user):
    n = seed_repertoire(db, user.id)
    assert n == sum(len(op["lines"]) for op in OPENINGS)
    assert seed_repertoire(db, user.id) == 0
    db.commit()
    lines = list(db.scalars(select(RepertoireLine).where(RepertoireLine.user_id == user.id)))

    g = _game(db, user, WHITE_DEVIATION_PGN, {"derlesrt"})
    res = compare_game(g, build_tree(lines, "white"))
    assert res["kind"] == "my_deviation" and res["played"] == "d3" and res["expected"] == ["c3"]
    flagged = flag_deviation(db, g)
    assert flagged is not None and flagged.line_key == "italian-main"
    assert "4. d3" in flagged.priority_reason and flagged.due_at is not None

    black = _game(db, user, fixture_text("italian.pgn"), {"de4lesrt"})
    res = compare_game(black, build_tree(lines, "black"))
    assert res["kind"] == "my_deviation" and res["ply"] == 2 and res["expected"] == ["c6"]


@pytest.fixture
def client():
    return TestClient(app)


def _register(client):
    assert (
        client.post(
            "/api/auth/register", json={"email": "alex@example.com", "password": "bardzo-tajne-haslo"}
        ).status_code
        == 201
    )


def test_openings_api_and_drill(client, db):
    _register(client)
    ops = client.get("/api/openings").json()
    assert {o["color"] for o in ops} == {"white", "black"}
    first = client.get("/api/openings/drill/next", params={"color": "black"}).json()["line"]
    assert first["color"] == "black" and first["is_new"] and first["kind"] == "main"
    r = client.post(f"/api/openings/lines/{first['id']}/result", json={"mistakes": 0}).json()
    assert r["quality"] == 5 and r["next_review"]
    second = client.get("/api/openings/drill/next", params={"color": "black"}).json()["line"]
    assert second["id"] != first["id"]
    assert client.patch(f"/api/openings/lines/{second['id']}", json={"enabled": False}).json()["enabled"] is False

    user = db.scalar(select(User))
    _game(db, user, WHITE_DEVIATION_PGN, {"derlesrt"})
    rep = client.get("/api/openings/report").json()
    assert rep["games_checked"] == 1
    assert rep["deviations"][0]["move"] == "4. d3" and rep["deviations"][0]["expected"] == ["c3"]
    assert rep["openings"][0]["key"] == "italian"

    today = client.get("/api/review/today").json()
    assert set(today) >= {"training", "openings", "endgames", "total"}
    assert len(client.get("/api/middlegame/principles").json()) == 10


@needs_engine
def test_endgame_play(client):
    _register(client)
    course = client.get("/api/endgames").json()
    assert len(course["levels"]) == 8
    ex = client.get("/api/endgames/square-push").json()

    bad = client.post("/api/endgames/square-push/move", json={"fen": ex["fen"], "uci": "h1g2"}).json()
    assert bad["status"] == "fail" and bad["best_was"] == "a4" and bad["lesson"]

    good = client.post("/api/endgames/square-push/move", json={"fen": ex["fen"], "uci": "a2a4"}).json()
    assert good["status"] == "continue" and good["reply"] is not None
    assert chess.Board(good["fen"]).turn == chess.WHITE  # FEN po odpowiedzi silnika, znowu ruch użytkownika
    assert client.post("/api/endgames/square-push/move", json={"fen": ex["fen"], "uci": "a2a6"}).status_code == 422

    assert client.post("/api/endgames/square-push/hint", json={"fen": ex["fen"]}).json()["move"] == "a4"
    res = client.post("/api/endgames/square-push/result", json={"success": True, "moves": 6, "hints_used": 0}).json()
    assert res["successes"] == 1 and res["best_moves"] == 6
    lvl3 = next(lv for lv in client.get("/api/endgames").json()["levels"] if lv["level"] == 3)
    assert lvl3["done"] == 1
