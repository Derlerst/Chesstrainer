"""Trener myślenia: pozycje z Twoich błędów, sprawdzanie ruchów silnikiem, podpowiedzi, powtórki SM-2."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta

import chess
from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session

from app.coach.grounding import null_move_fen, san_line
from app.core.config import get_settings
from app.engine.analyzer import EngineSession
from app.engine.classify import creates_hanging_piece, for_color, win_percent_white
from app.engine.motifs import detect_motifs, piece_name_pl, tactical_inventory
from app.models import Game, GameMove, MoveEval, TrainingAttempt, TrainingPosition, User

TRAINABLE = ("mistake", "blunder")


# ---------------------------------------------------------------- tworzenie pozycji


def _difficulty(themes: list[str], solutions: list[dict], tags: list[str]) -> int:
    d = 2
    best_line = solutions[0]["line"] if solutions else []
    if "hanging_piece" in themes and len(best_line) <= 3:
        d -= 1
    if "mate" in themes and len(best_line) <= 1:
        d = 1
    if "hard_to_find" in tags:
        d += 1
    if any(t in themes for t in ("sacrifice", "discovered_attack", "pin")):
        d += 1
    if "positional" in themes:
        d += 1
    if len(solutions) == 1 and len(best_line) >= 5:
        d += 1
    return max(1, min(5, d))


def position_from_eval(game: Game, ev: MoveEval, fen: str, played_uci: str, played_san: str) -> TrainingPosition | None:
    if not ev.best_pv:
        return None
    s = get_settings()
    color = ev.color
    best_win = ev.win_before
    solutions: list[dict] = []
    seen: set[str] = set()
    candidates = [{"pv": ev.best_pv, "win": best_win}]
    for alt in ev.alt_lines or []:
        if not alt.get("pv"):
            continue
        candidates.append({"pv": alt["pv"], "win": for_color(win_percent_white(alt.get("cp"), alt.get("mate")), color)})
    for c in candidates:
        uci = c["pv"][0]
        if uci in seen or uci == played_uci:
            continue
        if c["win"] < best_win - s.training_accept_loss:
            continue
        line = san_line(fen, c["pv"], 8)
        if not line:
            continue
        seen.add(uci)
        solutions.append({"uci": uci, "san": line[0], "win": round(c["win"], 1), "line": line})
    if not solutions:
        return None
    after = chess.Board(fen)
    after.push_uci(played_uci)
    mover_mates = ev.mate_before is not None and (ev.mate_before > 0) == (color == "white")
    themes = detect_motifs(fen, ev.best_pv, mover_mates, ev.phase, ev.tags or [])
    return TrainingPosition(
        user_id=game.user_id,
        game_id=game.id,
        ply=ev.ply,
        fen=fen,
        color=color,
        phase=ev.phase,
        played_uci=played_uci,
        played_san=played_san,
        best_win=round(best_win, 1),
        played_win=round(ev.win_after, 1),
        solutions=solutions,
        refutation=san_line(after.fen(), ev.played_pv, 8),
        themes=themes,
        source_tags=list(ev.tags or []),
        classification=ev.classification,
        difficulty=_difficulty(themes, solutions, ev.tags or []),
    )


def sync_user_positions(db: Session, user_id: uuid.UUID) -> int:
    """Tworzy pozycje treningowe z przeanalizowanych błędów, których jeszcze nie ma. Idempotentne."""
    rows = db.execute(
        select(Game, MoveEval, GameMove)
        .join(MoveEval, MoveEval.game_id == Game.id)
        .join(GameMove, and_(GameMove.game_id == MoveEval.game_id, GameMove.ply == MoveEval.ply))
        .where(
            Game.user_id == user_id,
            MoveEval.color == Game.user_color,
            MoveEval.classification.in_(TRAINABLE) | MoveEval.tags.contains(["missed_win"]),
            ~exists().where(
                TrainingPosition.user_id == user_id,
                TrainingPosition.game_id == MoveEval.game_id,
                TrainingPosition.ply == MoveEval.ply,
            ),
        )
    ).all()
    n = 0
    for game, ev, mv in rows:
        pos = position_from_eval(game, ev, mv.fen_before, mv.uci, mv.san)
        if pos is not None:
            db.add(pos)
            n += 1
    if n:
        db.flush()
    return n


# ---------------------------------------------------------------- fakty z silnika


def ensure_facts(db: Session, pos: TrainingPosition, engine: EngineSession) -> dict:
    """Groźba przeciwnika (silnik po „ruchu pustym”) + szachy, bicia, wiszące figury. Liczone raz."""
    if pos.facts:
        return pos.facts
    s = engine.settings
    facts: dict = {"inventory": tactical_inventory(pos.fen), "threat": None}
    nfen = null_move_fen(pos.fen)
    if nfen is not None:
        line = engine.analyse(db, nfen, s.training_nodes, 1)[0]
        # win% grającego, gdyby przeciwnik mógł zagrać dwa razy z rzędu
        win_if_ignored = for_color(line.win_white, pos.color)
        line_san = san_line(nfen, line.pv, 4)
        if line_san:
            facts["threat"] = {
                "line": line_san,
                "win_if_ignored": round(win_if_ignored, 1),
                "serious": pos.best_win - win_if_ignored >= 15,
            }
    pos.facts = facts
    return facts


def evaluate_move(db: Session, pos: TrainingPosition, uci: str, engine: EngineSession) -> dict:
    """Ocena ruchu wybranego w treningu. Ruch musi być legalny."""
    board = chess.Board(pos.fen)
    try:
        move = chess.Move.from_uci(uci)
    except ValueError as exc:
        raise ValueError("Nieprawidłowy zapis ruchu") from exc
    if not board.is_legal(move):
        raise ValueError("Ruch nielegalny w tej pozycji")
    san = board.san(move)
    s = engine.settings
    sol = next((x for x in pos.solutions if x["uci"] == uci), None)
    if sol is not None:
        return {"uci": uci, "san": san, "win": sol["win"], "loss": 0.0, "correct": True, "reply": None}
    if uci == pos.played_uci:
        win = pos.played_win
        reply = pos.refutation[:4]
    else:
        board.push(move)
        line = engine.analyse(db, board.fen(), s.training_nodes, 1)[0]
        win = round(for_color(line.win_white, pos.color), 1)
        reply = san_line(board.fen(), line.pv, 4)
    loss = round(max(0.0, pos.best_win - win), 1)
    return {
        "uci": uci,
        "san": san,
        "win": win,
        "loss": loss,
        "correct": loss <= s.training_accept_loss,
        "reply": reply or None,
        "hangs_piece": creates_hanging_piece(pos.fen, uci),
    }


# ---------------------------------------------------------------- podpowiedzi


def hint(pos: TrainingPosition, level: int) -> dict:
    facts = pos.facts or {}
    inv = facts.get("inventory") or tactical_inventory(pos.fen)
    if level == 1:
        threat = facts.get("threat")
        items = []
        if inv["in_check"]:
            items.append("Jesteś w szachu: najpierw sprawdź wszystkie sposoby obrony.")
        elif threat and threat["serious"]:
            items.append("Przeciwnik ma poważną groźbę. Zadaj sobie pytanie 1: co by zagrał, gdyby był teraz na ruchu?")
        else:
            items.append("Przeciwnik nie ma teraz poważnej groźby. Masz czas na własną akcję.")
        items.append(f"Masz {len(inv['checks'])} szachów i {len(inv['captures'])} bić. Przejrzyj je wszystkie.")
        if inv["their_hanging"]:
            items.append("Któraś figura przeciwnika jest słabo broniona.")
        if inv["my_hanging"]:
            items.append("Któraś Twoja figura jest słabo broniona.")
        return {"level": 1, "items": items}
    best = chess.Move.from_uci(pos.solutions[0]["uci"])
    board = chess.Board(pos.fen)
    piece = board.piece_at(best.from_square)
    name = piece_name_pl(piece.piece_type) if piece else "figura"
    return {"level": 2, "items": [f"Ruszasz: {name} z pola {chess.square_name(best.from_square)}."]}


# ---------------------------------------------------------------- SM-2 i wynik


def quality_for(solved: bool, tries: int, hints_used: int) -> int:
    if not solved:
        return 1
    if hints_used >= 2:
        return 3
    if tries == 1 and hints_used == 0:
        return 5
    return 4 if (tries <= 2 and hints_used == 0) else 3


def apply_sm2(pos: TrainingPosition, quality: int, now: datetime) -> None:
    if quality < 3:
        pos.repetitions = 0
        pos.interval_days = 1
    else:
        if pos.repetitions == 0:
            pos.interval_days = 1
        elif pos.repetitions == 1:
            pos.interval_days = 3
        else:
            pos.interval_days = round(pos.interval_days * pos.ease, 1)
        pos.repetitions += 1
    pos.ease = max(1.3, pos.ease + 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    pos.due_at = now + timedelta(days=pos.interval_days)


def error_type_for(pos: TrainingPosition, chosen: dict | None, solved: bool, answers: dict) -> str | None:
    if solved:
        return None
    if not (answers.get("threats") or "").strip():
        return "skipped_threat_check"
    if not answers.get("candidates") or len(answers.get("candidates") or []) < 2:
        return "too_few_candidates"
    if chosen and chosen.get("hangs_piece"):
        return "left_piece_hanging"
    if "mate" in pos.themes:
        return "missed_mate"
    threat = (pos.facts or {}).get("threat")
    if threat and threat.get("serious") and "defense" in pos.themes:
        return "ignored_threat"
    if "positional" in pos.themes:
        return "wrong_plan"
    return "calculation"


# ---------------------------------------------------------------- wybór zadania


def user_level(db: Session, user_id: uuid.UUID) -> int:
    recent = db.execute(
        select(TrainingAttempt.solved, TrainingAttempt.difficulty, TrainingAttempt.hints_used)
        .where(TrainingAttempt.user_id == user_id)
        .order_by(TrainingAttempt.created_at.desc())
        .limit(12)
    ).all()
    if len(recent) < 4:
        return 2
    clean = [d for ok, d, h in recent if ok and h == 0]
    rate = len(clean) / len(recent)
    base = round(sum(d for _, d, _ in recent) / len(recent))
    if rate >= 0.75:
        base += 1
    elif rate <= 0.35:
        base -= 1
    return max(1, min(5, base))


def theme_weights(db: Session, user_id: uuid.UUID) -> Counter:
    """Jak często dany motyw pojawia się w Twoich błędach - częstsze motywy dostają więcej zadań."""
    rows = db.execute(
        select(func.unnest(TrainingPosition.themes), func.count())
        .where(TrainingPosition.user_id == user_id)
        .group_by(func.unnest(TrainingPosition.themes))
    ).all()
    return Counter({t: n for t, n in rows})


TACTICAL = ["mate", "fork", "pin", "discovered_attack", "double_attack", "sacrifice", "hanging_piece", "defense"]


def next_position(
    db: Session, user: User, theme: str | None = None, phase: str | None = None, kind: str | None = None
) -> tuple[TrainingPosition | None, dict]:
    """kind: 'tactics' (motyw taktyczny) albo 'positional' (decyzja strategiczna)."""
    now = datetime.now(UTC)
    base = select(TrainingPosition).where(TrainingPosition.user_id == user.id)
    if theme:
        base = base.where(TrainingPosition.themes.contains([theme]))
    if phase:
        base = base.where(TrainingPosition.phase == phase)
    if kind == "tactics":
        base = base.where(TrainingPosition.themes.overlap(TACTICAL))
    elif kind == "positional":
        base = base.where(TrainingPosition.themes.contains(["positional"]))
    due_q = base.where(TrainingPosition.due_at.is_not(None), TrainingPosition.due_at <= now)
    due_count = db.scalar(select(func.count()).select_from(due_q.subquery())) or 0
    new_q = base.where(TrainingPosition.due_at.is_(None))
    new_count = db.scalar(select(func.count()).select_from(new_q.subquery())) or 0
    level = user_level(db, user.id)
    meta = {"due": due_count, "new": new_count, "level": level}

    pos = db.scalar(due_q.order_by(TrainingPosition.due_at).limit(1))
    if pos is not None:
        meta["kind"] = "review"
        return pos, meta

    candidates = db.scalars(
        new_q.join(Game, Game.id == TrainingPosition.game_id).order_by(Game.played_at.desc().nulls_last()).limit(300)
    ).all()
    if not candidates:
        return None, meta
    weights = theme_weights(db, user.id)
    total = sum(weights.values()) or 1

    def score(p: TrainingPosition) -> float:
        share = max((weights[t] / total for t in p.themes if t != "endgame"), default=0.0)
        loss = p.best_win - p.played_win
        fit = 1.0 / (1 + abs(p.difficulty - level))
        return (0.4 + share) * (10 + min(loss, 60)) * fit

    pos = max(candidates, key=score)
    meta["kind"] = "new"
    return pos, meta


def training_stats(db: Session, user_id: uuid.UUID) -> dict:
    now = datetime.now(UTC)
    positions = db.scalars(select(TrainingPosition).where(TrainingPosition.user_id == user_id)).all()
    attempts = db.execute(
        select(TrainingAttempt, TrainingPosition.themes)
        .join(TrainingPosition, TrainingPosition.id == TrainingAttempt.position_id)
        .where(TrainingAttempt.user_id == user_id)
        .order_by(TrainingAttempt.created_at)
    ).all()
    by_theme: dict[str, dict] = {}
    errors: Counter = Counter()
    for att, themes in attempts:
        for t in themes:
            b = by_theme.setdefault(t, {"attempts": 0, "solved": 0, "time_ms": []})
            b["attempts"] += 1
            b["solved"] += int(att.solved)
            if att.time_ms:
                b["time_ms"].append(att.time_ms)
        if att.error_type:
            errors[att.error_type] += 1
    themes_out = {
        t: {
            "attempts": b["attempts"],
            "success_pct": round(100 * b["solved"] / b["attempts"], 1) if b["attempts"] else None,
            "avg_time_s": round(sum(b["time_ms"]) / len(b["time_ms"]) / 1000, 1) if b["time_ms"] else None,
        }
        for t, b in by_theme.items()
    }
    available = Counter(t for p in positions for t in p.themes)
    return {
        "positions": len(positions),
        "due": sum(1 for p in positions if p.due_at is not None and p.due_at <= now),
        "new": sum(1 for p in positions if p.due_at is None),
        "attempts": len(attempts),
        "solved": sum(1 for a, _ in attempts if a.solved),
        "level": user_level(db, user_id),
        "themes": themes_out,
        "available_themes": dict(available.most_common()),
        "error_types": dict(errors.most_common()),
    }
