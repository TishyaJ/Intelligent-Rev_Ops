"""
Async database engine and session factory.

Usage in a FastAPI route:
    from api.core.database import get_db
    from sqlalchemy.ext.asyncio import AsyncSession

    @router.get("/something")
    async def my_route(db: AsyncSession = Depends(get_db)):
        result = await db.execute(select(Account))
        ...

Usage in tests (SQLite, no Postgres needed):
    Set DATABASE_URL=sqlite+aiosqlite:///./test.db before importing this module,
    or override the engine in a pytest fixture (see tests/conftest.py).
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from api.core.config import settings
from api.core.models import Base

_is_sqlite = settings.database_url.startswith("sqlite")

_engine_kwargs = {
    "echo": settings.debug,
}
if not _is_sqlite:
    _engine_kwargs.update({
        "pool_pre_ping": True,
        "pool_size": 5,
        "max_overflow": 10,
    })
else:
    from sqlalchemy.pool import StaticPool
    _engine_kwargs.update({
        "poolclass": StaticPool,
        "connect_args": {"check_same_thread": False},
    })

engine = create_async_engine(
    settings.database_url,
    **_engine_kwargs,
)

# ── Session factory ──────────────────────────────────────────────────────────
AsyncSessionLocal = async_sessionmaker(
    engine,
    expire_on_commit=False,  # keep objects usable after commit without re-querying
    class_=AsyncSession,
)


async def init_db() -> None:
    """
    Create all tables if they do not exist.

    Called once at application startup (see lifespan in main.py).
    In production, prefer Alembic migrations — this is a convenience for
    development and test environments.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields a database session per request.

    The session is automatically committed on success and rolled back on error.
    Never call db.commit() or db.rollback() inside route handlers — let this
    dependency manage the transaction boundary.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
