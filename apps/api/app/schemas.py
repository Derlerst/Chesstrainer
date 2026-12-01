from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import Platform


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    display_name: str | None = Field(default=None, max_length=100)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    display_name: str | None
    target_rating: int
    timezone: str


class AuthStatus(BaseModel):
    has_users: bool
    registration_open: bool


class AccountIn(BaseModel):
    platform: Platform
    username: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class AccountPatch(BaseModel):
    auto_sync: bool


class SyncRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    trigger: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    fetched: int
    inserted: int
    duplicates: int
    skipped: int
    http_status: int | None
    error: str | None


class AccountOut(BaseModel):
    id: uuid.UUID
    platform: Platform
    username: str
    auto_sync: bool
    last_synced_at: datetime | None
    sync_pending: bool
    game_count: int
    last_run: SyncRunOut | None
    ratings: dict[str, int]


class ImportResult(BaseModel):
    id: uuid.UUID | None
    total: int
    inserted: int
    duplicates: int
    invalid: int
    errors: list[dict]


class GameListItem(BaseModel):
    id: uuid.UUID
    source: str
    played_at: datetime | None
    time_class: str | None
    time_control: str | None
    rated: bool | None
    user_color: str | None
    opponent_name: str | None
    opponent_rating: int | None
    user_rating: int | None
    result: str
    user_result: str | None
    opening_name: str | None
    eco: str | None
    ply_count: int
    accuracy: float | None
    blunders: int | None
    mistakes: int | None
    analysis_status: str | None


class GamePage(BaseModel):
    items: list[GameListItem]
    total: int
    page: int
    page_size: int
