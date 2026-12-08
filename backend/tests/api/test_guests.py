"""Guest accounts: play without signing up, streaks only for accounts, upgrade in place."""

from __future__ import annotations

import re
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuthSession, DailyAttempt, DailyChallenge, LeaderboardEntry, User, UserStatistics
from app.services import auth_service
from app.services.daily.challenges import today
from app.services.stats.leaderboards import refresh_leaderboards
from app.services.stats.service import rebuild_daily_streak
from tests.conftest import UserClient, _new_client
from tests.factories import build_world

GUEST_USERNAME = re.compile(r"^[A-Za-z0-9]{2,14}_\d{5}$")


@pytest.fixture
async def world(db: AsyncSession):
    return await build_world(db)


async def _guest(app) -> UserClient:
    http = _new_client(app)
    await http.__aenter__()
    csrf = (await http.get("/api/v1/auth/csrf")).json()["csrf_token"]
    response = await http.post("/api/v1/auth/guest", headers={"x-csrf-token": csrf})
    assert response.status_code == 200, response.text
    return UserClient(http, response.json())


@pytest.fixture
async def make_guest(app):
    clients: list[httpx.AsyncClient] = []

    async def factory() -> UserClient:
        guest = await _guest(app)
        clients.append(guest.http)
        return guest

    yield factory
    for http in clients:
        await http.__aexit__(None, None, None)


async def _win_today(player: UserClient, db: AsyncSession, difficulty: str = "easy") -> None:
    await player.get("/api/v1/daily")
    challenge = (await db.execute(select(DailyChallenge).where(
        DailyChallenge.challenge_date == today(), DailyChallenge.difficulty == difficulty))).scalar_one()
    result = await player.post(f"/api/v1/daily/{difficulty}/guess", json={"player_id": str(challenge.player_id)})
    assert result.status_code == 200, result.text
    assert result.json()["state"]["status"] == "won"


async def _stats(db: AsyncSession, user_id: str) -> UserStatistics:
    return (await db.execute(select(UserStatistics).where(UserStatistics.user_id == user_id)
                             .execution_options(populate_existing=True))).scalar_one()


async def test_guest_gets_a_footballer_name_and_a_session(make_guest) -> None:
    guest = await make_guest()
    me = guest.me
    assert me["is_guest"] is True and me["email"] is None and me["has_password"] is False
    assert GUEST_USERNAME.match(me["username"]), me["username"]
    number = me["username"].rsplit("_", 1)[1]
    assert me["profile"]["display_name"].endswith(f" #{number}")  # e.g. "Mbappé #48213"

    session = (await guest.get("/api/v1/auth/session")).json()
    assert session["authenticated"] is True and session["user"]["id"] == me["id"]
    # Asking again from the same browser keeps the same guest instead of creating another.
    again = await guest.post("/api/v1/auth/guest")
    assert again.status_code == 200 and again.json()["id"] == me["id"]


async def test_guests_get_unique_names(make_guest) -> None:
    names = {(await make_guest()).me["username"] for _ in range(5)}
    assert len(names) == 5


async def test_guest_plays_daily_but_no_streak_is_saved(make_guest, world, db) -> None:
    guest = await make_guest()
    await _win_today(guest, db)
    stats = await _stats(db, guest.id)
    assert (stats.daily_won, stats.daily_current_streak, stats.daily_best_streak) == (1, 0, 0)
    assert (await guest.get("/api/v1/daily")).json()["current_streak"] == 0
    assert (await guest.get("/api/v1/users/me/statistics")).json()["daily_current_streak"] == 0


async def test_registering_turns_the_guest_into_the_account(make_guest, world, db) -> None:
    guest = await make_guest()
    await _win_today(guest, db)
    response = await guest.post("/api/v1/auth/register", json={
        "email": "keeper@example.com", "username": "keeper", "password": "a-very-good-password"})
    assert response.status_code == 201, response.text
    me = response.json()
    assert me["id"] == guest.id  # same account: the game history is kept
    assert (me["is_guest"], me["email"], me["has_password"]) == (False, "keeper@example.com", True)
    assert me["profile"]["display_name"] == "keeper"
    # Today's guest win starts the saved streak.
    assert (await guest.get("/api/v1/daily")).json()["current_streak"] == 1
    assert len((await guest.get("/api/v1/daily/history")).json()) == 1
    # A new session was issued; the guest session is over.
    revoked = (await db.execute(select(AuthSession).where(AuthSession.user_id == guest.id,
                                                          AuthSession.revoked_at.is_not(None)))).scalars().all()
    assert len(revoked) == 1


async def test_streak_is_rebuilt_from_consecutive_wins(world, db) -> None:
    user = await auth_service.create_guest(db)
    eligible = [p for p in world.players.values() if p.is_game_eligible]
    current = today()
    # Won three days in a row ending yesterday, after a gap; one loss in between does not count.
    days = [current - timedelta(days=n) for n in (6, 3, 2, 1)]
    for day, player in zip(days, eligible, strict=False):
        challenge = DailyChallenge(challenge_date=day, difficulty="normal", player_id=player.id, pool_size=10)
        db.add(challenge)
        await db.flush()
        db.add(DailyAttempt(user_id=user.id, challenge_id=challenge.id, status="won", guess_count=2, score=10))
    lost = DailyChallenge(challenge_date=current - timedelta(days=4), difficulty="hard", player_id=eligible[0].id,
                          pool_size=10)
    db.add(lost)
    await db.flush()
    db.add(DailyAttempt(user_id=user.id, challenge_id=lost.id, status="lost", guess_count=8))
    await db.commit()

    unlocked = await rebuild_daily_streak(db, user.id)
    await db.commit()
    stats = await _stats(db, str(user.id))
    assert (stats.daily_current_streak, stats.daily_best_streak, stats.daily_last_win_date) == (3, 3, days[-1])
    assert unlocked == ["daily_streak_3"]


async def test_guests_are_not_ranked(make_guest, make_user, world, db) -> None:
    guest = await make_guest()
    member = await make_user("member")
    await _win_today(guest, db)
    await _win_today(member, db)
    await refresh_leaderboards(db)
    ranked = {e.user_id for e in (await db.execute(select(LeaderboardEntry))).scalars()}
    assert str(member.id) in {str(u) for u in ranked}
    assert guest.id not in {str(u) for u in ranked}
    board = (await guest.get("/api/v1/leaderboards/daily_wins")).json()
    assert board["me"] is None and [e["user"]["username"] for e in board["entries"]] == ["member"]


async def test_guest_restrictions(make_guest) -> None:
    guest = await make_guest()
    # No password to sign in with, even if someone tries the guest name.
    login = await guest.post("/api/v1/auth/login", json={"identifier": guest.me["username"], "password": "x"})
    assert login.status_code == 401
    rename = await guest.patch("/api/v1/users/me", json={"username": "shiny_new_name"})
    assert rename.status_code == 403 and rename.json()["error"]["code"] == "guest_account"
    assert (await guest.patch("/api/v1/users/me", json={"bio": "Here for the daily"})).status_code == 200
    assert (await guest.post("/api/v1/auth/resend-verification")).status_code == 400
    password = await guest.post("/api/v1/users/me/password",
                                json={"current_password": "x", "new_password": "a-very-good-password"})
    assert password.json()["error"]["code"] == "no_password"


async def test_guest_can_host_a_private_room(make_guest) -> None:
    guest = await make_guest()
    room = await guest.post("/api/v1/rooms", json={"max_players": 3})
    assert room.status_code == 201, room.text


async def test_stale_guests_are_deleted_unless_they_played_with_others(make_guest, db, world) -> None:
    gone = await make_guest()       # signed out: nobody can use this guest again
    idle = await make_guest()       # live session, but never played (a bounced visit or a crawler)
    kept_live = await make_guest()  # live session and a daily game to come back to
    host = await make_guest()       # owns a room: deleting would cascade into others' data
    fresh = await make_guest()      # created less than a day ago
    await gone.post("/api/v1/auth/logout")
    await _win_today(kept_live, db)
    await host.post("/api/v1/rooms", json={"max_players": 3})
    await host.post("/api/v1/auth/logout")
    old = [gone.id, idle.id, kept_live.id, host.id]
    await db.execute(update(User).where(User.id.in_(old)).values(created_at=User.created_at - timedelta(days=2)))
    await db.commit()

    assert await auth_service.delete_stale_guests(db) == 2
    ids = [*old, fresh.id]
    remaining = {str(u) for u in (await db.execute(select(User.id).where(User.id.in_(ids)))).scalars()}
    assert remaining == {kept_live.id, host.id, fresh.id}
    # The idle guest's browser is simply signed out; asking again gives it a new guest.
    assert (await idle.get("/api/v1/auth/session")).json()["authenticated"] is False
    again = await idle.post("/api/v1/auth/guest")
    assert again.status_code == 200 and again.json()["id"] != idle.id


async def test_signing_in_ends_the_guest_session(make_guest, make_user, db) -> None:
    await make_user("owner")
    guest = await make_guest()
    response = await guest.post("/api/v1/auth/login",
                                json={"identifier": "owner", "password": "correct-horse-battery"})
    assert response.status_code == 200
    assert (await guest.get("/api/v1/auth/me")).json()["username"] == "owner"
    live = (await db.execute(select(AuthSession).where(AuthSession.user_id == guest.id,
                                                       AuthSession.revoked_at.is_(None)))).scalars().all()
    assert live == []
