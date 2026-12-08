"""Question evaluator: Yes needs a fact, No needs known data, otherwise Unknown."""

from __future__ import annotations

import uuid

import pytest

from app.services.football.facts import ClubSpellFact, PlayerFacts
from app.services.multiplayer.questions import TEMPLATES, ResolvedParam, evaluate, render_question

ENGLAND, FRANCE, UK = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
UNITED, CHELSEA, MADRID = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
PREMIER = uuid.uuid4()
BALLON = uuid.uuid4()


def facts(**overrides) -> PlayerFacts:
    base = dict(
        id=uuid.uuid4(), name="Test Player", full_name="Test Player", description=None, biography=None,
        gender="male", birth_date=None, birth_year=1985, birth_place=None, birth_country_id=ENGLAND,
        birth_country="England", is_deceased=None, death_year=None, height_cm=180, preferred_foot="right",
        playing_status="retired", career_start_year=2003, career_end_year=2018, club_history_coverage=0.95,
        nationalities=[{"country_id": ENGLAND, "name": "England", "demonym": "English", "type": "citizenship",
                        "continent_id": None, "continent": "Europe", "confederation_id": None,
                        "confederation": "UEFA"}],
        positions=[{"code": "CF", "name": "Centre-forward", "category": "forward", "primary": True}],
        spells=[
            ClubSpellFact(UNITED, "Manchester United", ENGLAND, 2004, 2017, False, False, [PREMIER],
                          ["Premier League"], [ENGLAND]),
            ClubSpellFact(CHELSEA, "Chelsea", ENGLAND, 2003, 2004, False, False, [PREMIER], ["Premier League"],
                          [ENGLAND]),
        ],
        national_teams=[{"id": uuid.uuid4(), "name": "England", "country_id": ENGLAND, "level": "senior",
                         "caps": 120, "goals": 53, "start_year": 2003, "end_year": 2018}],
        awards=[],
    )
    base.update(overrides)
    return PlayerFacts(**base)


def ask(code: str, player: PlayerFacts, *, raw=None, label=None, id=None, number=None) -> str:
    answer, _ = evaluate(TEMPLATES[code], ResolvedParam(raw, label, id=id, number=number), player)
    return answer


def test_club_yes_no_unknown() -> None:
    player = facts()
    assert ask("played_for_club", player, id=UNITED) == "yes"
    assert ask("played_for_club", player, id=MADRID) == "no"  # well-covered career
    sparse = facts(club_history_coverage=0.3)
    assert ask("played_for_club", sparse, id=MADRID) == "unknown"  # gaps: absence is not a "no"
    single = facts(spells=facts().spells[:1])
    assert ask("played_for_club", single, id=MADRID) == "unknown"  # one recorded spell is too thin


def test_awards_never_answer_no() -> None:
    assert ask("won_award", facts(), id=BALLON) == "unknown"
    winner = facts(awards=[{"trophy_id": BALLON, "name": "Ballon d'Or", "year": 2008}])
    assert ask("won_award", winner, id=BALLON) == "yes"


def test_missing_attributes_are_unknown() -> None:
    blank = facts(height_cm=None, preferred_foot=None, birth_year=None, birth_country_id=None, birth_country=None,
                  playing_status=None, positions=[], nationalities=[], national_teams=[])
    assert ask("taller_than", blank, number=180) == "unknown"
    assert ask("left_footed", blank) == "unknown"
    assert ask("born_before", blank, number=1990) == "unknown"
    assert ask("born_in_country", blank, id=FRANCE, label="France") == "unknown"
    assert ask("is_retired", blank) == "unknown"  # retirement is never assumed from age
    assert ask("position_category", blank, raw="forward") == "unknown"
    assert ask("nationality_is", blank, id=FRANCE) == "unknown"
    assert ask("senior_international", blank) == "unknown"  # no record is not "never capped"


def test_known_attributes() -> None:
    player = facts()
    assert ask("taller_than", player, number=175) == "yes"
    assert ask("taller_than", player, number=185) == "no"
    assert ask("born_before", player, number=1990) == "yes"
    assert ask("born_in_decade", player, number=1980) == "yes"
    assert ask("nationality_is", player, id=ENGLAND) == "yes"
    assert ask("nationality_is", player, id=FRANCE) == "no"
    assert ask("continent_is", player, raw="EU", label="Europe") == "yes"
    assert ask("confederation_is", player, raw="CONMEBOL", label="CONMEBOL") == "no"
    assert ask("position_category", player, raw="forward") == "yes"
    assert ask("position_category", player, raw="goalkeeper") == "no"
    assert ask("caps_over", player, number=100) == "yes"
    assert ask("played_in_league", player, id=PREMIER) == "yes"
    assert ask("played_in_country", player, id=ENGLAND) == "yes"
    assert ask("career_in_decade", player, number=2010) == "yes"
    assert ask("career_in_decade", player, number=1990) == "no"


def test_birth_country_is_not_nationality() -> None:
    # French national born in England: nationality and birth country are separate facts.
    player = facts(nationalities=[{"country_id": FRANCE, "name": "France", "demonym": "French", "type": "citizenship",
                                   "continent_id": None, "continent": "Europe", "confederation_id": None,
                                   "confederation": "UEFA"}], national_teams=[])
    assert ask("born_in_country", player, id=ENGLAND, label="England") == "yes"
    assert ask("nationality_is", player, id=ENGLAND) == "no"
    assert ask("nationality_is", player, id=FRANCE) == "yes"


def test_uk_birthplace_does_not_answer_home_nation_questions() -> None:
    player = facts(birth_country_id=UK, birth_country="United Kingdom")
    assert ask("born_in_country", player, id=ENGLAND, label="England") == "unknown"


def test_status_questions() -> None:
    assert ask("is_deceased", facts(playing_status="active")) == "no"
    assert ask("is_deceased", facts(playing_status="retired")) == "unknown"
    assert ask("is_deceased", facts(is_deceased=True)) == "yes"
    assert ask("is_active", facts(is_deceased=True)) == "no"
    assert ask("is_retired", facts(playing_status="active")) == "no"


@pytest.mark.parametrize("asked,recorded,expected", [
    ("FB", ["LB"], "yes"),  # a left-back is a full-back
    ("LB", ["FB"], "unknown"),  # only the general position is known
    ("LB", ["CB"], "no"),  # a specific, different defensive position is known
    ("GK", ["CF"], "no"),
])
def test_position_hierarchy(asked: str, recorded: list[str], expected: str) -> None:
    category = {"LB": "defender", "FB": "defender", "CB": "defender", "CF": "forward"}
    player = facts(positions=[{"code": c, "name": c, "category": category[c], "primary": i == 0}
                              for i, c in enumerate(recorded)])
    assert ask("position_is", player, raw=asked) == expected


def test_question_text_is_rendered_server_side() -> None:
    template = TEMPLATES["played_for_club"]
    text = render_question(template, ResolvedParam(str(UNITED), "Manchester United", id=UNITED))
    assert text == "Has the footballer played for Manchester United?"
