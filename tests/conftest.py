"""
pytest configuration and shared fixtures.

Key design:
- Tests use SQLite (aiosqlite) in-memory — no Docker/Postgres required locally or in CI.
- The DATABASE_URL env var is overridden before any app code imports it.
- A fresh DB is created for each test session; tables are dropped at teardown.
"""

import os
import pytest
import pytest_asyncio

# ── Override DATABASE_URL before importing app modules ────────────────────────
# This must happen before `from api.core.config import settings` runs anywhere.
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_revops.db")
os.environ.setdefault("GROQ_API_KEY", "test-key-not-real")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:5173")

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession  # noqa: E402
from api.core.models import Base  # noqa: E402
from api.core.database import get_db  # noqa: E402
from api.main import app  # noqa: E402


# ── In-memory SQLite engine for tests ────────────────────────────────────────

TEST_DATABASE_URL = "sqlite+aiosqlite:///./test_revops.db"

test_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
TestSessionLocal = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)


@pytest.fixture(scope="session", autouse=True)
async def setup_test_db():
    """Create all tables once per test session, then tear them down."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await test_engine.dispose()


@pytest.fixture()
async def db_session():
    """Yield a clean database session per test, rolled back after each test."""
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()


@pytest.fixture()
def test_client(db_session):
    """
    FastAPI TestClient with the DB dependency overridden to use SQLite.
    Sync TestClient is fine for route testing — no async complications.
    """
    from fastapi.testclient import TestClient

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=True) as client:
        yield client
    app.dependency_overrides.clear()
