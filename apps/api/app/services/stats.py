"""Statystyki do dashboardu. Rankingi zawsze per platforma i tempo - nigdy uśredniane między platformami."""

from __future__ import annotations

from collections import Counter, defaultdict

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import AnalysisJob, Game, GameReport, JobStatus, MoveEval, PlatformAccount, User


def _rate(w: int, d: int, total: int) -> float | None:
    return round(100 * (w + 0.5 * d) / total, 1) if total else None


def dashboard(db: Session, user: User) -> dict:
    uid = user.id
    user_rating = case((Game.user_color == "white", Game.white_rating), else_=Game.black_rating)

    # Historia rankingu z partii rated, per platforma + tempo.
    rows = db.execute(
        select(Game.source, Game.time_class, Game.played_at, user_rating)
        .where(
            Game.user_id == uid,
            Game.user_color.is_not(None),
            Game.rated.is_not(False),
            Game.source != "pgn_import",
            Game.played_at.is_not(None),
        )
        .order_by(Game.played_at)
    ).all()
    history: dict[str, list[dict]] = defaultdict(list)
    for source, tc, played, rating in rows:
        if rating:
            history[f"{source.value}:{tc}"].append({"t": played.isoformat(), "rating": rating})
    # jeden punkt na dzień (ostatni), żeby wykres był czytelny
    rating_history = {}
    current = {}
    for key, pts in history.items():
        by_day: dict[str, dict] = {}
        for p in pts:
            by_day[p["t"][:10]] = {"date": p["t"][:10], "rating": p["rating"]}
        series = list(by_day.values())
        rating_history[key] = series
        platform, tc = key.split(":", 1)
        current[key] = {
            "platform": platform,
            "time_class": tc,
            "rating": series[-1]["rating"],
            "games": len(pts),
            "peak": max(p["rating"] for p in pts),
        }

    # Wyniki ogółem, kolorem, tempem.
    res = db.execute(
        select(Game.source, Game.time_class, Game.user_color, Game.user_result, func.count())
        .where(Game.user_id == uid, Game.user_result.is_not(None))
        .group_by(Game.source, Game.time_class, Game.user_color, Game.user_result)
    ).all()
    agg: dict[str, Counter] = defaultdict(Counter)
    for source, tc, color, result, n in res:
        for key in ("all", f"color:{color}", f"tc:{tc}", f"source:{source.value}"):
            agg[key][result] += n

    def summary(key: str) -> dict:
        c = agg.get(key, Counter())
        total = sum(c.values())
        return {
            "games": total,
            "wins": c["win"],
            "draws": c["draw"],
            "losses": c["loss"],
            "score_pct": _rate(c["win"], c["draw"], total),
        }

    total_games = db.scalar(select(func.count()).select_from(Game).where(Game.user_id == uid)) or 0

    # Jakość gry z raportów (tylko ruchy użytkownika).
    acc_rows = db.execute(
        select(Game.played_at, Game.user_color, GameReport.accuracy_white, GameReport.accuracy_black)
        .join(GameReport, GameReport.game_id == Game.id)
        .where(Game.user_id == uid, Game.user_color.is_not(None))
        .order_by(Game.played_at)
    ).all()
    accs = [(p, w if c == "white" else b) for p, c, w, b in acc_rows if (w if c == "white" else b) is not None]
    avg_acc = round(sum(a for _, a in accs) / len(accs), 1) if accs else None
    recent = [a for _, a in accs[-20:]]
    accuracy_trend = []
    window = 10
    for i in range(len(accs)):
        chunk = [a for _, a in accs[max(0, i - window + 1) : i + 1]]
        if i % max(1, len(accs) // 60) == 0 or i == len(accs) - 1:
            accuracy_trend.append(
                {
                    "date": accs[i][0].date().isoformat() if accs[i][0] else None,
                    "accuracy": round(sum(chunk) / len(chunk), 1),
                }
            )

    # Błędy użytkownika per faza + tagi.
    err_rows = db.execute(
        select(MoveEval.phase, MoveEval.classification, func.count())
        .join(Game, Game.id == MoveEval.game_id)
        .where(Game.user_id == uid, MoveEval.color == Game.user_color)
        .group_by(MoveEval.phase, MoveEval.classification)
    ).all()
    phases: dict[str, Counter] = defaultdict(Counter)
    for phase, cls, n in err_rows:
        phases[phase][cls] += n
    analysed_games = len(acc_rows)
    errors_by_phase = []
    for phase in ("opening", "middlegame", "endgame"):
        c = phases.get(phase, Counter())
        moves = sum(c.values())
        errors_by_phase.append(
            {
                "phase": phase,
                "moves": moves,
                "inaccuracy": c["inaccuracy"],
                "mistake": c["mistake"],
                "blunder": c["blunder"],
                "per_100_moves": round(100 * (c["mistake"] + c["blunder"]) / moves, 1) if moves else None,
            }
        )

    tag_rows = db.execute(
        select(func.unnest(MoveEval.tags).label("tag"), func.count())
        .join(Game, Game.id == MoveEval.game_id)
        .where(Game.user_id == uid, MoveEval.color == Game.user_color)
        .group_by("tag")
        .order_by(func.count().desc())
    ).all()
    top_tags = [{"tag": t, "count": n} for t, n in tag_rows]

    queue = dict(
        db.execute(
            select(AnalysisJob.status, func.count())
            .join(Game, Game.id == AnalysisJob.game_id)
            .where(Game.user_id == uid)
            .group_by(AnalysisJob.status)
        ).all()
    )

    accounts = db.scalars(select(PlatformAccount).where(PlatformAccount.user_id == uid)).all()

    return {
        "target_rating": user.target_rating,
        "accounts": [
            {"platform": a.platform.value, "username": a.username, "last_synced_at": a.last_synced_at} for a in accounts
        ],
        "current_ratings": sorted(current.values(), key=lambda r: -r["games"]),
        "rating_history": rating_history,
        "total_games": total_games,
        "results": {
            "all": summary("all"),
            "white": summary("color:white"),
            "black": summary("color:black"),
            "by_time_class": {k.split(":", 1)[1]: summary(k) for k in agg if k.startswith("tc:")},
            "by_source": {k.split(":", 1)[1]: summary(k) for k in agg if k.startswith("source:")},
        },
        "quality": {
            "analysed_games": analysed_games,
            "avg_accuracy": avg_acc,
            "recent_accuracy": round(sum(recent) / len(recent), 1) if recent else None,
            "accuracy_trend": accuracy_trend,
            "errors_by_phase": errors_by_phase,
            "top_tags": top_tags,
        },
        "analysis_queue": {s.value: queue.get(s, 0) for s in JobStatus},
    }
