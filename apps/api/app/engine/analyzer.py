"""Analiza partii Stockfishem: dwa przebiegi, klasyfikacja, raport."""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from statistics import harmonic_mean, mean

import chess
import chess.engine
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.engine.classify import (
    CLASS_ORDER,
    MoveContext,
    classify_move,
    creates_hanging_piece,
    detect_phases,
    fen_key,
    for_color,
    move_accuracy,
    pv_to_san,
    win_percent_white,
)
from app.models import Game, GameReport, MoveEval, PositionEval

log = logging.getLogger(__name__)


@dataclass
class Line:
    cp: int | None
    mate: int | None
    pv: list[str] = field(default_factory=list)

    @property
    def win_white(self) -> float:
        return win_percent_white(self.cp, self.mate)

    def as_dict(self) -> dict:
        return {"cp": self.cp, "mate": self.mate, "pv": self.pv}


class EngineSession:
    """Długożyjący proces Stockfisha z cache ewaluacji w bazie."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.engine: chess.engine.SimpleEngine | None = None
        self.version = "unknown"

    def __enter__(self) -> EngineSession:
        self.engine = chess.engine.SimpleEngine.popen_uci(self.settings.stockfish_path)
        self.engine.configure({"Threads": self.settings.engine_threads, "Hash": self.settings.engine_hash_mb})
        self.version = self.engine.id.get("name", "Stockfish")
        return self

    def __exit__(self, *exc) -> None:
        if self.engine:
            self.engine.quit()

    def analyse(self, db: Session | None, fen: str, nodes: int, multipv: int) -> list[Line]:
        board = chess.Board(fen)
        terminal = _terminal_line(board)
        if terminal is not None:
            return [terminal]
        key = fen_key(fen)
        if db is not None:
            cached = db.get(PositionEval, (key, nodes, multipv, self.version))
            if cached:
                return [Line(**line) for line in cached.lines]
        assert self.engine is not None
        infos = self.engine.analyse(board, chess.engine.Limit(nodes=nodes), multipv=multipv)
        if isinstance(infos, dict):
            infos = [infos]
        lines: list[Line] = []
        for info in infos:
            score = info.get("score")
            if score is None:
                continue
            white = score.white()
            lines.append(
                Line(
                    cp=white.score() if not white.is_mate() else None,
                    mate=white.mate() if white.is_mate() else None,
                    pv=[m.uci() for m in info.get("pv", [])],
                )
            )
        if db is not None and lines:
            db.merge(
                PositionEval(
                    fen_key=key,
                    nodes=nodes,
                    multipv=multipv,
                    engine_version=self.version,
                    lines=[line.as_dict() for line in lines],
                )
            )
        return lines


def _terminal_line(board: chess.Board) -> Line | None:
    if board.is_checkmate():
        # strona na ruchu jest zamatowana
        return Line(cp=None, mate=-1 if board.turn == chess.WHITE else 1, pv=[])
    if board.is_stalemate() or board.is_insufficient_material():
        return Line(cp=0, mate=None, pv=[])
    return None


def _mover_mate(line: Line, color: str) -> int | None:
    """Mat z perspektywy grającego: >0 grający matuje, <0 grający jest matowany."""
    if line.mate is None:
        return None
    return line.mate if color == "white" else -line.mate


def _base_time_ms(tc: str | None) -> int | None:
    if not tc:
        return None
    m = re.fullmatch(r"(\d+)(?:\+\d+)?", tc)
    return int(m.group(1)) * 1000 if m else None


@dataclass
class _Ply:
    ply: int
    color: str
    fen_before: str
    uci: str
    san: str
    clock_ms: int | None


def analyse_game(db: Session, game: Game, session: EngineSession) -> GameReport:
    s = session.settings
    plies = [
        _Ply(
            m.ply,
            "white" if chess.Board(m.fen_before).turn == chess.WHITE else "black",
            m.fen_before,
            m.uci,
            m.san,
            m.clock_ms,
        )
        for m in game.moves
    ]
    if not plies:
        raise ValueError("Partia bez ruchów")
    final_board = chess.Board(plies[-1].fen_before)
    final_board.push_uci(plies[-1].uci)
    fens = [p.fen_before for p in plies] + [final_board.fen()]

    # Przebieg 1: cała partia, MultiPV 1.
    evals = [session.analyse(db, fen, s.engine_nodes_pass1, 1)[0] for fen in fens]
    phases = detect_phases([p.fen_before for p in plies])
    base_ms = _base_time_ms(game.time_control)

    def build(i: int, before: Line, after: Line, alts: list[Line] | None) -> tuple[MoveContext, Line, Line]:
        p = plies[i]
        best_uci = before.pv[0] if before.pv else None
        is_best = best_uci == p.uci
        win_before = for_color(before.win_white, p.color)
        win_after = for_color(after.win_white, p.color)
        if is_best:
            win_after = max(win_after, win_before)  # szum silnika nie może karać za najlepszy ruch
        gap = None
        if alts and len(alts) >= 2:
            gap = for_color(alts[0].win_white, p.color) - for_color(alts[1].win_white, p.color)
        opp_mate = _mover_mate(after, "black" if p.color == "white" else "white")
        ctx = MoveContext(
            color=p.color,
            win_before=win_before,
            win_after=win_after,
            is_best=is_best,
            mover_mate_before=_mover_mate(before, p.color),
            mover_mate_after=_mover_mate(after, p.color),
            mate_against_after=opp_mate,
            second_line_gap=gap,
            new_hanging_piece=False,
            clock_fraction=(p.clock_ms / base_ms) if (p.clock_ms is not None and base_ms) else None,
        )
        return ctx, before, after

    results: list[dict] = []
    for i in range(len(plies)):
        ctx, before, after = build(i, evals[i], evals[i + 1], None)
        cls, tags, loss = classify_move(ctx)
        results.append(
            {"ctx": ctx, "before": before, "after": after, "alts": None, "cls": cls, "tags": tags, "loss": loss}
        )

    # Przebieg 2: momenty krytyczne, głębiej i z MultiPV.
    for i, p in enumerate(plies):
        r = results[i]
        critical = CLASS_ORDER.index(r["cls"]) >= CLASS_ORDER.index("inaccuracy") or "missed_win" in r["tags"]
        if not critical:
            continue
        alts = session.analyse(db, p.fen_before, s.engine_nodes_pass2, s.engine_multipv_pass2)
        after = session.analyse(db, fens[i + 1], s.engine_nodes_pass2, 1)[0]
        before = alts[0]
        ctx, before, after = build(i, before, after, alts)
        ctx.new_hanging_piece = (
            creates_hanging_piece(p.fen_before, p.uci)
            and bool(after.pv)
            and chess.Board(fens[i + 1]).is_capture(chess.Move.from_uci(after.pv[0]))
        )
        cls, tags, loss = classify_move(ctx)
        results[i] = {
            "ctx": ctx,
            "before": before,
            "after": after,
            "alts": alts,
            "cls": cls,
            "tags": tags,
            "loss": loss,
        }

    # Zapis ocen ruchów.
    db.execute(delete(MoveEval).where(MoveEval.game_id == game.id))
    for i, p in enumerate(plies):
        r = results[i]
        before: Line = r["before"]
        after: Line = r["after"]
        best_uci = before.pv[0] if before.pv else None
        best_san = pv_to_san(p.fen_before, [best_uci])[0] if best_uci and pv_to_san(p.fen_before, [best_uci]) else None
        db.add(
            MoveEval(
                game_id=game.id,
                ply=p.ply,
                color=p.color,
                cp_before=before.cp,
                mate_before=before.mate,
                cp_after=after.cp,
                mate_after=after.mate,
                best_uci=best_uci,
                best_san=best_san,
                best_pv=before.pv[:12] or None,
                played_pv=after.pv[:12] or None,
                alt_lines=[a.as_dict() for a in r["alts"]] if r["alts"] else None,
                win_before=round(r["ctx"].win_before, 2),
                win_after=round(r["ctx"].win_after, 2),
                win_loss=round(r["loss"], 2),
                classification=r["cls"],
                phase=phases[i],
                tags=r["tags"],
            )
        )

    report = _build_report(game, plies, results, phases, session, evals)
    db.execute(delete(GameReport).where(GameReport.game_id == game.id))
    db.add(report)
    db.flush()
    return report


def _cp_loss(before: Line, after: Line, color: str) -> float:
    def cp(line: Line) -> float:
        if line.mate is not None:
            return 1000.0 if line.mate > 0 else -1000.0
        return float(max(-1000, min(1000, line.cp or 0)))

    sign = 1 if color == "white" else -1
    return max(0.0, sign * (cp(before) - cp(after)))


def _build_report(game, plies, results, phases, session: EngineSession, evals) -> GameReport:
    counts: dict = {c: {} for c in ("white", "black")}
    acc: dict[str, list[float]] = {"white": [], "black": []}
    cpl: dict[str, list[float]] = {"white": [], "black": []}
    phase_moves: dict = {c: {} for c in ("white", "black")}

    for i, p in enumerate(plies):
        r = results[i]
        color = p.color
        ph = phases[i]
        counts[color].setdefault(ph, {}).setdefault(r["cls"], 0)
        counts[color][ph][r["cls"]] += 1
        a = move_accuracy(r["loss"])
        acc[color].append(a)
        cpl[color].append(_cp_loss(r["before"], r["after"], color))
        pm = phase_moves[color].setdefault(ph, {"moves": 0, "acc": [], "loss": []})
        pm["moves"] += 1
        pm["acc"].append(a)
        pm["loss"].append(r["loss"])

    phase_summary: dict = {}
    for color in ("white", "black"):
        phase_summary[color] = {}
        for ph, pm in phase_moves[color].items():
            c = counts[color].get(ph, {})
            phase_summary[color][ph] = {
                "moves": pm["moves"],
                "accuracy": round(mean(pm["acc"]), 1),
                "avg_win_loss": round(mean(pm["loss"]), 2),
                "inaccuracies": c.get("inaccuracy", 0),
                "mistakes": c.get("mistake", 0),
                "blunders": c.get("blunder", 0),
            }

    user_color = game.user_color
    candidates = [
        (i, results[i])
        for i, p in enumerate(plies)
        if (user_color is None or p.color == user_color) and results[i]["cls"] in ("mistake", "blunder")
    ]
    candidates.sort(key=lambda x: x[1]["loss"], reverse=True)
    key_moments = []
    for i, r in candidates[:3]:
        p = plies[i]
        before: Line = r["before"]
        after: Line = r["after"]
        board_after = chess.Board(p.fen_before)
        board_after.push_uci(p.uci)
        key_moments.append(
            {
                "ply": p.ply,
                "move_number": (p.ply + 1) // 2,
                "color": p.color,
                "fen": p.fen_before,
                "played": p.san,
                "best": pv_to_san(p.fen_before, before.pv[:1])[0] if before.pv else None,
                "best_line": pv_to_san(p.fen_before, before.pv, 8),
                "refutation": pv_to_san(board_after.fen(), after.pv, 8),
                "classification": r["cls"],
                "tags": r["tags"],
                "phase": phases[i],
                "win_before": round(r["ctx"].win_before, 1),
                "win_after": round(r["ctx"].win_after, 1),
            }
        )

    def avg(xs: list[float]) -> float | None:
        return round(mean(xs), 1) if xs else None

    def game_accuracy(xs: list[float]) -> float | None:
        # Średnia arytmetyczna zawyża wynik (większość ruchów to ~100%). Jak Lichess łączymy ją ze średnią
        # harmoniczną, która mocno karze pojedyncze poważne błędy.
        if not xs:
            return None
        return round((mean(xs) + harmonic_mean([max(x, 1.0) for x in xs])) / 2, 1)

    s = session.settings
    return GameReport(
        game_id=game.id,
        engine_version=session.version,
        settings={
            "nodes_pass1": s.engine_nodes_pass1,
            "nodes_pass2": s.engine_nodes_pass2,
            "multipv_pass2": s.engine_multipv_pass2,
            "threads": s.engine_threads,
            "hash_mb": s.engine_hash_mb,
        },
        accuracy_white=game_accuracy(acc["white"]),
        accuracy_black=game_accuracy(acc["black"]),
        acpl_white=avg(cpl["white"]),
        acpl_black=avg(cpl["black"]),
        counts=counts,
        key_moments=key_moments,
        phase_summary=phase_summary,
    )


def eval_series(db: Session, game_id: uuid.UUID) -> list[dict]:
    rows = db.scalars(select(MoveEval).where(MoveEval.game_id == game_id).order_by(MoveEval.ply)).all()
    return [{"ply": r.ply, "cp": r.cp_after, "mate": r.mate_after} for r in rows]
