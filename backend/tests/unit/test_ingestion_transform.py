"""Wikidata → normalised model transformation and validation, on hand-built payloads.

The fixtures use the real Wikidata JSON shape (claims, ranks, qualifiers, datavalues) but
fictional entities, so the tests pin down behaviour without depending on live data.
"""

from __future__ import annotations

from typing import Any

from ingestion.sources.wikidata import parse as wd
from ingestion.transformers.wikidata import NIntlSpell, NPlayer, NSpell, WikidataTransformer
from ingestion.validators.player import validate_player

CURRENT_YEAR = 2026
FOOTBALLER, MALE, CM = "Q937857", "Q6581097", "Q174728"
GREGORIAN = "http://www.wikidata.org/entity/Q1985727"


# ---------------------------------------------------------------- payload builders
def item(qid: str) -> dict[str, Any]:
    return {"entity-type": "item", "id": qid}


def when(year: int, month: int = 0, day: int = 0, precision: int = 11) -> dict[str, Any]:
    return {"time": f"+{year:04d}-{month:02d}-{day:02d}T00:00:00Z", "precision": precision, "calendarmodel": GREGORIAN}


def qty(amount: float, unit: str = "1") -> dict[str, Any]:
    return {"amount": f"+{amount}", "unit": f"http://www.wikidata.org/entity/{unit}" if unit != "1" else "1"}


def claim(value: Any, *, rank: str = "normal", qualifiers: dict[str, list[Any]] | None = None,
          sid: str | None = None) -> dict[str, Any]:
    return {
        "id": sid,
        "rank": rank,
        "mainsnak": {"snaktype": "value", "datavalue": {"value": value}},
        "qualifiers": {prop: [{"snaktype": "value", "datavalue": {"value": v}} for v in values]
                       for prop, values in (qualifiers or {}).items()},
    }


def entity(qid: str, label: str, claims: dict[str, list[dict]] | None = None, sitelinks: int = 0) -> dict[str, Any]:
    links = {f"x{i}wiki": {"title": label} for i in range(sitelinks)}
    return {"id": qid, "labels": {"en": {"language": "en", "value": label}}, "claims": claims or {},
            "sitelinks": links, "lastrevid": 7}


# Referenced items: countries, continent labels, a position, clubs, a league, a national team,
# an award and the "loan" transaction type.
ITEMS = {
    "Q90001": entity("Q90001", "Arcadia", {"P297": [claim("AC")], "P30": [claim(item("Q90050"))]}),
    "Q90002": entity("Q90002", "Borduria", {"P297": [claim("BD")], "P30": [claim(item("Q90051"))]}),
    "Q90050": entity("Q90050", "South America"),
    "Q90051": entity("Q90051", "Europe"),
    "Q90010": entity("Q90010", "forward"),
    "Q90020": entity("Q90020", "Arcadia City FC", {"P17": [claim(item("Q90001"))], "P118": [claim(item("Q90030"))]}),
    "Q90021": entity("Q90021", "Borduria United", {"P17": [claim(item("Q90002"))]}),
    "Q90030": entity("Q90030", "Arcadian Premier Division", {"P17": [claim(item("Q90001"))], "P3983": [claim(qty(1))]}),
    "Q90040": entity("Q90040", "Arcadia national football team",
                     {"P31": [claim(item("Q6979593"))], "P17": [claim(item("Q90001"))]}),
    "Q90060": entity("Q90060", "Golden Boot of Arcadia", {"P641": [claim(item("Q2736"))]}),
    "Q90070": entity("Q90070", "loan"),
}


def player_entity(qid: str = "Q91000", *, extra: dict[str, list[dict]] | None = None,
                  spells: list[dict] | None = None) -> dict[str, Any]:
    claims: dict[str, list[dict]] = {
        "P106": [claim(item(FOOTBALLER))],
        "P21": [claim(item(MALE))],
        "P569": [claim(when(1990, 5, 17)), claim(when(1900, 1, 1), rank="deprecated")],
        "P27": [claim(item("Q90001")), claim(item("Q90002"))],
        "P1532": [claim(item("Q90001"))],
        "P413": [claim(item("Q90010"))],
        "P2048": [claim(qty(181, CM))],
        "P54": spells if spells is not None else [
            claim(item("Q90020"), sid="s1",
                  qualifiers={"P580": [when(2009, precision=9)], "P582": [when(2016, precision=9)],
                              "P1350": [qty(210)], "P1351": [qty(95)]}),
            claim(item("Q90021"), sid="s2",
                  qualifiers={"P580": [when(2012, precision=9)], "P582": [when(2013, precision=9)],
                              "P1642": [item("Q90070")]}),
            claim(item("Q90040"), sid="s3", qualifiers={"P580": [when(2011, precision=9)], "P1350": [qty(64)]}),
        ],
        "P166": [claim(item("Q90060"), qualifiers={"P585": [when(2015, precision=9)]})],
    }
    claims.update(extra or {})
    return entity(qid, "Test Striker", claims, sitelinks=12)


def transform(players: dict[str, dict]) -> Any:
    return WikidataTransformer(players, ITEMS, current_year=CURRENT_YEAR).run()


# ---------------------------------------------------------------- parsing primitives
def test_time_parsing_keeps_precision() -> None:
    day = wd.parse_time(when(1990, 5, 17))
    year = wd.parse_time(when(1990, precision=9))
    assert (day.year, day.precision, str(day.date)) == (1990, "day", "1990-05-17")
    assert (year.year, year.precision, year.date) == (1990, "year", None)
    assert wd.parse_time(when(1700, 1, 1)) is None  # out of the plausible range


def test_deprecated_statements_are_ignored() -> None:
    births = wd.statements(player_entity(), "P569")
    assert [wd.parse_time(s.value).year for s in births] == [1990]


# ---------------------------------------------------------------- transformation
def test_player_is_mapped_with_provenance_ids() -> None:
    result = transform({"Q91000": player_entity()})
    player = result.players["Q91000"]

    assert player.full_name == "Test Striker" and player.gender == "male"
    assert (player.birth.year, player.birth.precision) == (1990, "day")
    assert player.height_cm == 181
    assert player.sitelinks == 12 and player.revision == 7
    # Citizenship (P27) and sporting nationality (P1532) stay separate.
    assert player.citizenships == ["Q90001", "Q90002"]
    assert player.sporting_nationalities == ["Q90001"]
    assert player.positions == [("FW", "Q90010", True)]

    # P54 splits into club spells and national-team spells; loans are recognised.
    spells = {s.club_qid: s for s in player.spells}
    assert set(spells) == {"Q90020", "Q90021"}
    assert (spells["Q90020"].appearances, spells["Q90020"].goals, spells["Q90020"].is_loan) == (210, 95, False)
    assert spells["Q90021"].is_loan is True
    assert [(i.team_qid, i.caps) for i in player.international] == [("Q90040", 64)]
    assert [(a.trophy_qid, a.year) for a in player.awards] == [("Q90060", 2015)]
    # Statement ids are kept so every fact can be traced back to its source statement.
    assert spells["Q90020"].statement_id == "s1"

    # Reference entities were built too.
    assert result.leagues["Q90030"].tier == 1
    assert result.clubs["Q90020"].leagues[0][0] == "Q90030"
    assert result.countries["Q90001"].iso2 == "AC"


def test_playing_status_is_never_guessed() -> None:
    # Every spell has ended, but nothing says the player retired: status stays unknown.
    unknown = transform({"Q91000": player_entity()}).players["Q91000"]
    assert unknown.playing_status is None and unknown.career_end_year is None

    # An open, recent senior spell is positive evidence of being active.
    active_spells = [claim(item("Q90020"), qualifiers={"P580": [when(CURRENT_YEAR - 2, precision=9)]})]
    active = transform({"Q91001": player_entity("Q91001", spells=active_spells)}).players["Q91001"]
    assert active.playing_status == "active"

    # An explicit end of career (P2032) means retired.
    retired = transform({"Q91002": player_entity("Q91002", extra={"P2032": [claim(when(2019, precision=9))]})})
    assert retired.players["Q91002"].playing_status == "retired"
    assert retired.players["Q91002"].career_end_year == 2019

    # A date of death implies no longer playing.
    deceased = transform({"Q91003": player_entity("Q91003", extra={"P570": [claim(when(2020, 3, 1))]})})
    assert deceased.players["Q91003"].is_deceased is True
    assert deceased.players["Q91003"].playing_status == "retired"


def test_non_footballers_and_unlabelled_entities_are_rejected_not_loaded() -> None:
    painter = entity("Q92000", "Some Painter", {"P106": [claim(item("Q1028181"))]})
    nameless = player_entity("Q92001")
    nameless["labels"] = {}
    result = transform({"Q92000": painter, "Q92001": nameless})
    assert result.players == {}
    assert {(i.record_ref, i.code) for i in result.issues} >= {("Q92000", "not_a_footballer"),
                                                                ("Q92001", "missing_name")}


def test_one_broken_record_does_not_abort_the_batch() -> None:
    broken = player_entity("Q93000")
    broken["claims"]["P2048"] = [claim({"amount": "+180", "unit": None})]  # malformed unit
    result = transform({"Q93000": broken, "Q93001": player_entity("Q93001")})
    assert "Q93001" in result.players and "Q93000" not in result.players
    assert ("Q93000", "transform_failed") in {(i.record_ref, i.code) for i in result.issues}


# ---------------------------------------------------------------- validation
def _player(**overrides: Any) -> NPlayer:
    base: dict[str, Any] = dict(
        qid="Q94000", full_name="Test Keeper", known_as="Test Keeper", native_name=None, gender="male",
        birth=wd.parse_time(when(1990, 5, 17)), birth_place=None, birth_country_qid=None, death=None,
        is_deceased=None, height_cm=190, preferred_foot=None, playing_status=None, career_start_year=2008,
        career_end_year=None, description=None, wikipedia_title=None, image_file=None, sitelinks=5, revision=1)
    base.update(overrides)
    return NPlayer(**base)


def test_validation_drops_only_the_bad_facts() -> None:
    player = _player(
        height_cm=95,
        spells=[
            NSpell("Q1", wd.parse_time(when(2010, precision=9)), wd.parse_time(when(2008, precision=9)),
                   False, False, 3000, 10, "a"),
            NSpell("Q2", wd.parse_time(when(1993, precision=9)), None, False, False, None, None, "b"),
            NSpell("Q3", wd.parse_time(when(2012, precision=9)), wd.parse_time(when(2015, precision=9)),
                   False, False, 90, 12, "c"),
        ],
        international=[NIntlSpell("Q9", 2012, 2010, 999, 5, "d")],
    )
    issues = validate_player(player, CURRENT_YEAR)
    codes = {i.code for i in issues}

    assert {"implausible_height", "spell_end_before_start", "spell_before_age_8"} <= codes
    assert player.height_cm is None                                  # bad value → NULL, never "fixed"
    assert [s.club_qid for s in player.spells] == ["Q1", "Q3"]       # the age-3 spell is dropped
    assert player.spells[0].end is None and player.spells[0].appearances is None
    assert (player.spells[1].appearances, player.spells[1].goals) == (90, 12)  # good facts untouched
    assert (player.international[0].caps, player.international[0].end_year) == (None, None)
    assert player.full_name == "Test Keeper"                         # the record itself survives


def test_validation_rejects_impossible_dates() -> None:
    player = _player(birth=wd.parse_time(when(2024, 1, 1)), death=wd.parse_time(when(2030, 1, 1)), is_deceased=True)
    codes = {i.code for i in validate_player(player, CURRENT_YEAR)}
    assert {"implausible_birth_year", "future_death"} <= codes
    assert player.birth is None and player.death is None and player.is_deceased is None


def test_deceased_player_cannot_be_active() -> None:
    player = _player(death=wd.parse_time(when(2020, 1, 1)), is_deceased=True, playing_status="active")
    validate_player(player, CURRENT_YEAR)
    assert player.playing_status == "retired"
