"""
pytest configuration and shared fixtures.

Key design:
- Tests use SQLite (aiosqlite) in-memory — no Docker/Postgres required locally or in CI.
- The DATABASE_URL env var is overridden before any app code imports it.
- A fresh DB is created for each test session; tables are dropped at teardown.
"""

import os
import pytest
from sqlalchemy.pool import StaticPool

# ── macOS C-extension fork safety & thread safety ─────────────────────────────
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OBJC_DISABLE_INITIALIZE_FORK_SAFETY"] = "YES"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["GROQ_API_KEY"] = "test-key-not-real"
os.environ["ALLOWED_ORIGINS"] = "http://localhost:5173"

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession  # noqa: E402
from api.core.models import Account, Base  # noqa: E402
from api.core.database import get_db, engine as app_engine, AsyncSessionLocal  # noqa: E402
from api.main import app  # noqa: E402


@pytest.fixture(autouse=True)
async def setup_test_db():
    """Create all tables before each test, drop after test completes."""
    async with app_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        session.add(Account(
            name="Test Account",
            source="test",
            risk_score=0.85,
            signal="usage_drop",
            days_since_login=15,
        ))
        await session.commit()
    yield
    async with app_engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.drop_all(c, checkfirst=True))


@pytest.fixture()
async def db_session():
    """Yield a database session from the shared app engine."""
    async with AsyncSessionLocal() as session:
        yield session
        await session.rollback()


@pytest.fixture()
async def async_client():
    """Native async HTTP client for testing async FastAPI routes without thread blocking."""
    from httpx import AsyncClient, ASGITransport

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
