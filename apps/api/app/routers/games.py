import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.db import get_db
from app.core.deps import current_user
from app.models import AnalysisJob, Game, GameReport, GameSource, JobStatus, MoveEval, User
from app.schemas import GameListItem, GamePage
from app.services.ingest import enqueue_analysis

router = APIRouter(prefix="/api/games", tags=["games"])


def _owned_game(db: Session, user: User, game_id: uuid.UUID, with_moves: bool = False) -> Game:
    q = select(Game).where(Game.id == game_id, Game.user_id == user.id)
    if with_moves:
        q = q.options(selectinload(Game.moves))
    game = db.scalar(q)
    if game is None:
        raise HTTPException(404, "Nie ma takiej partii")
    return game


def _job_status(db: Session, game_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not game_ids:
        return {}
    rows = db.execute(
        select(AnalysisJob.game_id, AnalysisJob.status)
        .where(AnalysisJob.game_id.in_(game_ids))
        .order_by(AnalysisJob.game_id, AnalysisJob.queued_at.desc())
        .distinct(AnalysisJob.game_id)
    ).all()
    return {gid: st.value for gid, st in rows}


def _class_count(report: GameReport | None, color: str | None, cls: str) -> int | None:
    if report is None or color is None:
        return None
    return sum(phase.get(cls, 0) for phase in report.counts.get(color, {}).values())


@router.get("", response_model=GamePage)
def list_games(
    source: GameSource | None = None,
    time_class: str | None = None,
    color: Literal["white", "black"] | None = None,
    result: Literal["win", "draw", "loss"] | None = None,
    rated: bool | None = None,
    q: str | None = Query(default=None, description="przeciwnik lub debiut"),
    analysed: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    query = select(Game, GameReport).outerjoin(GameReport, GameReport.game_id == Game.id).where(Game.user_id == user.id)
    if source:
        query = query.where(Game.source == source)
    if time_class:
        query = query.where(Game.time_class == time_class)
    if color:
        query = query.where(Game.user_color == color)
    if result:
        query = query.where(Game.user_result == result)
    if rated is not None:
        query = query.where(Game.rated.is_(rated))
    if analysed is not None:
        query = query.where(GameReport.game_id.is_not(None) if analysed else GameReport.game_id.is_(None))
    if q:
        like = f"%{q}%"
        query = query.where(
            or_(
                Game.white_name.ilike(like),
                Game.black_name.ilike(like),
                Game.opening_name.ilike(like),
                Game.eco.ilike(like),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(
        query.order_by(Game.played_at.desc().nulls_last(), Game.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    statuses = _job_status(db, [g.id for g, _ in rows])
    items = []
    for g, rep in rows:
        acc = None
        if rep is not None and g.user_color:
            acc = rep.accuracy_white if g.user_color == "white" else rep.accuracy_black
        items.append(
            GameListItem(
                id=g.id,
                source=g.source.value,
                played_at=g.played_at,
                time_class=g.time_class,
                time_control=g.time_control,
                rated=g.rated,
                user_color=g.user_color,
                opponent_name=g.opponent_name,
                opponent_rating=g.opponent_rating,
                user_rating=g.user_rating,
                result=g.result,
                user_result=g.user_result,
                opening_name=g.opening_name,
                eco=g.eco,
                ply_count=g.ply_count,
                accuracy=acc,
                blunders=_class_count(rep, g.user_color, "blunder"),
                mistakes=_class_count(rep, g.user_color, "mistake"),
                analysis_status="done" if rep is not None else statuses.get(g.id),
            )
        )
    return GamePage(items=items, total=total, page=page, page_size=page_size)


@router.get("/{game_id}")
def get_game(game_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    g = _owned_game(db, user, game_id, with_moves=True)
    report = db.get(GameReport, g.id)
    evals = db.scalars(select(MoveEval).where(MoveEval.game_id == g.id).order_by(MoveEval.ply)).all()
    status = _job_status(db, [g.id]).get(g.id)
    return {
        "id": g.id,
        "source": g.source.value,
        "url": g.url,
        "played_at": g.played_at,
        "time_class": g.time_class,
        "time_control": g.time_control,
        "rated": g.rated,
        "user_color": g.user_color,
        "white": {"name": g.white_name, "rating": g.white_rating},
        "black": {"name": g.black_name, "rating": g.black_rating},
        "result": g.result,
        "user_result": g.user_result,
        "termination": g.termination,
        "eco": g.eco,
        "opening_name": g.opening_name,
        "initial_fen": g.initial_fen,
        "pgn": g.pgn,
        "platform_accuracy": g.platform_accuracy,
        "moves": [
            {
                "ply": m.ply,
                "san": m.san,
                "uci": m.uci,
                "fen_before": m.fen_before,
                "clock_ms": m.clock_ms,
                "time_spent_ms": m.time_spent_ms,
            }
            for m in g.moves
        ],
        "analysis_status": "done" if report else status,
        "evals": [
            {
                "ply": e.ply,
                "color": e.color,
                "cp_before": e.cp_before,
                "mate_before": e.mate_before,
                "cp_after": e.cp_after,
                "mate_after": e.mate_after,
                "best_uci": e.best_uci,
                "best_san": e.best_san,
                "best_pv": e.best_pv,
                "played_pv": e.played_pv,
                "alt_lines": e.alt_lines,
                "win_before": e.win_before,
                "win_after": e.win_after,
                "win_loss": e.win_loss,
                "classification": e.classification,
                "phase": e.phase,
                "tags": e.tags,
            }
            for e in evals
        ],
        "report": None
        if report is None
        else {
            "engine_version": report.engine_version,
            "settings": report.settings,
            "accuracy": {"white": report.accuracy_white, "black": report.accuracy_black},
            "acpl": {"white": report.acpl_white, "black": report.acpl_black},
            "counts": report.counts,
            "key_moments": report.key_moments,
            "phase_summary": report.phase_summary,
            "created_at": report.created_at,
        },
    }


@router.post("/{game_id}/analyze")
def analyze_game(game_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    g = _owned_game(db, user, game_id)
    job = enqueue_analysis(db, g.id, priority=0)
    db.commit()
    return {"job_id": job.id, "status": job.status.value}


@router.delete("/{game_id}", status_code=204)
def delete_game(game_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    g = _owned_game(db, user, game_id)
    db.delete(g)
    db.commit()


@router.get("/-/queue")
def queue_status(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(
        select(AnalysisJob.status, func.count())
        .join(Game, Game.id == AnalysisJob.game_id)
        .where(Game.user_id == user.id)
        .group_by(AnalysisJob.status)
    ).all()
    out = {s.value: 0 for s in JobStatus}
    out.update({s.value: n for s, n in rows})
    return out
