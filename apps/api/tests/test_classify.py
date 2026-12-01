import chess

from app.engine.classify import (
    MoveContext,
    base_classification,
    classify_move,
    creates_hanging_piece,
    detect_phases,
    move_accuracy,
    pv_to_san,
    win_percent_white,
)


def test_win_percent_symmetry_and_mate():
    assert win_percent_white(0, None) == 50
    assert abs(win_percent_white(300, None) + win_percent_white(-300, None) - 100) < 1e-9
    assert win_percent_white(None, 3) == 100 and win_percent_white(None, -2) == 0


def test_thresholds():
    assert base_classification(0, True) == "best"
    assert base_classification(1.5, False) == "excellent"
    assert base_classification(4, False) == "good"
    assert base_classification(8, False) == "inaccuracy"
    assert base_classification(15, False) == "mistake"
    assert base_classification(35, False) == "blunder"


def test_decided_position_is_downgraded():
    cls, _, _ = classify_move(MoveContext("white", win_before=99.5, win_after=96.0, is_best=False))
    assert cls in ("excellent", "good")
    # przegrana w pozycji 60% -> 30% to pełny blunder
    cls, tags, loss = classify_move(MoveContext("white", win_before=60, win_after=30, is_best=False))
    assert cls == "blunder" and loss == 30


def test_missed_win_and_allowed_mate():
    _, tags, _ = classify_move(MoveContext("black", win_before=85, win_after=50, is_best=False))
    assert "missed_win" in tags
    cls, tags, _ = classify_move(MoveContext("black", win_before=45, win_after=0, is_best=False, mate_against_after=1))
    assert cls == "blunder" and "allowed_mate" in tags


def test_hanging_piece_detection():
    board = chess.Board()
    for san in ["e4", "e5", "Nf3"]:
        board.push_san(san)
    # 2... Qh4?? - hetman atakowany przez skoczka f3 i niebroniony
    assert creates_hanging_piece(board.fen(), "d8h4")
    assert not creates_hanging_piece(board.fen(), "b8c6")


def test_phases_monotonic():
    fens = [chess.STARTING_FEN] * 30 + ["8/5k2/8/3K4/8/8/4P3/8 w - - 0 50"] + [chess.STARTING_FEN]
    phases = detect_phases(fens)
    assert phases[0] == "opening" and phases[25] == "middlegame"
    assert phases[30] == "endgame" and phases[31] == "endgame"


def test_pv_to_san_stops_at_illegal_move():
    assert pv_to_san(chess.STARTING_FEN, ["e2e4", "e7e5", "e1e3"]) == ["e4", "e5"]


def test_move_accuracy_bounds():
    assert move_accuracy(0) > 99.9
    assert 0 <= move_accuracy(80) < 5
