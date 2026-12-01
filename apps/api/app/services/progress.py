"""Etap 4: historia postępów, powtarzające się błędy, plan tygodnia, raport tygodniowy.

Wszystkie liczby pochodzą z bazy (oceny Stockfisha w move_evals, dziennik nauki w activity_log).
Claude może najwyżej skomentować gotowy raport - niczego tu nie liczy.
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.content.endgames import EXERCISES, LEVELS
from app.content.middlegame import PRINCIPLES
from app.models import (
    ActivityLog,
    CoachReport,
    EndgameProgress,
    Game,
    GameReport,
    MoveEval,
    RepertoireLine,
    TrainingAttempt,
    TrainingPlan,
    TrainingPosition,
    User,
)
from app.services.training import TACTICAL, user_level

AREAS = ["tactics", "openings", "middlegame", "endgames", "play"]
AREA_LABEL = {
    "tactics": "Taktyka i liczenie",
    "openings": "Debiuty",
    "middlegame": "Gra środkowa",
    "endgames": "Końcówki",
    "play": "Partie i ich analiza",
}
# obszar w dzienniku nauki -> obszar planu
LOG_AREA = {"tactics": "tactics", "positional": "middlegame", "openings": "openings", "endgames": "endgames"}
TACTICAL_TAGS = {"hanging_piece", "missed_mate", "allowed_mate", "missed_win"}
MIN_PER_ITEM = {"tactics": 3, "middlegame": 5, "openings": 2, "endgames": 6}
PLAY_SHARE = 0.2  # partie z dłuższym tempem + przegląd: stały udział, bo ranking rośnie w partiach
MIN_SHARE = 0.08
HORIZON_DAYS = 365


# ---------------------------------------------------------------- czas


def _tz(user: User) -> ZoneInfo:
    try:
        return ZoneInfo(user.timezone or "Europe/Warsaw")
    except Exception:  # noqa: BLE001
        return ZoneInfo("Europe/Warsaw")


def week_start(user: User, at: datetime | None = None) -> date:
    local = (at or datetime.now(UTC)).astimezone(_tz(user)).date()
    return local - timedelta(days=local.weekday())


def week_bounds(user: User, start: date) -> tuple[datetime, datetime]:
    tz = _tz(user)
    a = datetime.combine(start, time.min, tz).astimezone(UTC)
    return a, a + timedelta(days=7)


# ---------------------------------------------------------------- klasyfikacja błędów z partii


def error_bucket(classification: str, phase: str, tags: list[str] | None) -> str | None:
    """Każdy błąd (mistake/blunder) trafia do jednego obszaru: najpierw taktyka, potem faza partii."""
    if classification not in ("mistake", "blunder"):
        return None
    if classification == "blunder" or TACTICAL_TAGS & set(tags or []):
        return "tactics"
    return {"opening": "openings", "middlegame": "middlegame", "endgame": "endgames"}.get(phase)


def _user_moves(db: Session, user_id: uuid.UUID, since: datetime | None = None, until: datetime | None = None):
    q = (
        select(MoveEval.classification, MoveEval.phase, MoveEval.tags, Game.played_at)
        .join(Game, Game.id == MoveEval.game_id)
        .where(Game.user_id == user_id, MoveEval.color == Game.user_color)
    )
    if since is not None:
        q = q.where(Game.played_at >= since)
    if until is not None:
        q = q.where(Game.played_at < until)
    return db.execute(q).all()


def error_profile(
    db: Session, user_id: uuid.UUID, since: datetime | None = None, until: datetime | None = None
) -> dict:
    rows = _user_moves(db, user_id, since, until)
    moves = len(rows)
    buckets: Counter = Counter()
    tags: Counter = Counter()
    blunders = 0
    for cls, phase, tg, _ in rows:
        b = error_bucket(cls, phase, tg)
        if b:
            buckets[b] += 1
            for t in tg or []:
                tags[t] += 1
        blunders += cls == "blunder"
    errors = sum(buckets.values())

    def per100(n: int) -> float | None:
        return round(100 * n / moves, 2) if moves else None

    return {
        "moves": moves,
        "errors": errors,
        "errors_per_100": per100(errors),
        "blunders_per_100": per100(blunders),
        "by_area": {a: buckets[a] for a in ("tactics", "openings", "middlegame", "endgames")},
        "share": {
            a: round(buckets[a] / errors, 3) if errors else 0.0
            for a in ("tactics", "openings", "middlegame", "endgames")
        },
        "tags": dict(tags),
        "per_100_by_area": {a: per100(buckets[a]) for a in ("tactics", "openings", "middlegame", "endgames")},
    }


def training_success(db: Session, user_id: uuid.UUID, since: datetime) -> dict[str, dict]:
    rows = db.execute(
        select(ActivityLog.area, ActivityLog.success, ActivityLog.duration_ms).where(
            ActivityLog.user_id == user_id, ActivityLog.created_at >= since
        )
    ).all()
    out: dict[str, dict] = defaultdict(lambda: {"items": 0, "solved": 0, "minutes": 0.0})
    for area, ok, ms in rows:
        b = out[LOG_AREA.get(area, area)]
        b["items"] += 1
        b["solved"] += int(ok)
        b["minutes"] += (ms or 0) / 60000
    return {
        a: {
            "items": b["items"],
            "success_pct": round(100 * b["solved"] / b["items"], 1) if b["items"] else None,
            "minutes": round(b["minutes"]),
        }
        for a, b in out.items()
    }


# ---------------------------------------------------------------- historia postępów


def history(db: Session, user: User, weeks: int = 26) -> list[dict]:
    """Seria tygodniowa: partie, wynik, dokładność, błędy na 100 ruchów, czas nauki per obszar."""
    current = week_start(user)
    first = current - timedelta(weeks=weeks - 1)
    since, _ = week_bounds(user, first)
    tz = _tz(user)

    def wk(dt: datetime | None) -> date | None:
        if dt is None:
            return None
        d = dt.astimezone(tz).date()
        return d - timedelta(days=d.weekday())

    data: dict[date, dict] = {
        first + timedelta(weeks=i): {
            "games": 0,
            "points": 0.0,
            "acc": [],
            "moves": 0,
            "errors": 0,
            "blunders": 0,
            "minutes": Counter(),
            "items": 0,
            "solved": 0,
        }
        for i in range(weeks)
    }
    games = db.execute(
        select(Game.played_at, Game.user_result, Game.user_color, GameReport.accuracy_white, GameReport.accuracy_black)
        .outerjoin(GameReport, GameReport.game_id == Game.id)
        .where(Game.user_id == user.id, Game.played_at >= since, Game.user_result.is_not(None))
    ).all()
    for played, res, color, aw, ab in games:
        b = data.get(wk(played))
        if b is None:
            continue
        b["games"] += 1
        b["points"] += {"win": 1.0, "draw": 0.5}.get(res, 0.0)
        acc = aw if color == "white" else ab
        if acc is not None:
            b["acc"].append(acc)
    for cls, phase, tags, played in _user_moves(db, user.id, since):
        b = data.get(wk(played))
        if b is None:
            continue
        b["moves"] += 1
        b["errors"] += error_bucket(cls, phase, tags) is not None
        b["blunders"] += cls == "blunder"
    logs = db.execute(
        select(ActivityLog.created_at, ActivityLog.area, ActivityLog.success, ActivityLog.duration_ms).where(
            ActivityLog.user_id == user.id, ActivityLog.created_at >= since
        )
    ).all()
    for created, area, ok, ms in logs:
        b = data.get(wk(created))
        if b is None:
            continue
        b["minutes"][LOG_AREA.get(area, area)] += (ms or 0) / 60000
        b["items"] += 1
        b["solved"] += int(ok)

    out = []
    for start, b in sorted(data.items()):
        out.append(
            {
                "week": start.isoformat(),
                "games": b["games"],
                "score_pct": round(100 * b["points"] / b["games"], 1) if b["games"] else None,
                "accuracy": round(sum(b["acc"]) / len(b["acc"]), 1) if b["acc"] else None,
                "errors_per_100": round(100 * b["errors"] / b["moves"], 2) if b["moves"] else None,
                "blunders_per_100": round(100 * b["blunders"] / b["moves"], 2) if b["moves"] else None,
                "study_minutes": round(sum(b["minutes"].values())),
                "minutes_by_area": {k: round(v) for k, v in b["minutes"].items()},
                "training_success_pct": round(100 * b["solved"] / b["items"], 1) if b["items"] else None,
            }
        )
    return out


# ---------------------------------------------------------------- powtarzające się błędy


MIN_TREND_MOVES = 80  # mniej ruchów w oknie = szum, nie trend
MIN_TREND_ATTEMPTS = 10
MIN_CHECK_ITEMS = 20  # skuteczność w punkcie kontrolnym liczona od 20 zadań


def _trend(recent: float | None, before: float | None) -> str:
    if recent is None or before is None:
        return "no_data"
    if before == 0:
        return "worse" if recent > 0 else "same"
    change = (recent - before) / before
    if change <= -0.15:
        return "better"
    if change >= 0.15:
        return "worse"
    return "same"


def recurring_errors(db: Session, user: User, now: datetime | None = None) -> dict:
    """Ostatnie 4 tygodnie vs 8 tygodni wcześniej: obszary, motywy z partii i błędy myślenia z treningu."""
    now = now or datetime.now(UTC)
    split = now - timedelta(days=28)
    start = split - timedelta(days=56)
    recent = error_profile(db, user.id, split, now)
    before = error_profile(db, user.id, start, split)

    def per100(profile: dict, n: int) -> float | None:
        return round(100 * n / profile["moves"], 2) if profile["moves"] else None

    enough = recent["moves"] >= MIN_TREND_MOVES and before["moves"] >= MIN_TREND_MOVES

    def trend(r: float | None, b: float | None) -> str:
        return _trend(r, b) if enough else "no_data"

    areas = []
    for a in ("tactics", "openings", "middlegame", "endgames"):
        r = per100(recent, recent["by_area"][a])
        b = per100(before, before["by_area"][a])
        areas.append(
            {
                "key": a,
                "label": AREA_LABEL[a],
                "recent": r,
                "before": b,
                "count": recent["by_area"][a],
                "trend": trend(r, b),
            }
        )
    tags = []
    for t in sorted(set(recent["tags"]) | set(before["tags"])):
        r = per100(recent, recent["tags"].get(t, 0))
        b = per100(before, before["tags"].get(t, 0))
        tags.append({"key": t, "recent": r, "before": b, "count": recent["tags"].get(t, 0), "trend": trend(r, b)})
    tags.sort(key=lambda x: -(x["count"] or 0))

    def error_types(since: datetime, until: datetime) -> tuple[Counter, int]:
        rows = db.execute(
            select(TrainingAttempt.error_type).where(
                TrainingAttempt.user_id == user.id,
                TrainingAttempt.created_at >= since,
                TrainingAttempt.created_at < until,
            )
        ).all()
        return Counter(e for (e,) in rows if e), len(rows)

    et_recent, n_recent = error_types(split, now)
    et_before, n_before = error_types(start, split)
    thinking = []
    for e in sorted(set(et_recent) | set(et_before)):
        r = round(100 * et_recent[e] / n_recent, 1) if n_recent else None
        b = round(100 * et_before[e] / n_before, 1) if n_before else None
        ok = n_recent >= MIN_TREND_ATTEMPTS and n_before >= MIN_TREND_ATTEMPTS
        thinking.append(
            {
                "key": e,
                "recent_pct": r,
                "before_pct": b,
                "count": et_recent[e],
                "trend": _trend(r, b) if ok else "no_data",
            }
        )
    thinking.sort(key=lambda x: -x["count"])
    return {
        "window_days": 28,
        "moves_recent": recent["moves"],
        "moves_before": before["moves"],
        "areas": areas,
        "tags": tags,
        "thinking": thinking,
        "attempts_recent": n_recent,
        "enough_data": enough,
        "min_moves": MIN_TREND_MOVES,
    }


# ---------------------------------------------------------------- adaptacja trudności


def endgame_level(db: Session, user_id: uuid.UUID) -> int:
    done = {
        p.exercise_key
        for p in db.scalars(
            select(EndgameProgress).where(EndgameProgress.user_id == user_id, EndgameProgress.successes > 0)
        )
    }
    for lv in LEVELS:
        if any(e["key"] not in done for e in EXERCISES if e["level"] == lv["level"]):
            return lv["level"]
    return LEVELS[-1]["level"]


def new_lines_per_day(db: Session, user_id: uuid.UUID) -> int:
    """Ile nowych linii debiutowych dziennie: zależy od skuteczności ostatnich 20 powtórek."""
    rows = db.execute(
        select(ActivityLog.success)
        .where(ActivityLog.user_id == user_id, ActivityLog.area == "openings")
        .order_by(ActivityLog.created_at.desc())
        .limit(20)
    ).all()
    if len(rows) < 5:
        return 2
    rate = sum(1 for (ok,) in rows if ok) / len(rows)
    return 3 if rate >= 0.8 else 2 if rate >= 0.5 else 1


def new_lines_started_today(db: Session, user: User) -> int:
    day = datetime.now(UTC).astimezone(_tz(user)).date()
    day_start = datetime.combine(day, time.min, _tz(user)).astimezone(UTC)
    today = db.execute(
        select(ActivityLog.ref)
        .where(ActivityLog.user_id == user.id, ActivityLog.area == "openings", ActivityLog.created_at >= day_start)
        .distinct()
    ).all()
    refs = {r for (r,) in today}
    if not refs:
        return 0
    earlier = db.execute(
        select(ActivityLog.ref)
        .where(
            ActivityLog.user_id == user.id,
            ActivityLog.area == "openings",
            ActivityLog.created_at < day_start,
            ActivityLog.ref.in_(refs),
        )
        .distinct()
    ).all()
    return len(refs - {r for (r,) in earlier})


def adaptive(db: Session, user: User) -> dict:
    return {
        "tactics_level": user_level(db, user.id),
        "endgame_level": endgame_level(db, user.id),
        "new_lines_per_day": new_lines_per_day(db, user.id),
    }


# ---------------------------------------------------------------- plan tygodnia


def _main_rating(db: Session, user_id: uuid.UUID) -> dict | None:
    """Seria z największą liczbą partii (platforma + tempo) - rankingi platform nie są porównywalne."""
    rows = db.execute(
        select(Game.source, Game.time_class, func.count())
        .where(Game.user_id == user_id, Game.source != "pgn_import", Game.rated.is_not(False))
        .group_by(Game.source, Game.time_class)
        .order_by(func.count().desc())
    ).all()
    if not rows:
        return None
    source, tc, _ = rows[0]
    last = db.execute(
        select(Game.user_color, Game.white_rating, Game.black_rating)
        .where(Game.user_id == user_id, Game.source == source, Game.time_class == tc, Game.played_at.is_not(None))
        .order_by(Game.played_at.desc())
        .limit(1)
    ).first()
    if last is None:
        return None
    rating = last[1] if last[0] == "white" else last[2]
    return {"platform": source.value, "time_class": tc, "rating": rating} if rating else None


def plan_inputs(db: Session, user: User) -> dict:
    now = datetime.now(UTC)
    profile = error_profile(db, user.id, now - timedelta(days=60))
    if profile["moves"] < 150:  # za mało świeżych partii: bierzemy całą historię
        profile = error_profile(db, user.id)
    train = training_success(db, user.id, now - timedelta(days=30))
    lines = db.scalars(select(RepertoireLine).where(RepertoireLine.user_id == user.id)).all()
    main = [ln for ln in lines if ln.kind == "main" and ln.enabled]
    due_lines = sum(1 for ln in lines if ln.enabled and ln.due_at is not None and ln.due_at <= now)
    flagged = [ln for ln in lines if ln.priority_reason and ln.due_at is not None and ln.due_at <= now]
    due_positions = (
        db.scalar(
            select(func.count())
            .select_from(TrainingPosition)
            .where(TrainingPosition.user_id == user.id, TrainingPosition.due_at <= now)
        )
        or 0
    )

    def available(*conds) -> int:
        q = select(func.count()).select_from(TrainingPosition).where(TrainingPosition.user_id == user.id, *conds)
        ready = (TrainingPosition.due_at.is_(None)) | (TrainingPosition.due_at <= now + timedelta(days=7))
        return db.scalar(q.where(ready)) or 0

    return {
        "available_positions": {
            "tactics": available(TrainingPosition.themes.overlap(TACTICAL)),
            "middlegame": available(TrainingPosition.themes.contains(["positional"])),
        },
        "errors": profile,
        "training": train,
        "adaptive": adaptive(db, user),
        "repertoire": {
            "main_lines": len(main),
            "main_learned": sum(1 for ln in main if ln.successes > 0),
            "due": due_lines,
            "flagged_from_games": [{"name": ln.name, "reason": ln.priority_reason} for ln in flagged[:3]],
        },
        "due_positions": due_positions,
        "main_rating": _main_rating(db, user.id),
    }


def _weakness(inputs: dict) -> dict[str, float]:
    share = inputs["errors"]["share"]
    no_games = inputs["errors"]["errors"] == 0
    out = {}
    for a in ("tactics", "openings", "middlegame", "endgames"):
        s = share.get(a, 0.0) if not no_games else 0.25
        t = inputs["training"].get(a)
        deficit = 1 - t["success_pct"] / 100 if t and t["items"] >= 5 and t["success_pct"] is not None else 0.4
        out[a] = round(0.75 * s + 0.25 * deficit, 3)
    rep = inputs["repertoire"]
    if rep["main_lines"] and rep["main_learned"] < rep["main_lines"] / 2:
        out["openings"] = round(out["openings"] + 0.05, 3)  # repertuar jeszcze nie opanowany
    return out


def _allocate(weekly_minutes: int, weakness: dict[str, float]) -> dict[str, int]:
    play = round(weekly_minutes * PLAY_SHARE)
    rest = weekly_minutes - play
    floor = round(weekly_minutes * MIN_SHARE)
    free = rest - floor * len(weakness)
    total = sum(weakness.values()) or 1
    mins = {a: floor + free * w / total for a, w in weakness.items()}
    rounded = {a: int(5 * round(m / 5)) for a, m in mins.items()}
    rounded["play"] = weekly_minutes - sum(rounded.values())
    return rounded


def _reason(area: str, inputs: dict) -> str:
    e = inputs["errors"]
    t = inputs["training"].get("middlegame" if area == "middlegame" else area)
    parts = []
    if area != "play" and e["errors"]:
        parts.append(
            f"{round(100 * e['share'][area])}% Twoich błędów w partiach ({e['by_area'][area]} z {e['errors']})"
        )
    if t and t["items"]:
        parts.append(f"skuteczność w ćwiczeniach {t['success_pct']}% ({t['items']} zadań w 30 dni)")
    if area == "openings":
        rep = inputs["repertoire"]
        parts.append(f"główne linie opanowane: {rep['main_learned']}/{rep['main_lines']}")
    if area == "play":
        parts.append("ranking rośnie w partiach; dłuższe tempo daje czas na schemat myślenia")
    return "; ".join(parts) or "za mało danych - start od podstaw"


def _tasks(area: str, minutes: int, inputs: dict, week: date) -> list[str]:
    ad = inputs["adaptive"]
    if area == "tactics":
        avail = inputs.get("available_positions", {}).get("tactics", 0)
        n = min(max(1, minutes // MIN_PER_ITEM["tactics"]), avail)
        due = inputs["due_positions"]
        if n == 0:
            t = ["Brak pozycji taktycznych z Twoich partii - zagraj i zsynchronizuj partie; Stockfish je wygeneruje."]
        else:
            t = [f"{n} pozycji z Twoich partii (Trening, filtr Taktyka), poziom {ad['tactics_level']}/5."]
        if 0 < n < minutes // MIN_PER_ITEM["tactics"]:
            t.append("To wszystkie dostępne w tym tygodniu - resztę czasu przeznacz na partie i ich analizę.")
        if due:
            t.append(f"Najpierw {min(due, n)} powtórek, które mają termin.")
        t.append("W każdej pozycji pełny schemat: groźby, szachy/bicia, 2-3 kandydatów, odpowiedź przeciwnika.")
        return t
    if area == "openings":
        rep = inputs["repertoire"]
        t = []
        for f in rep["flagged_from_games"]:
            t.append(f"{f['name']}: {f['reason']}")
        t.append(f"Powtórki linii ({rep['due']} ma termin), potem nowe: maks. {ad['new_lines_per_day']} dziennie.")
        return t
    if area == "middlegame":
        n = min(
            max(1, minutes // MIN_PER_ITEM["middlegame"]), inputs.get("available_positions", {}).get("middlegame", 0)
        )
        p = PRINCIPLES[(week.isocalendar().week) % len(PRINCIPLES)]
        return [
            f"Zasada tygodnia: {p['title']}. Pytanie kontrolne: {p['question']}",
            f"{n} decyzji pozycyjnych z Twoich partii (Gra środkowa) z pisemnym planem."
            if n
            else "Na razie brak pozycji pozycyjnych z Twoich partii: przejrzyj gry środkowe ostatnich przegranych.",
        ]
    if area == "endgames":
        lv = ad["endgame_level"]
        title = next(level["title"] for level in LEVELS if level["level"] == lv)
        n = max(1, minutes // MIN_PER_ITEM["endgames"])
        return [f"Końcówki, poziom {lv} ({title}): {n} prób, bez podpowiedzi przy drugim podejściu."]
    games = max(1, minutes // 40)
    return [
        f"{games} partie w tempie min. 15+10 (rapid), nie blitz.",
        "Po każdej przegranej: Analiza partii i przejrzenie 3 najważniejszych momentów, zanim zagrasz następną.",
    ]


def build_plan(db: Session, user: User, start: date | None = None) -> TrainingPlan:
    start = start or week_start(user)
    weekly_minutes = int(round((user.weekly_hours or 8) * 60))
    inputs = plan_inputs(db, user)
    weakness = _weakness(inputs)
    minutes = _allocate(weekly_minutes, weakness)
    areas = []
    for a in AREAS:
        areas.append(
            {
                "area": a,
                "label": AREA_LABEL[a],
                "minutes": minutes[a],
                "weakness": weakness.get(a),
                "reason": _reason(a, inputs),
                "tasks": _tasks(a, minutes[a], inputs, start),
            }
        )
    areas.sort(key=lambda x: (x["area"] == "play", -x["minutes"]))
    if user.plan_started_at is None:
        user.plan_started_at = datetime.now(UTC)
        inputs["baseline"] = True
    plan = db.scalar(select(TrainingPlan).where(TrainingPlan.user_id == user.id, TrainingPlan.week_start == start))
    if plan is None:
        plan = TrainingPlan(user_id=user.id, week_start=start)
        db.add(plan)
    plan.weekly_minutes = weekly_minutes
    plan.areas = areas
    plan.inputs = inputs
    db.flush()
    return plan


def current_plan(db: Session, user: User) -> TrainingPlan:
    plan = db.scalar(
        select(TrainingPlan).where(TrainingPlan.user_id == user.id, TrainingPlan.week_start == week_start(user))
    )
    return plan or build_plan(db, user)


def plan_progress(db: Session, user: User, plan: TrainingPlan) -> dict:
    a, b = week_bounds(user, plan.week_start)
    rows = db.execute(
        select(ActivityLog.area, func.sum(ActivityLog.duration_ms), func.count())
        .where(ActivityLog.user_id == user.id, ActivityLog.created_at >= a, ActivityLog.created_at < b)
        .group_by(ActivityLog.area)
    ).all()
    done: Counter = Counter()
    items: Counter = Counter()
    for area, ms, n in rows:
        done[LOG_AREA.get(area, area)] += (ms or 0) / 60000
        items[LOG_AREA.get(area, area)] += n
    games = (
        db.scalar(
            select(func.count())
            .select_from(Game)
            .where(Game.user_id == user.id, Game.played_at >= a, Game.played_at < b)
        )
        or 0
    )
    return {
        "minutes": {k: round(v) for k, v in done.items()},
        "items": dict(items),
        "games": games,
        "total_minutes": round(sum(done.values())),
    }


def plan_out(db: Session, user: User, plan: TrainingPlan) -> dict:
    return {
        "id": plan.id,
        "week_start": plan.week_start.isoformat(),
        "weekly_minutes": plan.weekly_minutes,
        "weekly_hours": user.weekly_hours,
        "areas": plan.areas,
        "inputs": {k: plan.inputs.get(k) for k in ("main_rating", "adaptive", "errors")},
        "progress": plan_progress(db, user, plan),
        "created_at": plan.created_at,
    }


# ---------------------------------------------------------------- plan 12-miesięczny i punkt kontrolny


def baseline_plan(db: Session, user: User) -> TrainingPlan | None:
    return db.scalar(
        select(TrainingPlan).where(TrainingPlan.user_id == user.id).order_by(TrainingPlan.week_start).limit(1)
    )


def roadmap(db: Session, user: User) -> dict:
    """Kamienie milowe względem stanu z pierwszego planu. Ranking orientacyjnie, liniowo do celu."""
    base = baseline_plan(db, user)
    if base is None or user.plan_started_at is None:
        return {"started": None}
    started = user.plan_started_at
    elapsed = (datetime.now(UTC) - started).days
    b_err = base.inputs["errors"]
    rating = base.inputs.get("main_rating")
    now_profile = error_profile(db, user.id, datetime.now(UTC) - timedelta(days=28))
    rep = plan_inputs(db, user)["repertoire"]
    train = training_success(db, user.id, datetime.now(UTC) - timedelta(days=28))
    tactics = train.get("tactics") or {}
    tactics_pct = tactics.get("success_pct") if tactics.get("items", 0) >= MIN_CHECK_ITEMS else None
    checkpoint = date(started.year + (started.month > 4), 4, 30)
    ck_days = (checkpoint - started.date()).days

    def rating_at(days: int) -> int | None:
        if not rating:
            return None
        frac = min(1.0, days / HORIZON_DAYS)
        return int(round(rating["rating"] + (user.target_rating - rating["rating"]) * frac, -1))

    target_blunders = round(b_err["blunders_per_100"] * 0.5, 2) if b_err.get("blunders_per_100") else None
    current_main = _main_rating(db, user.id)
    criteria = [
        {
            "label": "Podstawki na 100 ruchów: o połowę mniej niż na starcie",
            "start": b_err.get("blunders_per_100"),
            "target": target_blunders,
            "now": now_profile["blunders_per_100"],
            "met": bool(
                target_blunders is not None
                and now_profile["blunders_per_100"] is not None
                and now_profile["blunders_per_100"] <= target_blunders
            ),
        },
        {
            "label": f"Skuteczność w taktyce min. 70% na poziomie 3/5 lub wyżej (min. {MIN_CHECK_ITEMS} zadań w 4 tyg.)",
            "start": None,
            "target": 70,
            "now": tactics_pct,
            "met": bool((tactics_pct or 0) >= 70 and user_level(db, user.id) >= 3),
        },
        {
            "label": "Końcówki: poziomy 1-4 ukończone",
            "start": None,
            "target": 5,
            "now": endgame_level(db, user.id),
            "met": endgame_level(db, user.id) >= 5,
        },
        {
            "label": "Repertuar: 80% głównych linii opanowanych",
            "start": None,
            "target": round(0.8 * rep["main_lines"]),
            "now": rep["main_learned"],
            "met": rep["main_lines"] > 0 and rep["main_learned"] >= 0.8 * rep["main_lines"],
        },
    ]
    if rating:
        criteria.append(
            {
                "label": f"Ranking {rating['platform']} {rating['time_class']} (orientacyjnie, liniowo do {user.target_rating})",
                "start": rating["rating"],
                "target": rating_at(ck_days),
                "now": current_main["rating"]
                if current_main
                and current_main["platform"] == rating["platform"]
                and current_main["time_class"] == rating["time_class"]
                else None,
                "met": False,
            }
        )
        criteria[-1]["met"] = bool(criteria[-1]["now"] and criteria[-1]["now"] >= criteria[-1]["target"])
    quarters = []
    for q, focus in enumerate(
        [
            "Taktyka i schemat myślenia: koniec z oddawaniem figur, repertuar główny, końcówki 1-4.",
            "Liczenie wariantów i plany w grze środkowej; końcówki wieżowe; poboczne linie repertuaru.",
            "Realizacja przewagi i obrona; dłuższe partie z pełną analizą; rozbudowa repertuaru.",
            "Stabilizacja: turniejowe tempo, przygotowanie do konkretnych przeciwników, słabe punkty z raportów.",
        ]
    ):
        end = started.date() + timedelta(days=round(HORIZON_DAYS * (q + 1) / 4))
        quarters.append(
            {
                "quarter": q + 1,
                "until": end.isoformat(),
                "focus": focus,
                "rating": rating_at((end - started.date()).days),
            }
        )
    return {
        "started": started.date().isoformat(),
        "elapsed_days": elapsed,
        "horizon_days": HORIZON_DAYS,
        "target_rating": user.target_rating,
        "checkpoint": {"date": checkpoint.isoformat(), "criteria": criteria},
        "quarters": quarters,
    }


# ---------------------------------------------------------------- raport tygodniowy


def weekly_facts(db: Session, user: User, start: date) -> dict:
    a, b = week_bounds(user, start)
    pa, _ = week_bounds(user, start - timedelta(weeks=1))
    cur = error_profile(db, user.id, a, b)
    prev = error_profile(db, user.id, pa, a)

    def results(since: datetime, until: datetime) -> dict:
        rows = db.execute(
            select(Game.user_result, func.count())
            .where(Game.user_id == user.id, Game.played_at >= since, Game.played_at < until)
            .group_by(Game.user_result)
        ).all()
        c = Counter({r: n for r, n in rows if r})
        n = sum(c.values())
        return {
            "games": n,
            "wins": c["win"],
            "draws": c["draw"],
            "losses": c["loss"],
            "score_pct": round(100 * (c["win"] + 0.5 * c["draw"]) / n, 1) if n else None,
        }

    def accuracy(since: datetime, until: datetime) -> float | None:
        rows = db.execute(
            select(Game.user_color, GameReport.accuracy_white, GameReport.accuracy_black)
            .join(GameReport, GameReport.game_id == Game.id)
            .where(Game.user_id == user.id, Game.played_at >= since, Game.played_at < until)
        ).all()
        vals = [w if c == "white" else bl for c, w, bl in rows if (w if c == "white" else bl) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None

    plan = db.scalar(select(TrainingPlan).where(TrainingPlan.user_id == user.id, TrainingPlan.week_start == start))
    progress = plan_progress(db, user, plan) if plan else None
    planned = {x["area"]: x["minutes"] for x in plan.areas} if plan else {}
    study = training_success(db, user.id, a)
    study = {k: v for k, v in study.items()}  # od początku tygodnia (bez górnej granicy - raport po tygodniu)
    rating_changes = []
    rows = db.execute(
        select(Game.source, Game.time_class, Game.played_at, Game.user_color, Game.white_rating, Game.black_rating)
        .where(
            Game.user_id == user.id,
            Game.played_at >= a,
            Game.played_at < b,
            Game.source != "pgn_import",
            Game.rated.is_not(False),
        )
        .order_by(Game.played_at)
    ).all()
    series: dict[str, list[int]] = defaultdict(list)
    for src, tc, _, color, w, bl in rows:
        r = w if color == "white" else bl
        if r:
            series[f"{src.value}:{tc}"].append(r)
    for key, vals in series.items():
        platform, tc = key.split(":", 1)
        rating_changes.append(
            {"platform": platform, "time_class": tc, "first": vals[0], "last": vals[-1], "games": len(vals)}
        )
    return {
        "week_start": start.isoformat(),
        "results": results(a, b),
        "results_prev": results(pa, a),
        "accuracy": accuracy(a, b),
        "accuracy_prev": accuracy(pa, a),
        "errors": {k: cur[k] for k in ("moves", "errors_per_100", "blunders_per_100", "by_area")},
        "errors_prev": {k: prev[k] for k in ("moves", "errors_per_100", "blunders_per_100", "by_area")},
        "rating_changes": rating_changes,
        "planned_minutes": planned,
        "done_minutes": progress["minutes"] if progress else {},
        "done_total": progress["total_minutes"] if progress else 0,
        "planned_total": plan.weekly_minutes if plan else None,
        "training": study,
    }


def weekly_highlights(f: dict) -> list[str]:
    """Wnioski z reguł - rzeczowo, bez pochwał za samo uczestnictwo."""
    out = []
    r, rp = f["results"], f["results_prev"]
    if r["games"] == 0:
        out.append("Brak partii w tym tygodniu. Bez partii nie sprawdzisz, czy trening przenosi się na grę.")
    else:
        out.append(
            f"Partie: {r['games']} ({r['wins']}W/{r['draws']}R/{r['losses']}P), wynik {r['score_pct']}%"
            + (f" (tydzień wcześniej {rp['score_pct']}%)." if rp["games"] else ".")
        )
    e, ep = f["errors"], f["errors_prev"]
    if e["moves"] and ep["moves"] and e["blunders_per_100"] is not None and ep["blunders_per_100"] is not None:
        if e["blunders_per_100"] > ep["blunders_per_100"]:
            out.append(
                f"Podstawki: {e['blunders_per_100']} na 100 ruchów, więcej niż tydzień wcześniej ({ep['blunders_per_100']}). "
                "Sprawdzaj przed każdym ruchem, co zostaje bez obrony."
            )
        else:
            out.append(
                f"Podstawki: {e['blunders_per_100']} na 100 ruchów (tydzień wcześniej {ep['blunders_per_100']})."
            )
    if e["moves"]:
        worst = max(e["by_area"], key=lambda k: e["by_area"][k])
        if e["by_area"][worst]:
            out.append(f"Najwięcej błędów: {AREA_LABEL[worst].lower()} ({e['by_area'][worst]}).")
    if f["planned_total"]:
        pct = round(100 * f["done_total"] / f["planned_total"])
        out.append(f"Plan nauki wykonany w {pct}% ({f['done_total']} z {f['planned_total']} min).")
        missed = [
            AREA_LABEL[a]
            for a, m in f["planned_minutes"].items()
            if a != "play" and m >= 30 and f["done_minutes"].get(a, 0) < m / 3
        ]
        if missed:
            out.append("Zaniedbane obszary: " + ", ".join(missed) + ".")
    for rc in f["rating_changes"]:
        diff = rc["last"] - rc["first"]
        out.append(
            f"Ranking {rc['platform']} {rc['time_class']}: {rc['first']} -> {rc['last']} ({diff:+d}, {rc['games']} partii)."
        )
    return out


def make_weekly_report(db: Session, user: User, start: date) -> CoachReport:
    facts = weekly_facts(db, user, start)
    content = {"highlights": weekly_highlights(facts)}
    existing = db.scalar(
        select(CoachReport).where(
            CoachReport.user_id == user.id,
            CoachReport.kind == "weekly",
            CoachReport.facts["week_start"].astext == start.isoformat(),
        )
    )
    if existing:
        existing.facts, existing.content = facts, {**existing.content, **content}
        db.flush()
        return existing
    rep = CoachReport(user_id=user.id, kind="weekly", model="rules", facts=facts, content=content)
    db.add(rep)
    db.flush()
    return rep


def weekly_tick(db: Session, user: User) -> bool:
    """Wywoływane przez workera: raport za zakończony tydzień + plan na bieżący. Idempotentne."""
    if user.plan_started_at is None:
        return False
    current = week_start(user)
    last = current - timedelta(weeks=1)
    changed = False
    has_report = db.scalar(
        select(CoachReport.id).where(
            CoachReport.user_id == user.id,
            CoachReport.kind == "weekly",
            CoachReport.facts["week_start"].astext == last.isoformat(),
        )
    )
    if not has_report and user.plan_started_at.date() < current:
        make_weekly_report(db, user, last)
        changed = True
    if not db.scalar(
        select(TrainingPlan.id).where(TrainingPlan.user_id == user.id, TrainingPlan.week_start == current)
    ):
        build_plan(db, user, current)
        changed = True
    return changed
