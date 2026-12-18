from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import db_settings


class PostgresSession:
    """Manages the PostgreSQL connection and sessions."""

    def __init__(self) -> None:
        self._engine: AsyncEngine = create_async_engine(
            db_settings.POSTGRES_URL,
            echo=db_settings.POSTGRES_ECHO,
            pool_size=5,
            max_overflow=5,
            pool_timeout=30,
            pool_recycle=280,
            connect_args={
                "ssl": db_settings.POSTGRES_SSL,
                "server_settings": {"timezone": "UTC"},
            },
        )
        self._sessionmaker: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=self._engine,
            expire_on_commit=False,
            class_=AsyncSession,
        )

    async def verify_connection(self) -> None:
        async with self._sessionmaker() as session:
            await session.execute(text("SELECT 1"))

    def session(self) -> async_sessionmaker[AsyncSession]:
        return self._sessionmaker

    async def dispose(self) -> None:
        await self._engine.dispose()
