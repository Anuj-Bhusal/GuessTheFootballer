"""Validation of transformed players before loading.

Invalid individual facts are dropped (and reported) rather than rejecting the whole player,
so one bad statement does not cost an otherwise good record. Nothing is "repaired" by
inventing values: a bad value becomes NULL.
"""

from __future__ import annotations

from ingestion.transformers.wikidata import Issue, NPlayer

MIN_BIRTH_YEAR = 1850
MIN_PLAYING_AGE = 13


def validate_player(player: NPlayer, current_year: int) -> list[Issue]:
    issues: list[Issue] = []

    def warn(code: str, message: str) -> None:
        issues.append(Issue(player.qid, "warning", code, message))

    if len(player.full_name) > 255:
        player.full_name = player.full_name[:255]
    if player.known_as and len(player.known_as) > 255:
        player.known_as = player.known_as[:255]

    if player.birth and not (MIN_BIRTH_YEAR <= player.birth.year <= current_year - MIN_PLAYING_AGE):
        warn("implausible_birth_year", f"birth year {player.birth.year} discarded")
        player.birth = None
    if player.death and player.birth and player.death.year < player.birth.year:
        warn("death_before_birth", "date of death precedes birth; death discarded")
        player.death = None
        player.is_deceased = None
    if player.death and player.death.year > current_year:
        warn("future_death", "date of death in the future discarded")
        player.death = None
        player.is_deceased = None
    if player.height_cm is not None and not 130 <= player.height_cm <= 230:
        warn("implausible_height", f"height {player.height_cm}cm discarded")
        player.height_cm = None

    birth_year = player.birth.year if player.birth else None
    kept_spells = []
    for spell in player.spells:
        if spell.start and spell.end and spell.end.year < spell.start.year:
            warn("spell_end_before_start", f"spell at {spell.club_qid}: end before start; end discarded")
            spell.end = None
        if spell.start and spell.start.year > current_year + 1:
            warn("spell_in_future", f"spell at {spell.club_qid} starts in the future; dropped")
            continue
        if birth_year and spell.start and spell.start.year < birth_year + 8:
            warn("spell_before_age_8", f"spell at {spell.club_qid} starts before age 8; dropped")
            continue
        if spell.appearances is not None and not 0 <= spell.appearances <= 2000:
            spell.appearances = None
        if spell.goals is not None and not 0 <= spell.goals <= 1500:
            spell.goals = None
        kept_spells.append(spell)
    player.spells = kept_spells

    for intl in player.international:
        if intl.caps is not None and not 0 <= intl.caps <= 300:
            intl.caps = None
        if intl.goals is not None and not 0 <= intl.goals <= 250:
            intl.goals = None
        if intl.start_year and intl.end_year and intl.end_year < intl.start_year:
            intl.end_year = None

    if player.career_start_year and birth_year and player.career_start_year < birth_year + MIN_PLAYING_AGE:
        warn("career_start_too_early", "career start before age 13 discarded")
        player.career_start_year = None
    if player.career_end_year and player.career_start_year and player.career_end_year < player.career_start_year:
        warn("career_end_before_start", "career end before start discarded")
        player.career_end_year = None
    if player.career_end_year and player.career_end_year > current_year:
        player.career_end_year = None
    if player.is_deceased and player.playing_status == "active":
        player.playing_status = "retired"
    return issues
