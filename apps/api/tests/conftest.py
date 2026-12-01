import os

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://chess:chess@localhost:5433/chess_test")
os.environ.setdefault("ENGINE_NODES_PASS1", "60000")
os.environ.setdefault("ENGINE_NODES_PASS2", "150000")
os.environ.setdefault("ENGINE_THREADS", "1")
os.environ.setdefault("ENGINE_HASH_MB", "32")
if os.path.exists("/usr/games/stockfish"):
    os.environ.setdefault("STOCKFISH_PATH", "/usr/games/stockfish")

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app import models  # noqa: E402,F401
from app.core.db import Base, get_engine, session_factory  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    engine = get_engine()
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        for enum_name in ("job_status", "game_source", "sync_status", "platform"):
            conn.execute(text(f"DROP TYPE IF EXISTS {enum_name}"))
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def _clean():
    yield
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture
def db():
    s = session_factory()()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def user(db):
    from app.core.security import hash_password
    from app.models import User

    u = User(email="alex@example.com", password_hash=hash_password("bardzo-tajne-haslo"))
    db.add(u)
    db.commit()
    return u


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text()
