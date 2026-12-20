from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.settings import settings

def get_async_database_url():
    """Translate PostgreSQL URL parameters to the asyncpg driver."""
    url = make_url(settings.DB_URL)
    if url.drivername in {"postgresql", "postgresql+asyncpg", "postgresql+psycopg"}:
        query = dict(url.query)
        sslmode = query.pop("sslmode", None)
        if sslmode is not None:
            query.setdefault("ssl", sslmode)
        # asyncpg does not accept libpq's channel_binding URL parameter.
        query.pop("channel_binding", None)
        return url.set(drivername="postgresql+asyncpg", query=query)
    return url

engine = create_async_engine(
    get_async_database_url(),
    echo=False,
    pool_pre_ping=True)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_= AsyncSession,
    expire_on_commit=False
)

async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
