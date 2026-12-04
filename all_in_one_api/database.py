from collections.abc import AsyncGenerator
import os
from typing import Annotated
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from dotenv import load_dotenv
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

load_dotenv(override=True)


def _prepare_async_db_config(raw_url: str, env_ssl_mode: str | None) -> tuple[str, dict]:
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]

    parts = urlsplit(url)
    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    filtered_pairs: list[tuple[str, str]] = []
    ssl_mode = (env_ssl_mode or "").strip().lower()

    for key, value in query_pairs:
        lower_key = key.lower()
        if lower_key == "sslmode":
            if not ssl_mode:
                ssl_mode = value.strip().lower()
            continue
        if lower_key == "channel_binding":
            continue
        filtered_pairs.append((key, value))

    cleaned_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(filtered_pairs), parts.fragment)
    )

    connect_args: dict = {}
    if ssl_mode in ("require", "verify-ca", "verify-full"):
        connect_args["ssl"] = "require"

    return cleaned_url, connect_args


RAW_DATABASE_URL = os.getenv(
    "ASYNC_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/hf_models_db",
)
DATABASE_URL, CONNECT_ARGS = _prepare_async_db_config(
    RAW_DATABASE_URL,
    os.getenv("DB_SSL_MODE"),
)
IS_DEBUG = os.getenv("IS_DEBUG", "False").lower() in ("true", "1", "t")

engine = create_async_engine(
    DATABASE_URL,
    echo=IS_DEBUG,
    connect_args=CONNECT_ARGS,
    pool_size=5,
    max_overflow=10,
    pool_timeout=30,
    pool_recycle=300,
    pool_pre_ping=True,
)


class Base(DeclarativeBase):
    pass


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autoflush=False,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


db_dependency = Annotated[AsyncSession, Depends(get_db)]
