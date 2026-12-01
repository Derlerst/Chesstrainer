from app.chesslib.pgn import classify_time_control, compute_moves_hash, iter_pgn, parse_one, user_result
from tests.conftest import fixture_text


def test_parse_scholar_headers_and_clocks():
    g = parse_one(fixture_text("scholar.pgn"))
    assert g.ply_count == 7
    assert g.white_name == "Derlesrt" and g.white_rating == 720
    assert g.time_class == "blitz" and g.time_control == "300+3"
    assert g.played_at.isoformat() == "2024-03-10T18:05:00+00:00"
    assert [m.san for m in g.moves][-1] == "Qxf7#"
    # 3... Nf6: czarne 4:50 -> 4:10 przy przyroście 3 s = 43 s
    assert g.moves[5].time_spent_ms == 43_000
    assert g.user_color({"derlesrt"}) == "white"
    assert user_result(g.result, "white") == "win"


def test_mixed_file_reports_errors_without_stopping():
    results = list(iter_pgn(fixture_text("mixed.pgn")))
    ok = [r for r in results if r[1] is not None]
    bad = [r for r in results if r[1] is None]
    assert len(ok) == 2
    assert len(bad) == 2
    assert any("Chess960" in (r[2] or "") or "wariant" in (r[2] or "").lower() for r in bad)


def test_moves_hash_ignores_headers():
    a = parse_one(fixture_text("scholar.pgn"))
    b = parse_one(fixture_text("scholar.pgn").replace("Opponent1", "Ktoś").replace("[%clk 0:05:00]", ""))
    assert a.moves_hash == b.moves_hash
    assert a.moves_hash == compute_moves_hash(None, [m.uci for m in a.moves])


def test_chesscom_opening_name_from_eco_url():
    g = parse_one(fixture_text("italian.pgn"))
    assert g.opening_name == "Italian Game Classical Variation"
    assert g.user_color({"de4lesrt"}) == "black"
    assert g.time_class == "rapid"


def test_time_control_classes():
    assert classify_time_control("60") == "bullet"
    assert classify_time_control("180+2") == "blitz"
    assert classify_time_control("600") == "rapid"
    assert classify_time_control("1800+30") == "classical"
    assert classify_time_control("1/86400") == "daily"
