import json

import httpx
import pytest
import respx
from sqlalchemy import func, select

from app.integrations.chesscom import ChessComClient
from app.integrations.http import PoliteClient, RateLimited
from app.integrations.lichess import LichessClient
from app.models import AnalysisJob, ChesscomArchive, Game, Platform, PlatformAccount, SyncStatus
from app.services.sync import sync_account
from tests.conftest import fixture_text

CC = "https://api.chess.com/pub/player/de4lesrt"


def _no_sleep(_):
    return None


def cc_client():
    return ChessComClient(PoliteClient("api.chess.com", backoff_429=[1, 1], sleep=_no_sleep))


def li_client():
    return LichessClient(PoliteClient("lichess.org", backoff_429=[1], sleep=_no_sleep))


def _cc_game(pgn: str, uuid: str, **extra):
    return {
        "url": f"https://www.chess.com/game/live/{uuid}",
        "uuid": uuid,
        "pgn": pgn,
        "rules": "chess",
        "time_class": "rapid",
        "rated": True,
        "end_time": 1714644000,
        **extra,
    }


@respx.mock
def test_chesscom_initial_then_incremental(db, user):
    acc = PlatformAccount(user_id=user.id, platform=Platform.chesscom, username="De4lesrt")
    db.add(acc)
    db.commit()
    respx.get(CC).respond(200, json={"player_id": 1, "username": "de4lesrt"})
    respx.get(f"{CC}/stats").respond(200, json={})
    respx.get(f"{CC}/games/archives").respond(200, json={"archives": [f"{CC}/games/2024/04", f"{CC}/games/2024/05"]})
    april = respx.get(f"{CC}/games/2024/04").respond(
        200,
        json={
            "games": [
                _cc_game(fixture_text("italian.pgn"), "g1", accuracies={"white": 70.1, "black": 64.2}),
                {"url": "x", "uuid": "g960", "pgn": "1. e4", "rules": "chess960"},
            ]
        },
        headers={"ETag": '"a1"'},
    )
    may = respx.get(f"{CC}/games/2024/05").mock(
        side_effect=[
            httpx.Response(429),
            httpx.Response(200, json={"games": []}, headers={"ETag": '"m1"'}),
            httpx.Response(304),
        ]
    )

    run = sync_account(db, acc.id, trigger="manual", chesscom=cc_client())
    assert run.status == SyncStatus.ok, run.error
    assert (run.inserted, run.skipped) == (1, 1)
    game = db.scalar(select(Game))
    assert game.user_color == "black" and game.time_class == "rapid" and game.external_id == "g1"
    assert game.platform_accuracy["black"] == 64.2
    assert db.scalar(select(func.count()).select_from(AnalysisJob)) == 1
    assert db.get(ChesscomArchive, (acc.id, "2024-04")).etag == '"a1"'

    # Druga synchronizacja: oba miesiące to "ostatnie dwa", ale kwiecień ma ETag -> 304, maj -> 304.
    april.respond(304)
    run2 = sync_account(db, acc.id, trigger="manual", chesscom=cc_client())
    assert run2.status == SyncStatus.ok and run2.inserted == 0
    assert april.calls[-1].request.headers["If-None-Match"] == '"a1"'
    assert may.call_count == 3


@respx.mock
def test_chesscom_unknown_user_is_reported(db, user):
    acc = PlatformAccount(user_id=user.id, platform=Platform.chesscom, username="nobody")
    db.add(acc)
    db.commit()
    respx.get("https://api.chess.com/pub/player/nobody").respond(404)
    run = sync_account(db, acc.id, chesscom=cc_client())
    assert run.status == SyncStatus.error and run.http_status == 404


@respx.mock
def test_lichess_stream_and_since(db, user):
    acc = PlatformAccount(user_id=user.id, platform=Platform.lichess, username="Derlesrt")
    db.add(acc)
    db.commit()
    respx.get("https://lichess.org/api/user/Derlesrt").respond(200, json={"id": "derlesrt", "username": "Derlesrt"})
    lines = [
        {
            "id": "abcd1234",
            "rated": True,
            "variant": "standard",
            "speed": "blitz",
            "createdAt": 1710093900000,
            "players": {"white": {"analysis": {"accuracy": 81}}, "black": {}},
            "pgn": fixture_text("scholar.pgn"),
        },
        {"id": "zh000001", "variant": "crazyhouse", "speed": "blitz", "createdAt": 1710093999000, "pgn": "1. e4 *"},
    ]
    route = respx.get("https://lichess.org/api/games/user/Derlesrt").respond(
        200, content="\n".join(json.dumps(x) for x in lines) + "\n", headers={"Content-Type": "application/x-ndjson"}
    )
    run = sync_account(db, acc.id, lichess=li_client())
    assert run.status == SyncStatus.ok, run.error
    assert (run.inserted, run.skipped) == (1, 1)
    assert "since" not in route.calls[0].request.url.params
    game = db.scalar(select(Game))
    assert game.user_color == "white" and game.user_result == "win" and game.platform_accuracy == {"white": 81}

    run2 = sync_account(db, acc.id, lichess=li_client())
    assert route.calls[1].request.url.params["since"] == "1710093900000"
    assert run2.inserted == 0 and run2.duplicates == 1


@respx.mock
def test_429_gives_up_after_backoff():
    respx.get("https://lichess.org/api/user/x").respond(429)
    with pytest.raises(RateLimited):
        li_client().user("x")
