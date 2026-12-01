"""Trener AI: wyjaśnienia błędów, komentarz do próby w treningu, diagnoza gracza.

Każda funkcja buduje słownik faktów z bazy (Stockfish + python-chess), wysyła go do Claude
i sprawdza, czy odpowiedź nie zawiera ruchów spoza tych faktów.
"""

from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.coach.grounding import allowed_set, board_ascii, fen_after, move_number_label, san_line, validate_moves
from app.coach.llm import CoachLLM, LLMResult
from app.coach.prompts import DIAGNOSIS_SCHEMA, EXPLANATION_SCHEMA, FEEDBACK_SCHEMA, SELF_REPORTED_PROBLEMS, SYSTEM
from app.engine.classify import for_color, win_percent_white
from app.engine.motifs import detect_motifs, tactical_inventory
from app.models import (
    CoachReport,
    Game,
    GameMove,
    GameReport,
    MoveEval,
    MoveExplanation,
    TrainingAttempt,
    TrainingPosition,
    User,
)
from app.services.stats import dashboard
from app.services.training import training_stats

log = logging.getLogger(__name__)

EXPLAINABLE = ("inaccuracy", "mistake", "blunder")


class CoachValidationError(Exception):
    """Odpowiedź zawierała ruchy, których nie było w danych - odrzucona."""


class NotEnoughData(Exception):
    pass


def generate_grounded(llm: CoachLLM, task: str, facts: dict, schema: dict, allowed: set[str]) -> LLMResult:
    data = json.dumps(facts, ensure_ascii=False, indent=1)
    prompt = (
        f"{task}\n\nDane (jedyne źródło ruchów i ocen):\n```json\n{data}\n```"
        f"\n\nDozwolone ruchy (SAN): {', '.join(sorted(allowed)) or 'brak'}"
    )
    result = llm.generate(SYSTEM, prompt, schema)
    bad = validate_moves(result.data, allowed)
    if not bad:
        return result
    log.info("coach response used moves outside data: %s; retrying", bad)
    retry = (
        prompt + f"\n\nUWAGA: poprzednia wersja odpowiedzi zawierała ruchy spoza danych: {', '.join(bad)}. "
        "Napisz odpowiedź jeszcze raz, używając wyłącznie dozwolonych ruchów, każdy w [[...]]."
    )
    result = llm.generate(SYSTEM, retry, schema)
    bad = validate_moves(result.data, allowed)
    if bad:
        raise CoachValidationError(f"Trener użył ruchów spoza analizy silnika: {', '.join(bad)}")
    return result


# ---------------------------------------------------------------- wyjaśnienie błędu


def _alt_lines(fen: str, color: str, alt_lines: list | None) -> list[dict]:
    out = []
    for alt in alt_lines or []:
        line = san_line(fen, alt.get("pv"), 6)
        if line:
            out.append(
                {"line": line, "win_pct": round(for_color(win_percent_white(alt.get("cp"), alt.get("mate")), color), 1)}
            )
    return out


def explanation_facts(game: Game, ev: MoveEval, mv: GameMove) -> tuple[dict, set[str]]:
    fen = mv.fen_before
    after = fen_after(fen, mv.uci)
    best_line = san_line(fen, ev.best_pv, 8)
    refutation = san_line(after, ev.played_pv, 8)
    alts = _alt_lines(fen, ev.color, ev.alt_lines)
    inv = tactical_inventory(fen)
    mover_mates = ev.mate_before is not None and (ev.mate_before > 0) == (ev.color == "white")
    facts = {
        "moment": f"ruch {move_number_label(fen)} {mv.san}",
        "side_to_move": "białe" if ev.color == "white" else "czarne",
        "player_is_this_side": game.user_color == ev.color,
        "phase": ev.phase,
        "classification": ev.classification,
        "tags": ev.tags,
        "fen": fen,
        "board": board_ascii(fen),
        "played": mv.san,
        "best_move": best_line[0] if best_line else None,
        "best_line": best_line,
        "opponent_reply_after_played": refutation,
        "alternatives": alts,
        "win_pct_before": ev.win_before,
        "win_pct_after_played": ev.win_after,
        "motifs_of_best_move": detect_motifs(fen, ev.best_pv or [], mover_mates, ev.phase, ev.tags or []),
        "checks_available": inv["checks"],
        "captures_available": inv["captures"],
        "my_weak_pieces_before": inv["my_hanging"],
        "opponent_weak_pieces_before": inv["their_hanging"],
        "time_spent_s": round(mv.time_spent_ms / 1000, 1) if mv.time_spent_ms is not None else None,
        "clock_left_s": round(mv.clock_ms / 1000) if mv.clock_ms is not None else None,
        "opening": game.opening_name,
        "time_class": game.time_class,
    }
    allowed = allowed_set([mv.san], best_line, refutation, *[a["line"] for a in alts], inv["checks"], inv["captures"])
    return facts, allowed


def explain_move(db: Session, llm: CoachLLM, game: Game, ply: int, refresh: bool = False) -> MoveExplanation:
    cached = db.get(MoveExplanation, (game.id, ply))
    if cached and not refresh:
        return cached
    ev = db.get(MoveEval, (game.id, ply))
    mv = db.get(GameMove, (game.id, ply))
    if ev is None or mv is None:
        raise NotEnoughData("Ten ruch nie jest jeszcze przeanalizowany")
    if ev.classification not in EXPLAINABLE:
        raise NotEnoughData("Wyjaśniam tylko niedokładności, błędy i podstawki")
    facts, allowed = explanation_facts(game, ev, mv)
    task = (
        "Wyjaśnij zawodnikowi ten ruch z jego partii. Wyjaśnij, dlaczego zagrany ruch jest słabszy, co dawał ruch "
        "najlepszy, jak w tej pozycji powinien przebiegać proces myślenia (kroki schematu) i jaka jest lekcja. "
        "Oprzyj się na wariantach z danych: pokaż konsekwencje zagranego ruchu (odpowiedź przeciwnika) "
        "i ideę najlepszego. Jeśli `player_is_this_side` jest false, to ruch przeciwnika - opisz, czego "
        "zawodnik może się z niego nauczyć."
    )
    result = generate_grounded(llm, task, facts, EXPLANATION_SCHEMA, allowed)
    if cached:
        db.delete(cached)
        db.flush()
    exp = MoveExplanation(game_id=game.id, ply=ply, model=result.model, facts=facts, content=result.data)
    db.add(exp)
    db.flush()
    return exp


# ---------------------------------------------------------------- komentarz do próby


def feedback_facts(pos: TrainingPosition, attempt: TrainingAttempt) -> tuple[dict, set[str]]:
    answers = attempt.answers or {}
    facts_pos = pos.facts or {}
    threat = facts_pos.get("threat")
    inv = facts_pos.get("inventory") or tactical_inventory(pos.fen)
    candidates = answers.get("candidates_eval") or []
    chosen = answers.get("chosen_eval")
    facts = {
        "side_to_move": "białe" if pos.color == "white" else "czarne",
        "phase": pos.phase,
        "fen": pos.fen,
        "board": board_ascii(pos.fen),
        "motifs_of_solution": pos.themes,
        "solutions": [{"line": s["line"], "win_pct": s["win"]} for s in pos.solutions],
        "opponent_threat": threat,
        "checks_available": inv["checks"],
        "captures_available": inv["captures"],
        "in_game_played": pos.played_san,
        "in_game_reply": pos.refutation[:6],
        "in_game_win_pct_after": pos.played_win,
        "player_answers": {
            "threats": answers.get("threats", ""),
            "candidates": [
                {
                    "move": c["san"],
                    "win_pct": c.get("win"),
                    "engine_reply": c.get("reply"),
                    "acceptable": c.get("correct"),
                }
                for c in candidates
            ],
            "chosen": chosen and {"move": chosen["san"], "win_pct": chosen["win"], "acceptable": chosen["correct"]},
            "plan": answers.get("plan", ""),
            "evaluation": answers.get("evaluation", ""),
        },
        "result": {
            "solved": attempt.solved,
            "tries": attempt.tries,
            "hints_used": attempt.hints_used,
            "time_s": round((attempt.time_ms or 0) / 1000),
            "error_type": attempt.error_type,
        },
    }
    lines = [s["line"] for s in pos.solutions] + [pos.refutation, [pos.played_san], inv["checks"], inv["captures"]]
    if threat:
        lines.append(threat["line"])
    for c in candidates:
        lines.append([c["san"]] + (c.get("reply") or []))
    if chosen:
        lines.append([chosen["san"]] + (chosen.get("reply") or []))
    return facts, allowed_set(*lines)


def attempt_feedback(db: Session, llm: CoachLLM, pos: TrainingPosition, attempt: TrainingAttempt) -> dict:
    if attempt.feedback:
        return attempt.feedback
    facts, allowed = feedback_facts(pos, attempt)
    task = (
        "Zawodnik rozwiązał (albo nie) pozycję z własnej partii. Oceń jego proces myślenia, nie tylko wynik: "
        "czy poprawnie odczytał groźbę przeciwnika (porównaj z `opponent_threat`), czy jego lista kandydatów "
        "zawierała ruchy forsujące i rozwiązanie, czy policzył odpowiedź przeciwnika na swój ruch, czy plan ma sens. "
        "Wskaż najważniejszy błąd w procesie i 2-3 konkretne polecenia na następną pozycję. Jeśli rozwiązał "
        "bez podpowiedzi, za pierwszym razem i z sensownym uzasadnieniem, powiedz to krótko i bez przesady."
    )
    result = generate_grounded(llm, task, facts, FEEDBACK_SCHEMA, allowed)
    attempt.feedback = {**result.data, "model": result.model}
    db.flush()
    return attempt.feedback


# ---------------------------------------------------------------- diagnoza


def diagnosis_facts(db: Session, user: User) -> tuple[dict, set[str], set[str]]:
    dash = dashboard(db, user)
    if (dash["quality"]["analysed_games"] or 0) < 3:
        raise NotEnoughData("Potrzebuję co najmniej 3 przeanalizowanych partii, żeby postawić diagnozę")
    reports = db.execute(
        select(Game, GameReport)
        .join(GameReport, GameReport.game_id == Game.id)
        .where(Game.user_id == user.id, Game.user_color.is_not(None))
        .order_by(Game.played_at.desc().nulls_last())
        .limit(25)
    ).all()
    moments, lines, refs = [], [], set()
    for game, rep in reports:
        for km in rep.key_moments[:2]:
            ref = f"{game.id}:{km['ply']}"
            refs.add(ref)
            moments.append(
                {
                    "ref": ref,
                    "result": game.user_result,
                    "time_class": game.time_class,
                    "opening": game.opening_name,
                    "move": f"{km['move_number']}{'.' if km['color'] == 'white' else '...'} {km['played']}",
                    "best_line": km["best_line"][:5],
                    "opponent_reply": km["refutation"][:5],
                    "classification": km["classification"],
                    "phase": km["phase"],
                    "tags": km["tags"],
                    "win_pct_before": km["win_before"],
                    "win_pct_after": km["win_after"],
                }
            )
            lines += [[km["played"]], km["best_line"][:5], km["refutation"][:5]]
    phase_acc: dict[str, list[float]] = {}
    for game, rep in reports:
        for ph, v in (rep.phase_summary.get(game.user_color) or {}).items():
            phase_acc.setdefault(ph, []).append(v["accuracy"])
    q = dash["quality"]
    facts = {
        "self_reported_problems": SELF_REPORTED_PROBLEMS,
        "current_ratings": dash["current_ratings"],
        "target_rating": dash["target_rating"],
        "results": dash["results"],
        "analysed_games": q["analysed_games"],
        "avg_accuracy": q["avg_accuracy"],
        "recent_accuracy_last20": q["recent_accuracy"],
        "errors_by_phase": q["errors_by_phase"],
        "phase_accuracy_recent": {k: round(sum(v) / len(v), 1) for k, v in phase_acc.items()},
        "error_tags": q["top_tags"],
        "training": training_stats(db, user.id),
        "key_moments": moments,
    }
    return facts, allowed_set(*lines), refs


def make_diagnosis(db: Session, llm: CoachLLM, user: User) -> CoachReport:
    facts, allowed, refs = diagnosis_facts(db, user)
    task = (
        "Postaw diagnozę zawodnika na podstawie danych. Wskaż 3 najważniejsze błędy (z dowodem liczbowym "
        "albo przykładem z `key_moments`; w `game_ref` wpisz `ref` przykładu albo pusty tekst), powtarzające się "
        "schematy, największą słabość i co trenować w następnej kolejności (2-4 obszary, `share_pct` sumuje się "
        "do 100; więcej czasu na najsłabsze obszary). Zweryfikuj każdy problem z `self_reported_problems`: "
        "potwierdzony, częściowo, niepotwierdzony albo brak danych - z dowodem. Pamiętaj, że rankingi "
        "różnych platform nie są porównywalne. Horyzont planu: 12 miesięcy do 1800."
    )
    result = generate_grounded(llm, task, facts, DIAGNOSIS_SCHEMA, allowed)
    content = result.data
    for err in content.get("top_errors", []):
        if err.get("game_ref") not in refs:
            err["game_ref"] = ""
    report = CoachReport(user_id=user.id, kind="diagnosis", model=result.model, facts=facts, content=content)
    db.add(report)
    db.flush()
    return report
