"""Multiplayer: rooms, the shared engine, matchmaking and timeouts."""

from __future__ import annotations

import uuid
from datetime import timedelta

import orjson
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.game_config import get_game_config
from app.models import GameSession, PlayerSelection, Room
from app.services.multiplayer import engine, matchmaking
from app.services.multiplayer.derangement import is_valid_derangement
from tests.factories import build_world


@pytest.fixture
async def world(db: AsyncSession):
    return await build_world(db)


async def make_room(make_user, size: int, prefix: str = "player"):
    users = [await make_user(f"{prefix}{i}") for i in range(size)]
    room = (await users[0].post("/api/v1/rooms", json={"max_players": 5})).json()
    for user in users[1:]:
        joined = await user.post("/api/v1/rooms/join", json={"code": room["code"]})
        assert joined.status_code == 200, joined.text
        assert (await user.post(f"/api/v1/rooms/{room['id']}/ready", json={"ready": True})).status_code == 200
    return users, room


async def start(users, room) -> str:
    response = await users[0].post(f"/api/v1/rooms/{room['id']}/start")
    assert response.status_code == 200, response.text
    return response.json()["active_session_id"]


async def state(user, session_id: str) -> dict:
    response = await user.get(f"/api/v1/games/{session_id}")
    assert response.status_code == 200, response.text
    return response.json()


async def select_all(users, session_id: str, world, picks: list[str]) -> dict[str, uuid.UUID]:
    """Each user selects a footballer for their target. Returns target user id -> footballer id."""
    chosen = {}
    for user, name in zip(users, picks, strict=False):
        task = (await state(user, session_id))["selection_task"]
        player = world.players[name]
        response = await user.post(f"/api/v1/games/{session_id}/selection", json={"player_id": str(player.id)})
        assert response.status_code == 200, response.text
        chosen[task["target"]["id"]] = player.id
    return chosen


def by_id(users) -> dict:
    return {u.id: u for u in users}


# ------------------------------------------------------------------ rooms
async def test_current_room_and_game_are_null_when_idle(make_user) -> None:
    idle = await make_user("idle")
    for path in ("/api/v1/rooms/current", "/api/v1/games/current"):
        response = await idle.get(path)
        assert response.status_code == 200, path
        assert response.json() is None, path


async def test_room_lifecycle(make_user, world) -> None:
    owner, guest, third = await make_user("owner"), await make_user("guest"), await make_user("third")
    room = (await owner.post("/api/v1/rooms", json={"max_players": 2})).json()
    assert len(room["code"]) == 6 and room["status"] == "open"

    # Wrong codes, malformed codes and closed rooms all look the same.
    for code in ("ZZZZZZ", "ABCD"):
        missing = await guest.post("/api/v1/rooms/join", json={"code": code})
        assert missing.status_code == 404 and missing.json()["error"]["code"] == "room_not_found"

    joined = await guest.post("/api/v1/rooms/join", json={"invite_token": room["invite_token"]})
    assert joined.status_code == 200
    assert (await guest.post("/api/v1/rooms/join", json={"code": room["code"]})).status_code == 200  # idempotent
    full = await third.post("/api/v1/rooms/join", json={"code": room["code"].lower()})
    assert full.status_code == 409 and full.json()["error"]["code"] == "room_full"

    assert (await third.get(f"/api/v1/rooms/{room['id']}")).status_code == 404  # non-members see nothing
    assert (await guest.post(f"/api/v1/rooms/{room['id']}/start")).status_code == 403  # only the owner starts
    not_ready = await owner.post(f"/api/v1/rooms/{room['id']}/start")
    assert not_ready.json()["error"]["code"] == "players_not_ready"

    other = await guest.post("/api/v1/rooms", json={"max_players": 3})
    assert other.json()["error"]["code"] == "already_in_room"

    assert (await owner.post(f"/api/v1/rooms/{room['id']}/leave")).status_code == 200
    view = (await guest.get("/api/v1/rooms/current")).json()
    assert view["owner_id"] == guest.id  # ownership moves to the next player
    assert (await guest.post(f"/api/v1/rooms/{room['id']}/leave")).status_code == 200
    gone = await third.post("/api/v1/rooms/join", json={"code": room["code"]})
    assert gone.status_code == 404  # closed rooms are indistinguishable from unknown codes


@pytest.mark.parametrize("size", [2, 3, 5])
async def test_start_assigns_a_derangement(make_user, world, db, size: int) -> None:
    users, room = await make_room(make_user, size)
    session_id = await start(users, room)
    rows = (await db.execute(select(PlayerSelection).where(
        PlayerSelection.session_id == uuid.UUID(session_id)))).scalars().all()
    mapping = {r.selector_user_id: r.target_user_id for r in rows}
    assert is_valid_derangement(mapping, [uuid.UUID(u.id) for u in users])
    for user in users:
        s = await state(user, session_id)
        assert s["status"] == "selecting"
        assert s["selection_task"]["target"]["id"] != user.id
        assert s["assignment"]["selector"]["id"] != user.id


# ------------------------------------------------------------------ full game
async def test_two_player_game_end_to_end(make_user, world) -> None:
    users, room = await make_room(make_user, 2)
    session_id = await start(users, room)
    footballers = await select_all(users, session_id, world, ["Wayne Rooney", "Lionel Messi"])
    s = await state(users[0], session_id)
    assert s["status"] == "playing" and s["phase"] == "asking"
    players = by_id(users)
    first = players[s["current_turn_user_id"]]
    second = next(u for u in users if u is not first)

    # Structured question about the asker's own footballer, answered from the database.
    england = str(world.countries["England"].id)
    response = await first.post(f"/api/v1/games/{session_id}/questions", json={
        "client_action_id": str(uuid.uuid4()), "template_code": "nationality_is", "param": england})
    assert response.status_code == 200, response.text
    expected = "yes" if footballers[first.id] == world.players["Wayne Rooney"].id else "no"
    assert response.json()["answer"] == expected

    # Not your turn.
    out_of_turn = await first.post(f"/api/v1/games/{session_id}/questions", json={
        "client_action_id": str(uuid.uuid4()), "template_code": "left_footed"})
    assert out_of_turn.json()["error"]["code"] == "not_your_turn"

    # Free-text question: the selector (here: the first player) must answer.
    action = str(uuid.uuid4())
    asked = await second.post(f"/api/v1/games/{session_id}/questions",
                              json={"client_action_id": action, "text": "Did he ever play in South America?"})
    assert asked.status_code == 200
    retry = await second.post(f"/api/v1/games/{session_id}/questions",
                              json={"client_action_id": action, "text": "Did he ever play in South America?"})
    assert retry.json()["question_id"] == asked.json()["question_id"]  # idempotent retry
    s = await state(second, session_id)
    assert s["phase"] == "awaiting_answer" and s["me"]["questions_left"] == 19
    pending = (await state(first, session_id))["pending_answer"]
    assert pending["text"] == "Did he ever play in South America?"
    blocked = await second.post(f"/api/v1/games/{session_id}/guess",
                                json={"client_action_id": str(uuid.uuid4()), "name": "Neymar"})
    assert blocked.json()["error"]["code"] == "awaiting_answer"
    assert (await second.post(f"/api/v1/games/{session_id}/questions/{pending['id']}/answer",
                              json={"value": "yes"})).status_code == 404  # only the selector answers
    answered = await first.post(f"/api/v1/games/{session_id}/questions/{pending['id']}/answer", json={"value": "yes"})
    assert answered.status_code == 200

    # First player guesses wrong, second solves, first solves: game over.
    wrong = await first.post(f"/api/v1/games/{session_id}/guess",
                             json={"client_action_id": str(uuid.uuid4()), "name": "Xavi"})
    assert wrong.json()["correct"] is False
    second_name = "Wayne Rooney" if footballers[second.id] == world.players["Wayne Rooney"].id else "Lionel Messi"
    first_name = "Lionel Messi" if second_name == "Wayne Rooney" else "Wayne Rooney"
    solved = await second.post(f"/api/v1/games/{session_id}/guess",
                               json={"client_action_id": str(uuid.uuid4()), "name": second_name})
    assert solved.json()["correct"] is True
    done = await first.post(f"/api/v1/games/{session_id}/guess",
                            json={"client_action_id": str(uuid.uuid4()), "name": first_name})
    assert done.json()["correct"] is True

    final = await state(first, session_id)
    assert final["status"] == "completed"
    results = {r["user"]["id"]: r for r in final["results"]}
    assert results[second.id]["rank"] == 1 and results[second.id]["is_winner"]
    config = get_game_config().multiplayer
    assert results[second.id]["score"] == config.base_score - config.question_penalty + config.solve_order_bonus[0]
    assert results[first.id]["score"] == (config.base_score - config.question_penalty - config.wrong_guess_penalty
                                          + config.solve_order_bonus[1])
    assert {r["footballer"]["name"] for r in final["results"]} == {"Wayne Rooney", "Lionel Messi"}  # revealed

    lobby = (await first.get("/api/v1/rooms/current")).json()
    assert lobby["status"] == "open" and lobby["active_session_id"] is None
    stats = (await second.get("/api/v1/users/me/statistics")).json()
    assert stats["mp_played"] == 1 and stats["mp_won"] == 1 and stats["mp_correct_guesses"] == 1


async def test_failing_after_max_guesses(make_user, world) -> None:
    users, room = await make_room(make_user, 2)
    session_id = await start(users, room)
    await select_all(users, session_id, world, ["Xavi", "Frank Lampard"])
    players = by_id(users)
    wrong_names = iter(["Neymar", "Neymar", "Thierry Henry", "Thierry Henry", "Karim Benzema", "Karim Benzema"])
    for _ in range(6):
        s = await state(users[0], session_id)
        if s["status"] != "playing":
            break
        current = players[s["current_turn_user_id"]]
        await current.post(f"/api/v1/games/{session_id}/guess",
                           json={"client_action_id": str(uuid.uuid4()), "name": next(wrong_names)})
    final = await state(users[0], session_id)
    assert final["status"] == "completed"
    assert all(p["status"] == "failed" for p in final["participants"])
    assert all(not r["is_winner"] for r in final["results"])


# ------------------------------------------------------------------ secrecy
def _assert_hidden(text: str, player) -> None:
    assert str(player.id) not in text, f"leaked id of {player.full_name}"
    assert player.full_name not in text, f"leaked name of {player.full_name}"


async def test_guesser_never_receives_their_footballer(make_user, world, redis) -> None:
    """REST responses and pushed events never carry a footballer to the player guessing it."""
    pubsub = redis.pubsub()
    await pubsub.subscribe("gtf:events")
    users, room = await make_room(make_user, 3, prefix="secret")
    session_id = await start(users, room)
    picks = ["Cristiano Ronaldo", "Kylian Mbappé", "Jay-Jay Okocha"]
    chosen = await select_all(users, session_id, world, picks)
    own = {uid: next(p for p in world.players.values() if p.id == pid) for uid, pid in chosen.items()}
    players = by_id(users)

    texts: dict[str, list[str]] = {u.id: [] for u in users}
    for _ in range(4):  # a few turns: structured question with evidence, free text, wrong guess
        s = await state(users[0], session_id)
        current = players[s["current_turn_user_id"]]
        for template, param in (("born_before", 1990), ("taller_than", 180)):
            r = await current.post(f"/api/v1/games/{session_id}/questions", json={
                "client_action_id": str(uuid.uuid4()), "template_code": template, "param": param})
            texts[current.id].append(r.text)
            break
        s = await state(users[0], session_id)
        if s["phase"] == "asking":
            nxt = players[s["current_turn_user_id"]]
            r = await nxt.post(f"/api/v1/games/{session_id}/guess",
                               json={"client_action_id": str(uuid.uuid4()), "name": "Xavi"})
            texts[nxt.id].append(r.text)
    for user in users:
        texts[user.id].append((await user.get(f"/api/v1/games/{session_id}")).text)
        texts[user.id].append((await user.get("/api/v1/games/current")).text)
        texts[user.id].append((await user.get("/api/v1/rooms/current")).text)
        for body in texts[user.id]:
            _assert_hidden(body, own[user.id])
        # Everyone else's footballer is visible to them (reveal_selection_to_others).
        s = await state(user, session_id)
        visible = {k["player_id"] for k in s["known_footballers"]}
        assert str(own[user.id].id) not in visible
        own_questions = [e for e in s["log"] if e["kind"] == "question" and e["user_id"] == user.id]
        assert all(e["evidence"] is None for e in own_questions)  # database evidence is hidden from the asker

    events = 0
    idle = 0
    while idle < 5:  # drain: get_message returns None for ignored subscribe confirmations too
        message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.1)
        if message is None:
            idle += 1
            continue
        idle = 0
        payload = orjson.loads(message["data"])
        for recipient in payload["user_ids"]:
            event = payload["event"]
            if event["type"] == "game.state" and event["data"]["status"] == "playing":
                _assert_hidden(orjson.dumps(event).decode(), own[recipient])
                events += 1
    await pubsub.aclose()
    assert events > 0


async def test_non_participants_cannot_see_a_game(make_user, world) -> None:
    users, room = await make_room(make_user, 2)
    session_id = await start(users, room)
    outsider = await make_user("outsider")
    for path in ("", "/search?q=messi", "/options/club?q=arsenal"):
        response = await outsider.get(f"/api/v1/games/{session_id}{path}")
        assert response.status_code == 404, path
    action = await outsider.post(f"/api/v1/games/{session_id}/selection",
                                 json={"player_id": str(world.players["Xavi"].id)})
    assert action.status_code == 404


# ------------------------------------------------------------------ timeouts and leaving
async def _expire(db: AsyncSession, session_id: str) -> None:
    await db.execute(update(GameSession).where(GameSession.id == uuid.UUID(session_id))
                     .values(phase_deadline=engine.now_utc() - timedelta(seconds=1)))
    await db.commit()


async def test_selection_timeout_auto_picks(make_user, world, db) -> None:
    users, room = await make_room(make_user, 3)
    session_id = await start(users, room)
    await users[0].post(f"/api/v1/games/{session_id}/selection", json={"player_id": str(world.players["Xavi"].id)})
    await _expire(db, session_id)
    assert await engine.due_sessions(db) == [uuid.UUID(session_id)]
    assert await engine.handle_timeout(db, uuid.UUID(session_id)) is True
    assert await engine.handle_timeout(db, uuid.UUID(session_id)) is False  # idempotent
    s = await state(users[1], session_id)
    assert s["status"] == "playing"
    selections = (await db.execute(select(PlayerSelection).where(
        PlayerSelection.session_id == uuid.UUID(session_id)).execution_options(populate_existing=True))).scalars()
    autos = [sel for sel in selections if sel.is_auto]
    assert len(autos) == 2 and all(sel.player_id for sel in autos)


async def test_turn_timeouts_forfeit_and_free_text_timeout(make_user, world, db) -> None:
    users, room = await make_room(make_user, 2)
    session_id = await start(users, room)
    await select_all(users, session_id, world, ["Xavi", "Frank Lampard"])
    players = by_id(users)
    s = await state(users[0], session_id)
    asker = players[s["current_turn_user_id"]]
    await asker.post(f"/api/v1/games/{session_id}/questions",
                     json={"client_action_id": str(uuid.uuid4()), "text": "Is he a captain?"})
    await _expire(db, session_id)
    await engine.handle_timeout(db, uuid.UUID(session_id))
    s = await state(users[0], session_id)
    answered = next(e for e in s["log"] if e["kind"] == "question")
    assert answered["answer"] == "unknown" and answered["answer_source"] == "timeout"
    assert s["current_turn_user_id"] != asker.id

    limit = get_game_config().multiplayer.max_consecutive_timeouts
    for _ in range(limit * 2):
        await _expire(db, session_id)
        await engine.handle_timeout(db, uuid.UUID(session_id))
    final = await state(users[0], session_id)
    assert final["status"] == "completed"
    assert {p["status"] for p in final["participants"]} == {"forfeited"}


async def test_leaving_mid_game(make_user, world, db) -> None:
    users, room = await make_room(make_user, 3)
    session_id = await start(users, room)
    await select_all(users, session_id, world, ["Xavi", "Frank Lampard", "Neymar"])
    leaver = users[2]
    assert (await leaver.post(f"/api/v1/rooms/{room['id']}/leave")).status_code == 200
    s = await state(users[0], session_id)
    statuses = {p["user"]["id"]: p["status"] for p in s["participants"]}
    assert statuses[leaver.id] == "left"
    assert s["current_turn_user_id"] != leaver.id
    after_leaving = await leaver.get("/api/v1/rooms/current")
    assert after_leaving.status_code == 200 and after_leaving.json() is None
    for user in users[:2]:
        await user.post(f"/api/v1/games/{session_id}/leave")
    final = await state(users[0], session_id)
    assert final["status"] == "completed"
    room_row = await db.get(Room, uuid.UUID(room["id"]), populate_existing=True)
    assert room_row.status == "open"  # private rooms return to the lobby


# ------------------------------------------------------------------ matchmaking
async def test_matchmaking_full_match(make_user, world, db, redis) -> None:
    users = [await make_user(f"mm{i}") for i in range(6)]
    for user in users:
        response = await user.post("/api/v1/matchmaking/join")
        assert response.json()["status"] == "waiting"
    matches = await matchmaking.run_matchmaker(db, redis)
    assert len(matches) == 1
    _, session_id, members = matches[0]
    assert len(members) == 5  # max_players taken first, oldest tickets first
    assert int(await redis.zcard(matchmaking.QUEUE_KEY)) == 1
    matched = [u for u in users if uuid.UUID(u.id) in members]
    status = (await matched[0].get("/api/v1/matchmaking/status")).json()
    assert status["status"] == "matched" and status["session_id"] == str(session_id)
    s = await state(matched[0], str(session_id))
    assert s["status"] == "selecting" and len(s["participants"]) == 5
    leftover = next(u for u in users if uuid.UUID(u.id) not in members)
    assert (await leftover.post("/api/v1/matchmaking/cancel")).json()["status"] == "idle"
    assert int(await redis.zcard(matchmaking.QUEUE_KEY)) == 0


async def test_matchmaking_partial_match_after_wait(make_user, world, db, redis, monkeypatch) -> None:
    users = [await make_user(f"pm{i}") for i in range(2)]
    for user in users:
        await user.post("/api/v1/matchmaking/join")
    assert await matchmaking.run_matchmaker(db, redis) == []  # waits for more players first
    monkeypatch.setattr(get_game_config().matchmaking, "partial_match_after_seconds", 0)
    matches = await matchmaking.run_matchmaker(db, redis)
    assert len(matches) == 1 and len(matches[0][2]) == 2
    room = (await users[0].get("/api/v1/rooms/current")).json()
    assert room["kind"] == "matchmade" and room["status"] == "in_game"
    # A matched player cannot queue again or create a room while playing.
    assert (await users[0].post("/api/v1/matchmaking/join")).json()["error"]["code"] == "already_in_room"


async def test_matchmaking_cannot_join_while_in_room(make_user, world) -> None:
    user = await make_user("roomie")
    await user.post("/api/v1/rooms", json={"max_players": 3})
    response = await user.post("/api/v1/matchmaking/join")
    assert response.status_code == 409


async def test_question_templates_catalogue(make_user, world) -> None:
    user = await make_user("tpl")
    catalogue = (await user.get("/api/v1/games/question-templates")).json()
    codes = {t["code"] for t in catalogue["templates"]}
    assert {"nationality_is", "played_for_club", "won_award", "is_retired"} <= codes
    assert {o["value"] for o in catalogue["options"]["continent"]} >= {"EU", "SA", "AF"}
