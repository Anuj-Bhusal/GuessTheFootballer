"""Daily Contexto gameplay: guesses, giving up, state, history.

Secrecy: the hidden footballer's identity leaves the server only inside ``answer``, which
is filled in once the user's attempt is over or the challenge date has passed. Guess
feedback describes the relationship to the hidden footballer, never the footballer.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from redis.asyncio import Redis
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound
from app.core.game_config import DIFFICULTIES, DailyConfig, get_game_config
from app.models import DailyAttempt, DailyChallenge, DailyGuess, User, UserStatistics
from app.schemas.daily import (
    AnswerOut,
    AttributeFeedbackOut,
    DailyHistoryItemOut,
    DailyOverviewOut,
    DailyStateOut,
    DailySummaryOut,
    GuessOut,
    GuessResultOut,
)
from app.services.daily.challenges import get_challenge, get_or_create_challenge, next_reset, today
from app.services.daily.feedback import build_feedback
from app.services.daily.ranking import ranking_cache
from app.services.football.facts import load_facts
from app.services.football.profiles import load_profile
from app.services.football.search import resolve_guess
from app.services.football.similarity import compare
from app.services.stats.service import effective_streak, record_daily_result

FINISHED = ("won", "lost", "gave_up")


def daily_score(guess_count: int, difficulty: str, config: DailyConfig) -> int:
    raw = max(config.min_win_score, config.base_score - config.score_penalty_per_extra_guess * (guess_count - 1))
    return round(raw * config.difficulty_multiplier.get(difficulty, 1.0))


def _check_difficulty(difficulty: str) -> None:
    if difficulty not in DIFFICULTIES:
        raise NotFound("Unknown difficulty.", code="unknown_difficulty")


async def _attempt(db: AsyncSession, user_id: uuid.UUID, challenge_id: uuid.UUID,
                   *, lock: bool = False) -> DailyAttempt | None:
    query = select(DailyAttempt).where(DailyAttempt.user_id == user_id, DailyAttempt.challenge_id == challenge_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return (await db.execute(query)).scalar_one_or_none()


async def _locked_attempt(db: AsyncSession, user_id: uuid.UUID, challenge_id: uuid.UUID) -> DailyAttempt:
    await db.execute(pg_insert(DailyAttempt).values(user_id=user_id, challenge_id=challenge_id)
                     .on_conflict_do_nothing())
    attempt = await _attempt(db, user_id, challenge_id, lock=True)
    assert attempt is not None
    return attempt


async def _answer(db: AsyncSession, player_id: uuid.UUID) -> AnswerOut:
    facts = await load_facts(db, player_id)
    senior_clubs = [s.club for s in facts.spells if not s.is_youth]
    return AnswerOut(
        id=facts.id,
        name=facts.name,
        description=facts.description,
        born=facts.birth_date or (str(facts.birth_year) if facts.birth_year else None),
        nationalities=list(dict.fromkeys(n["name"] for n in facts.nationalities)),
        positions=[p["name"] for p in facts.positions],
        clubs=list(dict.fromkeys(senior_clubs))[:12],
        national_teams=[t["name"] for t in facts.senior_teams],
        awards=list(dict.fromkeys(a["name"] for a in facts.awards))[:8],
    )


async def _guesses(db: AsyncSession, attempt_id: uuid.UUID, answer_id: uuid.UUID) -> list[GuessOut]:
    rows = await db.execute(text(
        """
        SELECT g.guess_number, g.player_id, coalesce(p.known_as, p.full_name) AS name, g.similarity, g.rank,
               g.feedback, g.created_at
        FROM game.daily_guesses g JOIN football.players p ON p.id = g.player_id
        WHERE g.attempt_id = :id ORDER BY g.guess_number
        """), {"id": attempt_id})
    return [GuessOut(
        guess_number=r.guess_number, player_id=r.player_id, name=r.name, similarity=r.similarity, rank=r.rank,
        temperature=r.feedback.get("temperature", "cold"),
        attributes=[AttributeFeedbackOut(**a) for a in r.feedback.get("attributes", [])],
        is_correct=r.player_id == answer_id, created_at=r.created_at,
    ) for r in rows]


async def build_state(db: AsyncSession, user: User, challenge: DailyChallenge,
                      config: DailyConfig | None = None) -> DailyStateOut:
    config = config or get_game_config().daily
    current = today(config)
    attempt = await _attempt(db, user.id, challenge.id)
    status = attempt.status if attempt else "not_started"
    guesses = await _guesses(db, attempt.id, challenge.player_id) if attempt else []
    max_attempts = config.max_attempts[challenge.difficulty]
    reveal = status in FINISHED or challenge.challenge_date < current
    guess_count = attempt.guess_count if attempt else 0
    return DailyStateOut(
        date=challenge.challenge_date,
        difficulty=challenge.difficulty,
        status=status,
        playable=challenge.challenge_date == current and status in ("not_started", "in_progress"),
        max_attempts=max_attempts,
        guess_count=guess_count,
        guesses_left=max(max_attempts - guess_count, 0),
        pool_size=max([challenge.pool_size, *(g.rank or 0 for g in guesses)]),
        best_rank=attempt.best_rank if attempt else None,
        score=attempt.score if attempt else 0,
        hint_detail=config.hint_detail[challenge.difficulty],
        guesses=guesses,
        answer=await _answer(db, challenge.player_id) if reveal else None,
        next_reset_at=next_reset(config),
    )


async def get_state(db: AsyncSession, user: User, difficulty: str, on_date: date | None = None) -> DailyStateOut:
    _check_difficulty(difficulty)
    config = get_game_config().daily
    current = today(config)
    if on_date is None or on_date == current:
        challenge = await get_or_create_challenge(db, current, difficulty)
    elif on_date > current:
        raise NotFound("That challenge has not been released yet.", code="challenge_not_found")
    else:
        challenge = await get_challenge(db, on_date, difficulty)
        if challenge is None:
            raise NotFound("There was no challenge on that date.", code="challenge_not_found")
    return await build_state(db, user, challenge, config)


async def overview(db: AsyncSession, user: User) -> DailyOverviewOut:
    config = get_game_config().daily
    current = today(config)
    summaries = []
    for difficulty in DIFFICULTIES:
        challenge = await get_or_create_challenge(db, current, difficulty)
        attempt = await _attempt(db, user.id, challenge.id)
        summaries.append(DailySummaryOut(
            difficulty=difficulty, status=attempt.status if attempt else "not_started",
            max_attempts=config.max_attempts[difficulty], guess_count=attempt.guess_count if attempt else 0,
            best_rank=attempt.best_rank if attempt else None, score=attempt.score if attempt else 0))
    stats = (await db.execute(select(UserStatistics).where(UserStatistics.user_id == user.id))).scalar_one_or_none()
    return DailyOverviewOut(date=current, next_reset_at=next_reset(config),
                            current_streak=effective_streak(stats, current) if stats else 0,
                            difficulties=summaries)


async def submit_guess(db: AsyncSession, redis: Redis | None, user: User, difficulty: str, *,
                       player_id: uuid.UUID | None, name: str | None) -> GuessResultOut:
    _check_difficulty(difficulty)
    config = get_game_config()
    daily = config.daily
    challenge = await get_or_create_challenge(db, today(daily), difficulty)
    picked = await resolve_guess(db, player_id=player_id, name=name)
    ranking = await ranking_cache.get(db, redis, challenge)
    guess_profile = ranking.pool.get(picked.id) or await load_profile(db, picked.id)
    if guess_profile is None:
        raise NotFound("That footballer is not available in this game.", code="player_not_available")

    attempt = await _locked_attempt(db, user.id, challenge.id)
    if attempt.status != "in_progress":
        raise Conflict("You have already finished this challenge.", code="daily_finished")
    max_attempts = daily.max_attempts[difficulty]
    if attempt.guess_count >= max_attempts:
        raise Conflict("No guesses left.", code="no_guesses_left")
    duplicate = (await db.execute(select(DailyGuess.guess_number).where(
        DailyGuess.attempt_id == attempt.id, DailyGuess.player_id == picked.id))).scalar_one_or_none()
    if duplicate is not None:
        raise Conflict(f"You already guessed {picked.name}.", code="already_guessed",
                       details={"guess_number": duplicate})

    result = compare(guess_profile, ranking.target, config.similarity)
    known = ranking.lookup(picked.id)
    # A guess missing from the cached pool (it became eligible after the ranking was built) is placed by score.
    rank = known[0] if known else 1 + sum(1 for _, score in ranking.ranks.values() if score > result.score)
    is_correct = picked.id == challenge.player_id
    if is_correct:
        rank = 1
    feedback = await build_feedback(db, result=result, guess=guess_profile, target=ranking.target, rank=rank,
                                    pool_size=ranking.size, detail=daily.hint_detail[difficulty])
    attempt.guess_count += 1
    db.add(DailyGuess(attempt_id=attempt.id, player_id=picked.id, guess_number=attempt.guess_count,
                      similarity=result.score, rank=rank, feedback=feedback))
    attempt.best_rank = rank if attempt.best_rank is None else min(attempt.best_rank, rank)

    unlocked: list[str] = []
    if is_correct or attempt.guess_count >= max_attempts:
        attempt.status = "won" if is_correct else "lost"
        attempt.score = daily_score(attempt.guess_count, difficulty, daily) if is_correct else 0
        attempt.completed_at = datetime.now(UTC)
        unlocked = await record_daily_result(db, user_id=user.id, won=is_correct, guesses=attempt.guess_count,
                                             score=attempt.score, difficulty=difficulty,
                                             challenge_date=challenge.challenge_date, track_streak=not user.is_guest)
    await db.commit()

    state = await build_state(db, user, challenge, daily)
    guess = next(g for g in state.guesses if g.player_id == picked.id)
    return GuessResultOut(guess=guess, state=state, unlocked_achievements=unlocked)


async def give_up(db: AsyncSession, user: User, difficulty: str) -> DailyStateOut:
    _check_difficulty(difficulty)
    daily = get_game_config().daily
    challenge = await get_or_create_challenge(db, today(daily), difficulty)
    attempt = await _locked_attempt(db, user.id, challenge.id)
    if attempt.status != "in_progress":
        raise Conflict("You have already finished this challenge.", code="daily_finished")
    attempt.status = "gave_up"
    attempt.score = 0
    attempt.completed_at = datetime.now(UTC)
    await record_daily_result(db, user_id=user.id, won=False, guesses=attempt.guess_count, score=0,
                              difficulty=difficulty, challenge_date=challenge.challenge_date,
                              track_streak=not user.is_guest)
    await db.commit()
    return await build_state(db, user, challenge, daily)


async def history(db: AsyncSession, user: User, *, limit: int = 30,
                  before: date | None = None) -> list[DailyHistoryItemOut]:
    current = today()
    rows = await db.execute(text(
        """
        SELECT c.challenge_date, c.difficulty, a.status, a.guess_count, a.best_rank, a.score,
               coalesce(p.known_as, p.full_name) AS answer_name
        FROM game.daily_attempts a
        JOIN game.daily_challenges c ON c.id = a.challenge_id
        JOIN football.players p ON p.id = c.player_id
        WHERE a.user_id = :uid AND (CAST(:before AS date) IS NULL OR c.challenge_date < :before)
        ORDER BY c.challenge_date DESC, array_position(ARRAY['easy','normal','hard']::text[], c.difficulty::text)
        LIMIT :limit
        """), {"uid": user.id, "before": before, "limit": max(1, min(limit, 100))})
    return [DailyHistoryItemOut(
        date=r.challenge_date, difficulty=r.difficulty, status=r.status, guess_count=r.guess_count,
        best_rank=r.best_rank, score=r.score,
        answer_name=r.answer_name if r.status in FINISHED or r.challenge_date < current else None,
    ) for r in rows]
