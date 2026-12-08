"""Daily Contexto: gameplay, scoring, statistics and secrecy of the hidden footballer."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.game_config import get_game_config
from app.models import DailyChallenge, Player
from app.services.daily.challenges import choose, today
from app.services.daily.service import daily_score
from tests.factories import build_world


@pytest.fixture
async def world(db: AsyncSession):
    return await build_world(db)


async def _answer(db: AsyncSession, difficulty: str) -> Player:
    challenge = (await db.execute(select(DailyChallenge).where(
        DailyChallenge.challenge_date == today(), DailyChallenge.difficulty == difficulty))).scalar_one()
    return await db.get(Player, challenge.player_id)


async def test_requires_authentication(client, world) -> None:
    assert (await client.get("/api/v1/daily")).status_code == 401
    assert (await client.get("/api/v1/daily/search", params={"q": "messi"})).status_code == 401


async def test_overview_creates_one_challenge_per_difficulty(make_user, world, db) -> None:
    user = await make_user("ana")
    response = await user.get("/api/v1/daily")
    assert response.status_code == 200
    assert [d["difficulty"] for d in response.json()["difficulties"]] == ["easy", "normal", "hard"]
    answers = {(await _answer(db, d)).id for d in ("easy", "normal", "hard")}
    assert len(answers) == 3  # no repeated answer on the same day


async def test_search_suggestions(make_user, world) -> None:
    user = await make_user("ben")
    names = [s["name"] for s in (await user.get("/api/v1/daily/search", params={"q": "mesi"})).json()]
    assert names[0] == "Lionel Messi"  # typo tolerant
    alias = (await user.get("/api/v1/daily/search", params={"q": "leo messi"})).json()
    assert alias[0]["name"] == "Lionel Messi"
    ineligible = (await user.get("/api/v1/daily/search", params={"q": "unknown prospect"})).json()
    assert ineligible == []  # players without enough data are not playable
    assert (await user.get("/api/v1/daily/search", params={"q": "m"})).status_code == 422


async def test_answer_is_never_revealed_while_playing(make_user, world, db) -> None:
    user = await make_user("cat")
    await user.get("/api/v1/daily")
    answer = await _answer(db, "normal")
    wrong = next(p for p in world.players.values() if p.id != answer.id and p.is_game_eligible)
    guess = await user.post("/api/v1/daily/normal/guess", json={"player_id": str(wrong.id)})
    assert guess.status_code == 200
    state = await user.get("/api/v1/daily/normal")
    overview = await user.get("/api/v1/daily")
    history = await user.get("/api/v1/daily/history")
    for response in (guess, state, overview, history):
        assert str(answer.id) not in response.text
        assert answer.full_name not in response.text
    assert state.json()["answer"] is None
    assert state.json()["status"] == "in_progress"


async def test_guess_feedback_and_winning(make_user, world, db) -> None:
    user = await make_user("dan")
    await user.get("/api/v1/daily")
    answer = await _answer(db, "easy")
    wrong = next(p for p in world.players.values() if p.id != answer.id and p.is_game_eligible)

    first = (await user.post("/api/v1/daily/easy/guess", json={"player_id": str(wrong.id)})).json()
    assert first["guess"]["rank"] > 1
    assert first["guess"]["is_correct"] is False
    assert first["state"]["guesses_left"] == get_game_config().daily.max_attempts["easy"] - 1
    assert {a["key"] for a in first["guess"]["attributes"]} >= {"position", "nationality", "club_history", "era"}

    duplicate = await user.post("/api/v1/daily/easy/guess", json={"player_id": str(wrong.id)})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "already_guessed"

    win = (await user.post("/api/v1/daily/easy/guess", json={"name": answer.full_name})).json()
    assert win["guess"]["is_correct"] is True
    assert win["guess"]["rank"] == 1
    assert win["state"]["status"] == "won"
    assert win["state"]["score"] == daily_score(2, "easy", get_game_config().daily)
    assert win["state"]["answer"]["name"] == answer.full_name  # revealed once finished
    assert "first_daily_win" in win["unlocked_achievements"]

    after = await user.post("/api/v1/daily/easy/guess", json={"player_id": str(wrong.id)})
    assert after.status_code == 409

    stats = (await user.get("/api/v1/users/me/statistics")).json()
    assert stats["daily_won"] == 1 and stats["daily_played"] == 1
    assert stats["daily_current_streak"] == 1
    assert stats["daily_average_guesses"] == 2.0


async def test_hard_mode_shows_minimal_feedback(make_user, world, db) -> None:
    user = await make_user("eve")
    await user.get("/api/v1/daily")
    answer = await _answer(db, "hard")
    wrong = next(p for p in world.players.values() if p.id != answer.id and p.is_game_eligible)
    guess = (await user.post("/api/v1/daily/hard/guess", json={"player_id": str(wrong.id)})).json()["guess"]
    assert guess["attributes"] == []
    assert guess["temperature"]


async def test_losing_after_max_attempts(make_user, world, db, monkeypatch) -> None:
    config = get_game_config()
    monkeypatch.setitem(config.daily.max_attempts, "normal", 2)
    user = await make_user("fay")
    await user.get("/api/v1/daily")
    answer = await _answer(db, "normal")
    wrong = [p for p in world.players.values() if p.id != answer.id and p.is_game_eligible][:3]
    await user.post("/api/v1/daily/normal/guess", json={"player_id": str(wrong[0].id)})
    final = (await user.post("/api/v1/daily/normal/guess", json={"player_id": str(wrong[1].id)})).json()
    assert final["state"]["status"] == "lost"
    assert final["state"]["score"] == 0
    assert final["state"]["answer"]["id"] == str(answer.id)
    blocked = await user.post("/api/v1/daily/normal/guess", json={"player_id": str(wrong[2].id)})
    assert blocked.status_code == 409


async def test_give_up_reveals_and_counts_as_loss(make_user, world, db) -> None:
    user = await make_user("gus")
    await user.get("/api/v1/daily")
    answer = await _answer(db, "easy")
    response = await user.post("/api/v1/daily/easy/give-up")
    assert response.status_code == 200
    assert response.json()["answer"]["name"] == answer.full_name
    assert (await user.post("/api/v1/daily/easy/give-up")).status_code == 409
    stats = (await user.get("/api/v1/users/me/statistics")).json()
    assert stats["daily_lost"] == 1


async def test_attempts_are_per_user(make_user, world, db) -> None:
    alice, bob = await make_user("alice"), await make_user("bob")
    await alice.get("/api/v1/daily")
    answer = await _answer(db, "easy")
    await alice.post("/api/v1/daily/easy/guess", json={"player_id": str(answer.id)})
    bob_state = (await bob.get("/api/v1/daily/easy")).json()
    assert bob_state["status"] == "not_started"
    assert bob_state["answer"] is None


async def test_ambiguous_and_unknown_names(make_user, world) -> None:
    user = await make_user("hal")
    await user.get("/api/v1/daily")
    unknown = await user.post("/api/v1/daily/easy/guess", json={"name": "Zzzz Qqqq"})
    assert unknown.status_code == 404
    assert (await user.post("/api/v1/daily/easy/guess", json={})).status_code == 422


async def test_future_dates_are_hidden(make_user, world) -> None:
    user = await make_user("ivy")
    response = await user.get("/api/v1/daily/easy", params={"date": "2999-01-01"})
    assert response.status_code == 404


def test_selection_is_deterministic_and_secret_dependent() -> None:
    import uuid
    from datetime import date

    ids = [uuid.UUID(int=i) for i in range(1, 200)]
    day = date(2026, 1, 1)
    assert choose(ids, b"secret-a", day, "easy") == choose(ids, b"secret-a", day, "easy")
    picks = {choose(ids, f"secret-{i}".encode(), day, "easy") for i in range(20)}
    assert len(picks) > 5  # a different secret gives a different, unpredictable answer
    assert choose([], b"s", day, "easy") is None
