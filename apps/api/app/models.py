"""Model danych. Ewaluacje zawsze z perspektywy białych (cp > 0 = lepiej dla białych)."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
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
