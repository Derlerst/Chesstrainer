import shutil
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.chesslib.pgn import parse_one
from app.coach.grounding import allowed_set, validate_moves
from app.coach.llm import LLMResult, get_llm
from app.core.config import get_settings
from app.engine.analyzer import EngineSession, analyse_game
from app.engine.motifs import detect_motifs
from app.main import app
from app.models import Game, GameSource, TrainingPosition
from app.services.ingest import ingest_game
from app.services.training import apply_sm2, quality_for, sync_user_positions
from tests.conftest import fixture_text

needs_engine = pytest.mark.skipif(
    shutil.which(get_settings().stockfish_path) is None, reason="Stockfish nie jest zainstalowany"
)


# ---------------------------------------------------------------- czyste funkcje


def test_validate_moves_accepts_only_known_moves():
    allowed = allowed_set(["Nf6"], ["g6", "Qxf7#"])
    ok = {"a": "Po [[Nf6]] biały gra [[Qxf7#]]. Pion na f7 był broniony tylko przez króla.", "b": ["[[g6]] broni."]}
    assert validate_moves(ok, allowed) == []
    bad = {"a": "Lepsze było [[Qe7]] albo Nd4 i O-O, a potem exd5."}
    assert validate_moves(bad, allowed) == ["Nd4", "O-O", "Qe7", "exd5"]


def test_motifs():
    assert "fork" in detect_motifs("4k3/8/8/1r3q2/8/8/4N3/4K3 w - - 0 1", ["e2d4"], False, "endgame", [])
    assert "pin" in detect_motifs("6k1/5n2/8/8/8/8/4B3/4K3 w - - 0 1", ["e2c4"], False, "endgame", [])
    mate = detect_motifs(
        "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 0 1", ["f3f7"], True, "opening", []
    )
    assert mate == ["mate"]
    greek = detect_motifs(
        "r1bq1rk1/pppn1ppp/4pn2/3p4/1bPP4/2NBPN2/PP3PPP/R1BQK2R w KQ - 0 1", ["d3h7"], False, "middlegame", []
    )
    assert "sacrifice" in greek
    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert detect_motifs(start, ["e2e4"], False, "opening", []) == ["positional"]


def test_sm2_schedule():
    pos = TrainingPosition(ease=2.5, interval_days=0, repetitions=0)
    now = datetime(2026, 12, 1, tzinfo=UTC)
    apply_sm2(pos, 5, now)
    assert (pos.repetitions, pos.interval_days) == (1, 1)
    apply_sm2(pos, 4, now)
    assert pos.interval_days == 3
    apply_sm2(pos, 5, now)
    assert pos.interval_days == round(3 * pos.ease, 1) or pos.interval_days > 3
    apply_sm2(pos, 1, now)
    assert (pos.repetitions, pos.interval_days) == (0, 1)
    assert pos.ease >= 1.3
    assert quality_for(True, 1, 0) == 5
    assert quality_for(True, 3, 1) == 3
    assert quality_for(False, 1, 0) == 1


# ---------------------------------------------------------------- przepływ z silnikiem i atrapą Claude


class FakeLLM:
    model = "fake-coach"

    def __init__(self, responses):
        self.responses = list(responses)
        self.prompts: list[str] = []

    def generate(self, system, prompt, schema):
        self.prompts.append(prompt)
        assert "[[" in system  # zasada znaczników ruchów jest w prompcie systemowym
        return LLMResult(data=self.responses.pop(0), model=self.model)


EXPLANATION_BAD = {
    "error_type": "tactical",
    "headline": "Po [[Nf6]] przegapiłeś mat.",
    "why_wrong": "Biały gra [[Qxf7#]]. Lepsze było [[Qe2]].",  # Qe2 nie ma w danych
    "what_was_missed": "",
    "thinking_steps": [],
    "lesson": "",
}
EXPLANATION_OK = {
    "error_type": "tactical",
    "headline": "Po [[Nf6]] przegapiłeś groźbę mata na f7.",
    "why_wrong": "Biały odpowiada [[Qxf7#]] - pole f7 broni tylko król.",
    "what_was_missed": "Trzeba było zablokować hetmana albo obronić f7.",
    "thinking_steps": [{"step": 1, "comment": "Nie zapytałeś, co grozi przeciwnik: hetman i goniec celują w f7."}],
    "lesson": "Gdy hetman i goniec celują w f7, najpierw obrona.",
}
FEEDBACK = {
    "verdict": "Rozwiązane.",
    "threats": "Dobrze: groźba [[Qxf7#]].",
    "candidates": "OK",
    "calculation": "OK",
    "plan": "OK",
    "main_error": "brak",
    "next_time": ["Zawsze sprawdzaj f7."],
}


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client):
    r = client.post("/api/auth/register", json={"email": "alex@example.com", "password": "bardzo-tajne-haslo"})
    assert r.status_code == 201


def _analysed_scholar_as_black(db):
    """Partia, w której użytkownik (czarne) gra 3...Nf6?? i dostaje mata."""
    from app.models import User

    user = db.scalar(select(User))
    _, gid = ingest_game(
        db,
        user_id=user.id,
        parsed=parse_one(fixture_text("scholar.pgn")),
        source=GameSource.pgn_import,
        usernames={"opponent1"},
    )
    db.commit()
    game = db.scalar(select(Game).options(selectinload(Game.moves)).where(Game.id == gid))
    with EngineSession() as engine:
        analyse_game(db, game, engine)
    assert sync_user_positions(db, user.id) == 1
    assert sync_user_positions(db, user.id) == 0  # idempotentne
    db.commit()
    return game


@needs_engine
def test_training_flow(client, db):
    _register(client)
    _analysed_scholar_as_black(db)

    nxt = client.get("/api/training/next").json()
    pos = nxt["position"]
    assert nxt["queue"]["new"] == 1 and nxt["queue"]["kind"] == "new"
    assert pos["color"] == "black" and pos["move_label"] == "3..."
    assert "solutions" not in pos  # rozwiązanie dopiero po próbie
    pid = pos["id"]

    wrong = client.post(f"/api/training/{pid}/check", json={"uci": "a7a6"}).json()
    assert wrong["correct"] is False and wrong["reply"][0] == "Qxf7#"
    assert client.post(f"/api/training/{pid}/check", json={"uci": "e1e2"}).status_code == 422

    h1 = client.post(f"/api/training/{pid}/hint", json={"level": 1}).json()
    assert any("groźb" in item for item in h1["items"])
    h2 = client.post(f"/api/training/{pid}/hint", json={"level": 2}).json()
    assert h2["items"][0].startswith("Ruszasz:")

    good = client.post(f"/api/training/{pid}/check", json={"uci": "g7g6"}).json()
    assert good["correct"] is True and good["reply"] is None

    done = client.post(
        f"/api/training/{pid}/complete",
        json={
            "threats": "Qxf7 mat",
            "candidates": ["g7g6", "d8e7"],
            "chosen_uci": "g7g6",
            "plan": "zablokować hetmana",
            "tries": 2,
            "hints_used": 2,
            "time_ms": 40000,
        },
    ).json()
    assert done["solved"] is True and done["quality"] == 3
    assert done["solution"]["played_san"] == "Nf6"
    assert done["solution"]["facts"]["threat"]["line"][0] == "Qxf7#"
    assert "mate" not in done["solution"]["themes"]  # obrona, nie mat
    assert done["next_review"] is not None

    stats = client.get("/api/training/stats").json()
    assert stats["attempts"] == 1 and stats["solved"] == 1 and stats["new"] == 0

    # bez klucza: czytelny błąd 503
    assert client.post(f"/api/training/attempts/{done['attempt_id']}/feedback").status_code == 503
    fake = FakeLLM([FEEDBACK])
    app.dependency_overrides[get_llm] = lambda: fake
    fb = client.post(f"/api/training/attempts/{done['attempt_id']}/feedback").json()
    assert fb["main_error"] == "brak" and fb["model"] == "fake-coach"
    assert '"threats": "Qxf7 mat"' in fake.prompts[0]
    # drugi raz z cache, bez wywołania modelu
    assert client.post(f"/api/training/attempts/{done['attempt_id']}/feedback").status_code == 200

    assert client.get("/api/coach/status").json()["configured"] is True


@needs_engine
def test_explanation_rejects_invented_moves(client, db):
    _register(client)
    game = _analysed_scholar_as_black(db)

    fake = FakeLLM([EXPLANATION_BAD, EXPLANATION_OK])
    app.dependency_overrides[get_llm] = lambda: fake
    r = client.post(f"/api/coach/explain/{game.id}/6")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["headline"].startswith("Po [[Nf6]]")
    assert len(fake.prompts) == 2 and "Qe2" in fake.prompts[1]  # poprawka po odrzuceniu
    assert client.get(f"/api/coach/explain/{game.id}/6").json()["lesson"] == EXPLANATION_OK["lesson"]

    fake2 = FakeLLM([EXPLANATION_BAD, EXPLANATION_BAD])
    app.dependency_overrides[get_llm] = lambda: fake2
    r = client.post(f"/api/coach/explain/{game.id}/6", params={"refresh": True})
    assert r.status_code == 502 and "Qe2" in r.json()["detail"]

    assert client.post(f"/api/coach/explain/{game.id}/7").status_code == 409  # Qxf7# to najlepszy ruch

    # diagnoza wymaga co najmniej 3 przeanalizowanych partii
    assert client.post("/api/coach/diagnosis").status_code == 409
    assert client.get("/api/coach/diagnosis").json() is None
