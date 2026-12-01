"""Model danych. Ewaluacje zawsze z perspektywy białych (cp > 0 = lepiej dla białych)."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


class Platform(str, enum.Enum):
    chesscom = "chesscom"
    lichess = "lichess"


class GameSource(str, enum.Enum):
    chesscom = "chesscom"
    lichess = "lichess"
    pgn_import = "pgn_import"


class JobStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class SyncStatus(str, enum.Enum):
    running = "running"
    ok = "ok"
    error = "error"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str | None] = mapped_column(String(100))
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Warsaw")
    target_rating: Mapped[int] = mapped_column(Integer, default=1800)
    weekly_hours: Mapped[float] = mapped_column(Float, default=8, server_default="8")
    plan_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserSession(Base):
    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlatformAccount(Base):
    __tablename__ = "platform_accounts"
    __table_args__ = (UniqueConstraint("user_id", "platform", "username"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    platform: Mapped[Platform] = mapped_column(Enum(Platform, name="platform"))
    username: Mapped[str] = mapped_column(String(64))
    platform_user_id: Mapped[str | None] = mapped_column(String(64))
    profile: Mapped[dict | None] = mapped_column(JSONB)
    oauth_token_enc: Mapped[str | None] = mapped_column(Text)  # zarezerwowane na OAuth Lichess (Etap 2+)
    auto_sync: Mapped[bool] = mapped_column(Boolean, default=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sync_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChesscomArchive(Base):
    __tablename__ = "chesscom_archives"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("platform_accounts.id", ondelete="CASCADE"), primary_key=True
    )
    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # YYYY-MM
    url: Mapped[str] = mapped_column(Text)
    etag: Mapped[str | None] = mapped_column(String(255))
    last_modified: Mapped[str | None] = mapped_column(String(64))
    game_count: Mapped[int] = mapped_column(Integer, default=0)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SyncRun(Base):
    __tablename__ = "sync_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("platform_accounts.id", ondelete="CASCADE"), index=True)
    trigger: Mapped[str] = mapped_column(String(16))  # manual / auto / initial
    status: Mapped[SyncStatus] = mapped_column(Enum(SyncStatus, name="sync_status"), default=SyncStatus.running)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched: Mapped[int] = mapped_column(Integer, default=0)
    inserted: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    http_status: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str | None] = mapped_column(String(255))
    total: Mapped[int] = mapped_column(Integer, default=0)
    inserted: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    invalid: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Game(Base):
    __tablename__ = "games"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_games_source_external"),
        UniqueConstraint("user_id", "moves_hash", name="uq_games_user_moves"),
        Index("ix_games_user_played", "user_id", "played_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform_accounts.id", ondelete="SET NULL"), index=True
    )
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))
    source: Mapped[GameSource] = mapped_column(Enum(GameSource, name="game_source"))
    external_id: Mapped[str | None] = mapped_column(String(128))
    url: Mapped[str | None] = mapped_column(Text)
    played_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    time_class: Mapped[str | None] = mapped_column(String(16))  # bullet/blitz/rapid/classical/daily
    time_control: Mapped[str | None] = mapped_column(String(32))
    rated: Mapped[bool | None] = mapped_column(Boolean)
    variant: Mapped[str] = mapped_column(String(32), default="standard")
    user_color: Mapped[str | None] = mapped_column(String(5))  # white / black / None (nieznany)
    white_name: Mapped[str | None] = mapped_column(String(64))
    black_name: Mapped[str | None] = mapped_column(String(64))
    white_rating: Mapped[int | None] = mapped_column(Integer)
    black_rating: Mapped[int | None] = mapped_column(Integer)
    result: Mapped[str] = mapped_column(String(8))  # 1-0 / 0-1 / 1/2-1/2 / *
    user_result: Mapped[str | None] = mapped_column(String(4))  # win / draw / loss
    termination: Mapped[str | None] = mapped_column(String(64))
    eco: Mapped[str | None] = mapped_column(String(8))
    opening_name: Mapped[str | None] = mapped_column(String(200))
    initial_fen: Mapped[str | None] = mapped_column(String(100))
    ply_count: Mapped[int] = mapped_column(Integer, default=0)
    moves_hash: Mapped[str] = mapped_column(String(64))
    pgn: Mapped[str] = mapped_column(Text)
    platform_accuracy: Mapped[dict | None] = mapped_column(JSONB)
    raw: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    moves: Mapped[list[GameMove]] = relationship(
        back_populates="game", order_by="GameMove.ply", cascade="all, delete-orphan"
    )

    @property
    def user_rating(self) -> int | None:
        if self.user_color == "white":
            return self.white_rating
        if self.user_color == "black":
            return self.black_rating
        return None

    @property
    def opponent_rating(self) -> int | None:
        if self.user_color == "white":
            return self.black_rating
        if self.user_color == "black":
            return self.white_rating
        return None

    @property
    def opponent_name(self) -> str | None:
        if self.user_color == "white":
            return self.black_name
        if self.user_color == "black":
            return self.white_name
        return None


class GameMove(Base):
    __tablename__ = "game_moves"

    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), primary_key=True)
    ply: Mapped[int] = mapped_column(SmallInteger, primary_key=True)  # 1 = pierwszy ruch białych
    san: Mapped[str] = mapped_column(String(16))
    uci: Mapped[str] = mapped_column(String(8))
    fen_before: Mapped[str] = mapped_column(String(100))
    clock_ms: Mapped[int | None] = mapped_column(BigInteger)
    time_spent_ms: Mapped[int | None] = mapped_column(BigInteger)

    game: Mapped[Game] = relationship(back_populates="moves")


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"
    __table_args__ = (Index("ix_jobs_status_priority", "status", "priority", "queued_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    priority: Mapped[int] = mapped_column(Integer, default=100)  # mniejsza = wcześniej
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus, name="job_status"), default=JobStatus.queued)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    engine_settings: Mapped[dict | None] = mapped_column(JSONB)
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


class PositionEval(Base):
    __tablename__ = "position_evals"

    fen_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    nodes: Mapped[int] = mapped_column(Integer, primary_key=True)
    multipv: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    engine_version: Mapped[str] = mapped_column(String(64), primary_key=True)
    lines: Mapped[list] = mapped_column(JSONB)  # [{cp, mate, pv:[uci...]}], perspektywa białych
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MoveEval(Base):
    __tablename__ = "move_evals"

    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), primary_key=True)
    ply: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    color: Mapped[str] = mapped_column(String(5))
    cp_before: Mapped[int | None] = mapped_column(Integer)
    mate_before: Mapped[int | None] = mapped_column(Integer)
    cp_after: Mapped[int | None] = mapped_column(Integer)
    mate_after: Mapped[int | None] = mapped_column(Integer)
    best_uci: Mapped[str | None] = mapped_column(String(8))
    best_san: Mapped[str | None] = mapped_column(String(16))
    best_pv: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    played_pv: Mapped[list[str] | None] = mapped_column(ARRAY(String))  # odpowiedź silnika po zagranym ruchu
    alt_lines: Mapped[list | None] = mapped_column(JSONB)  # MultiPV z drugiego przebiegu
    win_before: Mapped[float] = mapped_column(Float)  # z perspektywy grającego
    win_after: Mapped[float] = mapped_column(Float)
    win_loss: Mapped[float] = mapped_column(Float)
    classification: Mapped[str] = mapped_column(String(16))
    phase: Mapped[str] = mapped_column(String(12))
    tags: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)


class GameReport(Base):
    __tablename__ = "game_reports"

    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), primary_key=True)
    engine_version: Mapped[str] = mapped_column(String(64))
    settings: Mapped[dict] = mapped_column(JSONB)
    accuracy_white: Mapped[float | None] = mapped_column(Float)
    accuracy_black: Mapped[float | None] = mapped_column(Float)
    acpl_white: Mapped[float | None] = mapped_column(Float)
    acpl_black: Mapped[float | None] = mapped_column(Float)
    counts: Mapped[dict] = mapped_column(JSONB)  # {white|black: {phase: {class: n}}}
    key_moments: Mapped[list] = mapped_column(JSONB)
    phase_summary: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------- Etap 2: trener


class MoveExplanation(Base):
    """Wyjaśnienie błędu przez Claude, zbudowane wyłącznie z danych Stockfisha. Cache per ruch."""

    __tablename__ = "move_explanations"

    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), primary_key=True)
    ply: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    model: Mapped[str] = mapped_column(String(64))
    facts: Mapped[dict] = mapped_column(JSONB)  # dane wejściowe (do audytu: z czego powstało wyjaśnienie)
    content: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainingPosition(Base):
    """Pozycja treningowa z Twojej partii (moment błędu) + stan powtórek SM-2."""

    __tablename__ = "training_positions"
    __table_args__ = (
        UniqueConstraint("user_id", "game_id", "ply", name="uq_training_user_game_ply"),
        Index("ix_training_user_due", "user_id", "due_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    ply: Mapped[int] = mapped_column(SmallInteger)
    fen: Mapped[str] = mapped_column(String(100))
    color: Mapped[str] = mapped_column(String(5))
    phase: Mapped[str] = mapped_column(String(12))
    played_uci: Mapped[str] = mapped_column(String(8))
    played_san: Mapped[str] = mapped_column(String(16))
    best_win: Mapped[float] = mapped_column(Float)  # win% grającego po najlepszym ruchu
    played_win: Mapped[float] = mapped_column(Float)
    solutions: Mapped[list] = mapped_column(JSONB)  # [{uci, san, win, line:[san]}] - ruchy zaliczane
    refutation: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)  # kara za ruch z partii (SAN)
    themes: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    source_tags: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    classification: Mapped[str] = mapped_column(String(16))
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=2)  # 1-5
    facts: Mapped[dict | None] = mapped_column(JSONB)  # groźba przeciwnika, szachy/bicia, wiszące figury (z silnika)
    # SM-2
    ease: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[float] = mapped_column(Float, default=0)
    repetitions: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # None = jeszcze nie ćwiczona
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    successes: Mapped[int] = mapped_column(Integer, default=0)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainingAttempt(Base):
    __tablename__ = "training_attempts"
    __table_args__ = (Index("ix_attempts_user_created", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    position_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("training_positions.id", ondelete="CASCADE"), index=True)
    answers: Mapped[dict] = mapped_column(JSONB)  # groźby, kandydaci (z oceną silnika), plan, ocena pozycji
    chosen_uci: Mapped[str | None] = mapped_column(String(8))
    chosen_win: Mapped[float | None] = mapped_column(Float)
    solved: Mapped[bool] = mapped_column(Boolean)
    tries: Mapped[int] = mapped_column(Integer, default=1)
    hints_used: Mapped[int] = mapped_column(Integer, default=0)
    time_ms: Mapped[int | None] = mapped_column(Integer)
    error_type: Mapped[str | None] = mapped_column(String(32))
    quality: Mapped[int] = mapped_column(SmallInteger)  # 0-5, wejście SM-2
    difficulty: Mapped[int] = mapped_column(SmallInteger)
    feedback: Mapped[dict | None] = mapped_column(JSONB)  # komentarz trenera (Claude)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CoachReport(Base):
    """Diagnoza trenera AI na podstawie statystyk i kluczowych momentów."""

    __tablename__ = "coach_reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32), default="diagnosis")
    model: Mapped[str] = mapped_column(String(64))
    facts: Mapped[dict] = mapped_column(JSONB)
    content: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------- Etap 3: system edukacyjny


class RepertoireLine(Base):
    """Linia repertuaru użytkownika (zasiana z app/content/openings.py) + stan powtórek SM-2."""

    __tablename__ = "repertoire_lines"
    __table_args__ = (UniqueConstraint("user_id", "line_key", name="uq_repertoire_user_line"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    opening_key: Mapped[str] = mapped_column(String(48))
    line_key: Mapped[str] = mapped_column(String(48))
    color: Mapped[str] = mapped_column(String(5))
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))  # main / sideline / trap
    moves_san: Mapped[list[str]] = mapped_column(ARRAY(String))
    moves_uci: Mapped[list[str]] = mapped_column(ARRAY(String))
    comment: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    content_version: Mapped[int] = mapped_column(Integer, default=1)
    priority_reason: Mapped[str | None] = mapped_column(String(200))  # np. odejście od repertuaru w partii
    # SM-2
    ease: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[float] = mapped_column(Float, default=0)
    repetitions: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    successes: Mapped[int] = mapped_column(Integer, default=0)
    last_mistake_ply: Mapped[int | None] = mapped_column(SmallInteger)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EndgameProgress(Base):
    __tablename__ = "endgame_progress"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    exercise_key: Mapped[str] = mapped_column(String(48), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    successes: Mapped[int] = mapped_column(Integer, default=0)
    best_moves: Mapped[int | None] = mapped_column(Integer)  # najmniej ruchów do celu
    hints_used: Mapped[int] = mapped_column(Integer, default=0)
    total_time_ms: Mapped[int] = mapped_column(BigInteger, default=0)
    ease: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[float] = mapped_column(Float, default=0)
    repetitions: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- Etap 4: długoterminowy rozwój


class ActivityLog(Base):
    """Jedna sesja nauki (zadanie, linia debiutowa, końcówka). Źródło czasu nauki i skuteczności per obszar."""

    __tablename__ = "activity_log"
    __table_args__ = (Index("ix_activity_user_created", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    area: Mapped[str] = mapped_column(String(16))  # tactics / positional / openings / endgames
    ref: Mapped[str | None] = mapped_column(String(64))  # id pozycji / linii / klucz ćwiczenia
    success: Mapped[bool] = mapped_column(Boolean)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    difficulty: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainingPlan(Base):
    """Plan tygodnia: podział minut na obszary + konkretne zadania. Jeden na tydzień (poniedziałek)."""

    __tablename__ = "training_plans"
    __table_args__ = (UniqueConstraint("user_id", "week_start", name="uq_plan_user_week"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    week_start: Mapped[date] = mapped_column(Date)
    weekly_minutes: Mapped[int] = mapped_column(Integer)
    areas: Mapped[list] = mapped_column(JSONB)  # [{area, minutes, weakness, reason, tasks:[...]}]
    inputs: Mapped[dict] = mapped_column(JSONB)  # dane, z których powstał plan (audyt)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
