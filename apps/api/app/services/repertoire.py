"""Repertuar debiutowy: zasiew z treści, drzewo pozycji, drill z powtórkami i porównanie z Twoimi partiami."""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime

import chess
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.content.openings import CONTENT_VERSION, OPENINGS
from app.engine.classify import fen_key
from app.models import Game, RepertoireLine, User
from app.services.training import apply_sm2

STANDARD_START = chess.STARTING_FEN


def san_to_uci(moves: list[str]) -> list[str]:
    board = chess.Board()
    out = []
    for san in moves:
        move = board.parse_san(san)  # ValueError przy nielegalnym ruchu
        out.append(move.uci())
        board.push(move)
    return out


def opening_by_key() -> dict[str, dict]:
    return {o["key"]: o for o in OPENINGS}


def seed_repertoire(db: Session, user_id: uuid.UUID) -> int:
    """Dodaje brakujące linie i aktualizuje treść zmienionych (stan powtórek zostaje). Idempotentne."""
    existing = {r.line_key: r for r in db.scalars(select(RepertoireLine).where(RepertoireLine.user_id == user_id))}
    added = 0
    for op in OPENINGS:
        for line in op["lines"]:
            sans = line["moves"].split()
            row = existing.get(line["key"])
            if row is None:
                # ON CONFLICT: dwa równoległe żądania (np. lista + ćwiczenie) nie wywalą się na unikalności
                res = db.execute(
                    insert(RepertoireLine)
                    .values(
                        id=uuid.uuid4(),
                        user_id=user_id,
                        opening_key=op["key"],
                        line_key=line["key"],
                        color=op["color"],
                        name=line["name"],
                        kind=line["kind"],
                        moves_san=sans,
                        moves_uci=san_to_uci(sans),
                        comment=line.get("comment"),
                        content_version=CONTENT_VERSION,
                    )
                    .on_conflict_do_nothing(constraint="uq_repertoire_user_line")
                )
                if res.rowcount:
                    added += 1
            elif row.content_version < CONTENT_VERSION:
                row.name, row.kind, row.comment = line["name"], line["kind"], line.get("comment")
                row.moves_san, row.moves_uci = sans, san_to_uci(sans)
                row.content_version = CONTENT_VERSION
    return added


# ---------------------------------------------------------------- drzewo repertuaru


@dataclass
class Node:
    ours: dict[str, set[uuid.UUID]] = field(default_factory=lambda: defaultdict(set))  # uci -> linie
    theirs: dict[str, set[uuid.UUID]] = field(default_factory=lambda: defaultdict(set))
    san: dict[str, str] = field(default_factory=dict)


def build_tree(lines: list[RepertoireLine], color: str) -> dict[str, Node]:
    tree: dict[str, Node] = {}
    me = chess.WHITE if color == "white" else chess.BLACK
    for line in lines:
        if line.color != color or not line.enabled:
            continue
        board = chess.Board()
        for uci, san in zip(line.moves_uci, line.moves_san, strict=True):
            node = tree.setdefault(fen_key(board.fen()), Node())
            (node.ours if board.turn == me else node.theirs)[uci].add(line.id)
            node.san[uci] = san
            board.push_uci(uci)
    return tree


def compare_game(game: Game, tree: dict[str, Node]) -> dict:
    """Przejście partii po drzewie repertuaru. Zwraca, gdzie partia wyszła z repertuaru i dlaczego."""
    me = chess.WHITE if game.user_color == "white" else chess.BLACK
    board = chess.Board()
    lines_seen: set[uuid.UUID] = set()
    my_moves_in_book = 0
    for mv in game.moves:
        node = tree.get(fen_key(board.fen()))
        if node is None:
            return {"kind": "end_of_book", "ply": mv.ply, "book_moves": my_moves_in_book, "lines": lines_seen}
        mine = board.turn == me
        branch = node.ours if mine else node.theirs
        if mv.uci in branch:
            lines_seen = set(branch[mv.uci])
            my_moves_in_book += int(mine)
            board.push_uci(mv.uci)
            continue
        expected = [node.san[u] for u in branch]
        candidates = {lid for ids in branch.values() for lid in ids}
        return {
            "kind": "my_deviation" if mine else "opponent_novelty",
            "ply": mv.ply,
            "played": mv.san,
            "expected": expected,
            "fen": board.fen(),
            "book_moves": my_moves_in_book,
            "lines": candidates if mine else (lines_seen or candidates),
        }
    return {"kind": "end_of_game", "ply": len(game.moves), "book_moves": my_moves_in_book, "lines": lines_seen}


def _move_label(ply: int, san: str) -> str:
    return f"{(ply + 1) // 2}{'.' if ply % 2 == 1 else '...'} {san}"


def flag_deviation(db: Session, game: Game) -> RepertoireLine | None:
    """Po analizie partii: jeśli odszedłeś od repertuaru, ta linia wraca do powtórki od razu."""
    if game.user_color is None or (game.initial_fen and game.initial_fen != STANDARD_START):
        return None
    lines = db.scalars(select(RepertoireLine).where(RepertoireLine.user_id == game.user_id)).all()
    if not lines:
        return None
    res = compare_game(game, build_tree(list(lines), game.user_color))
    if res["kind"] != "my_deviation":
        return None
    target = next((line for line in lines if line.id in res["lines"]), None)
    if target is None:
        return None
    target.due_at = datetime.now(UTC)
    target.priority_reason = (
        f"W partii z {game.opponent_name or 'przeciwnikiem'} zagrałeś {_move_label(res['ply'], res['played'])}, "
        f"w repertuarze: {', '.join(res['expected'])}"
    )
    return target


def repertoire_report(db: Session, user: User, limit_games: int = 300) -> dict:
    lines = list(db.scalars(select(RepertoireLine).where(RepertoireLine.user_id == user.id)))
    by_id = {line.id: line for line in lines}
    trees = {c: build_tree(lines, c) for c in ("white", "black")}
    games = db.scalars(
        select(Game)
        .options(selectinload(Game.moves))
        .where(Game.user_id == user.id, Game.user_color.is_not(None))
        .order_by(Game.played_at.desc().nulls_last())
        .limit(limit_games)
    ).all()
    openings = opening_by_key()
    per_opening: dict[str, dict] = {}
    deviations, novelties = [], Counter()
    novelty_example: dict[tuple, dict] = {}
    outside = 0
    for g in games:
        if g.initial_fen and g.initial_fen != STANDARD_START:
            continue
        res = compare_game(g, trees[g.user_color])
        line_ids = res["lines"]
        early = res["kind"] in ("my_deviation", "opponent_novelty") and res["ply"] <= 2
        if not line_ids or early:
            outside += 1
            if res["kind"] == "my_deviation":
                deviations.append(_dev_row(g, res, by_id))
            continue
        op_key = by_id[next(iter(line_ids))].opening_key
        st = per_opening.setdefault(op_key, {"games": 0, "win": 0, "draw": 0, "loss": 0, "book_moves": []})
        st["games"] += 1
        if g.user_result:
            st[g.user_result] += 1
        st["book_moves"].append(res["book_moves"])
        if res["kind"] == "my_deviation":
            deviations.append(_dev_row(g, res, by_id))
        elif res["kind"] == "opponent_novelty":
            k = (fen_key(res["fen"]), res["played"])
            novelties[k] += 1
            novelty_example.setdefault(
                k,
                {
                    "opening": openings[op_key]["name"],
                    "move": _move_label(res["ply"], res["played"]),
                    "fen": res["fen"],
                    "known": res["expected"],
                    "game_id": g.id,
                },
            )
    return {
        "games_checked": len(games),
        "outside_repertoire": outside,
        "openings": [
            {
                "key": k,
                "name": openings[k]["name"],
                "color": openings[k]["color"],
                "games": v["games"],
                "score_pct": round(100 * (v["win"] + 0.5 * v["draw"]) / v["games"], 1) if v["games"] else None,
                "avg_book_moves": round(sum(v["book_moves"]) / len(v["book_moves"]), 1),
            }
            for k, v in sorted(per_opening.items(), key=lambda kv: -kv[1]["games"])
        ],
        "deviations": deviations[:25],
        "opponent_novelties": [{**novelty_example[k], "count": n} for k, n in novelties.most_common(10)],
    }


def _dev_row(g: Game, res: dict, by_id: dict) -> dict:
    names = sorted({by_id[i].name for i in res["lines"] if i in by_id})
    return {
        "game_id": g.id,
        "played_at": g.played_at,
        "opponent": g.opponent_name,
        "result": g.user_result,
        "color": g.user_color,
        "ply": res["ply"],
        "move": _move_label(res["ply"], res["played"]),
        "expected": res["expected"],
        "lines": names[:3],
    }


# ---------------------------------------------------------------- drill


def next_line(
    db: Session, user_id: uuid.UUID, color: str | None = None, opening: str | None = None, allow_new: bool = True
) -> RepertoireLine | None:
    """Najpierw powtórki z terminem; nowe linie tylko gdy dzienny limit (adaptacja) na to pozwala."""
    q = select(RepertoireLine).where(RepertoireLine.user_id == user_id, RepertoireLine.enabled.is_(True))
    if color:
        q = q.where(RepertoireLine.color == color)
    if opening:
        q = q.where(RepertoireLine.opening_key == opening)
    now = datetime.now(UTC)
    due = db.scalar(q.where(RepertoireLine.due_at <= now).order_by(RepertoireLine.due_at).limit(1))
    if due is not None:
        return due
    if not allow_new:
        return None
    kind_order = {"main": 0, "trap": 1, "sideline": 2}
    new = db.scalars(q.where(RepertoireLine.due_at.is_(None))).all()
    if new:
        return min(new, key=lambda r: (kind_order.get(r.kind, 3), r.created_at, r.line_key))
    return None


def record_drill(line: RepertoireLine, mistakes: int, mistake_ply: int | None) -> int:
    quality = 5 if mistakes == 0 else 3 if mistakes == 1 else 1
    now = datetime.now(UTC)
    apply_sm2(line, quality, now)
    line.attempts += 1
    line.successes += int(mistakes == 0)
    line.last_mistake_ply = mistake_ply
    line.last_attempt_at = now
    if mistakes == 0:
        line.priority_reason = None
    return quality
