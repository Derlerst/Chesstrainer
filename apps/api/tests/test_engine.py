import shutil

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.chesslib.pgn import parse_one
from app.core.config import get_settings
from app.engine.analyzer import EngineSession, analyse_game
from app.models import Game, GameSource, MoveEval
from app.services.ingest import ingest_game
from tests.conftest import fixture_text

pytestmark = pytest.mark.skipif(
    shutil.which(get_settings().stockfish_path) is None, reason="Stockfish nie jest zainstalowany"
)


def _load(db, user, name, usernames):
    _, gid = ingest_game(
        db, user_id=user.id, parsed=parse_one(fixture_text(name)), source=GameSource.pgn_import, usernames=usernames
    )
    db.commit()
    return db.scalar(select(Game).options(selectinload(Game.moves)).where(Game.id == gid))


def test_scholar_mate_blunder_detected(db, user):
    game = _load(db, user, "scholar.pgn", {"derlesrt"})
    with EngineSession() as engine:
        report = analyse_game(db, game, engine)
        db.commit()
    evals = {e.ply: e for e in db.scalars(select(MoveEval).where(MoveEval.game_id == game.id))}
    nf6 = evals[6]  # 3... Nf6?? pozwala na Qxf7#
    assert nf6.classification == "blunder"
    assert "allowed_mate" in nf6.tags
    assert evals[7].classification == "best"  # Qxf7# to najlepszy ruch
    assert report.accuracy_white > report.accuracy_black
    # trzy najważniejsze błędy liczone tylko dla ruchów użytkownika (białe) - białe nie popełniły błędu
    assert all(k["color"] == "white" for k in report.key_moments)


def test_cache_reused_on_reanalysis(db, user):
    game = _load(db, user, "italian.pgn", {"de4lesrt"})
    with EngineSession() as engine:
        analyse_game(db, game, engine)
        db.commit()
        first = {
            e.ply: (e.classification, e.cp_after)
            for e in db.scalars(select(MoveEval).where(MoveEval.game_id == game.id))
        }
        analyse_game(db, game, engine)
        db.commit()
        second = {
            e.ply: (e.classification, e.cp_after)
            for e in db.scalars(select(MoveEval).where(MoveEval.game_id == game.id))
        }
    assert first == second  # deterministyczne dzięki limitowi węzłów + cache
    assert len(first) == game.ply_count


def test_worker_processes_queue(db, user):
    from app.models import AnalysisJob, GameReport, JobStatus
    from app.worker.main import process_one_job

    game = _load(db, user, "scholar.pgn", {"derlesrt"})
    with EngineSession() as engine:
        assert process_one_job(db, engine) is True
        assert process_one_job(db, engine) is False  # kolejka pusta
    job = db.scalar(select(AnalysisJob).where(AnalysisJob.game_id == game.id))
    db.refresh(job)
    assert job.status == JobStatus.done
    assert db.get(GameReport, game.id) is not None
