"""Test fixtures.

Tests run against a dedicated PostgreSQL database (``TEST_DATABASE_URL``, created by
``database/sql/init/01-init.sql``) and Redis database (``TEST_REDIS_URL``), never the
development ones. Run inside the backend container:

    docker compose exec backend pytest

Each test starts from empty game/football tables (reference data seeded by migrations is
kept) and an empty Redis database.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

import pytest


def _use_test_services() -> None:
    test_db, test_redis = os.environ.get("TEST_DATABASE_URL"), os.environ.get("TEST_REDIS_URL")
    if not test_db or not test_redis:
        raise RuntimeError("TEST_DATABASE_URL and TEST_REDIS_URL must be set to run the tests")
    if test_db == os.environ.get("DATABASE_URL"):
        raise RuntimeError("TEST_DATABASE_URL must differ from DATABASE_URL")
    os.environ.update({
        "DATABASE_URL": test_db,
        "REDIS_URL": test_redis,
        "ENVIRONMENT": "test",
        "RATE_LIMIT_ENABLED": "false",
        "GAME_CONFIG_JSON": "",
        "REQUIRE_EMAIL_VERIFICATION": "false",
        "LOG_LEVEL": "WARNING",
        "FRONTEND_URL": "http://testserver",
        "CORS_ORIGINS": "http://testserver",
    })


_use_test_services()

import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.game_config import get_game_config  # noqa: E402

get_settings.cache_clear()
get_game_config.cache_clear()

from app.db.redis import close_redis, get_redis_client, init_redis  # noqa: E402
from app.db.session import dispose_engine, get_sessionmaker, init_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.daily.ranking import ranking_cache  # noqa: E402
from app.services.football.profiles import profile_cache  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Tables emptied before every test. Reference data seeded by migrations (continents,
# confederations, positions, data sources, achievements) is preserved.
_TRUNCATE = """
TRUNCATE game.users, game.daily_challenges, game.rooms, game.leaderboards,
         football.players, football.clubs, football.competitions, football.countries,
         football.national_teams, football.trophies, football.seasons,
         football.ingestion_jobs, football.source_records, football.external_ids
RESTART IDENTITY CASCADE
"""


@pytest.fixture(scope="session", autouse=True)
def _migrated_database() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND_DIR, env=os.environ.copy(),
        capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"alembic upgrade failed:\n{result.stdout}\n{result.stderr}")


@pytest.fixture(scope="session", autouse=True)
async def _services(_migrated_database: None) -> AsyncIterator[None]:
    init_engine(null_pool=True)
    init_redis()
    yield
    await close_redis()
    await dispose_engine()


@pytest.fixture(autouse=True)
async def _clean_state(_services: None) -> AsyncIterator[None]:
    async with get_sessionmaker()() as session:
        await session.execute(text(_TRUNCATE))
        await session.commit()
    await get_redis_client().flushdb()
    profile_cache.invalidate()
    ranking_cache.clear()
    from app.services.email_service import test_outbox

    test_outbox.clear()
    yield


@pytest.fixture
async def db() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def redis():
    return get_redis_client()


@pytest.fixture(scope="session")
def app():
    return create_app()


@pytest.fixture
async def client(app) -> AsyncIterator[httpx.AsyncClient]:
    async with _new_client(app) as c:
        yield c


def _new_client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver",
                             headers={"origin": "http://testserver"})


class UserClient:
    """An httpx client signed in as one user; unsafe requests carry the CSRF header."""

    def __init__(self, http: httpx.AsyncClient, me: dict) -> None:
        self.http = http
        self.me = me

    @property
    def id(self) -> str:
        return self.me["id"]

    def _headers(self) -> dict[str, str]:
        return {"x-csrf-token": self.http.cookies.get(get_settings().csrf_cookie_name, "")}

    async def get(self, url: str, **kwargs) -> httpx.Response:
        return await self.http.get(url, **kwargs)

    async def post(self, url: str, json: dict | None = None, **kwargs) -> httpx.Response:
        return await self.http.post(url, json=json, headers=self._headers(), **kwargs)

    async def patch(self, url: str, json: dict | None = None, **kwargs) -> httpx.Response:
        return await self.http.patch(url, json=json, headers=self._headers(), **kwargs)

    async def delete(self, url: str, **kwargs) -> httpx.Response:
        return await self.http.delete(url, headers=self._headers(), **kwargs)


async def register(http: httpx.AsyncClient, username: str, password: str = "correct-horse-battery") -> dict:
    csrf = (await http.get("/api/v1/auth/csrf")).json()["csrf_token"]
    response = await http.post("/api/v1/auth/register", headers={"x-csrf-token": csrf},
                               json={"email": f"{username.lower()}@example.com", "username": username,
                                     "password": password})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
async def make_user(app) -> AsyncIterator[Callable[[str], Awaitable[UserClient]]]:
    clients: list[httpx.AsyncClient] = []

    async def factory(username: str) -> UserClient:
        http = _new_client(app)
        await http.__aenter__()
        clients.append(http)
        return UserClient(http, await register(http, username))

    yield factory
    for http in clients:
        await http.__aexit__(None, None, None)
