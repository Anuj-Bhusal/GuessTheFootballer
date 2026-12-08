"""Label-based mappings from Wikidata items to internal reference data.

Labels are used (rather than hard-coded QIDs) because they are stable, human-auditable and
cover the long tail of historical/variant items. Unmapped values are reported, not guessed.
"""

from __future__ import annotations

import re

from app.services.football.text import normalize_name

# Ordered: specific before generic.
POSITION_RULES: list[tuple[str, str]] = [
    ("goalkeeper", "GK"), ("goalie", "GK"),
    ("sweeper", "SW"), ("libero", "SW"),
    ("centre back", "CB"), ("center back", "CB"), ("central defender", "CB"), ("centre half", "CB"),
    ("center half", "CB"), ("stopper", "CB"),
    ("left back", "LB"), ("right back", "RB"), ("wing back", "WB"), ("wingback", "WB"),
    ("full back", "FB"), ("fullback", "FB"),
    ("defensive midfielder", "DM"), ("holding midfielder", "DM"), ("defensive midfield", "DM"),
    ("attacking midfielder", "AM"), ("attacking midfield", "AM"), ("playmaker", "AM"),
    ("central midfielder", "CM"), ("centre midfielder", "CM"), ("center midfielder", "CM"),
    ("box to box", "CM"), ("half back", "MF"), ("wing half", "MF"),
    ("wide midfielder", "WM"), ("left midfielder", "WM"), ("right midfielder", "WM"),
    ("midfielder", "MF"), ("midfield", "MF"),
    ("outside forward", "W"), ("winger", "W"), ("wing forward", "W"),
    ("second striker", "SS"), ("inside forward", "SS"), ("supporting striker", "SS"),
    ("centre forward", "CF"), ("center forward", "CF"), ("striker", "CF"),
    ("forward", "FW"), ("attacker", "FW"),
    ("defender", "DF"),
]

CONTINENT_LABELS = {
    "africa": "AF", "asia": "AS", "europe": "EU", "north america": "NA", "south america": "SA",
    "oceania": "OC", "australia": "OC", "insular oceania": "OC", "australian continent": "OC",
    "antarctica": "AN", "americas": None, "eurasia": None,
}

HOME_NATIONS = {"england", "scotland", "wales", "northern ireland"}

DEFAULT_CONFEDERATION_BY_CONTINENT = {"EU": "UEFA", "SA": "CONMEBOL", "NA": "CONCACAF", "AF": "CAF", "AS": "AFC",
                                      "OC": "OFC"}
# Countries whose football confederation differs from their geographic continent.
CONFEDERATION_EXCEPTIONS = {
    "AU": "AFC", "GU": "AFC", "MP": "AFC",
    "IL": "UEFA", "KZ": "UEFA", "TR": "UEFA", "CY": "UEFA", "AM": "UEFA", "AZ": "UEFA", "GE": "UEFA", "RU": "UEFA",
    "GY": "CONCACAF", "SR": "CONCACAF", "GF": "CONCACAF",
}
CONFEDERATION_CONTINENT = {"UEFA": "EU", "CONMEBOL": "SA", "CONCACAF": "NA", "CAF": "AF", "AFC": "AS", "OFC": "OC"}

_FOOTBALL_AWARD = re.compile(
    r"ballon d.?or|golden (boot|ball|shoe|glove|player)|player of the (year|tournament|season|match)|"
    r"footballer of the year|fifa|uefa|conmebol|concacaf|\bcaf\b|\bafc\b|pichichi|kopa|yashin|puskas|"
    r"bravo award|best (player|goalkeeper|young player|xi)|team of the (year|season|tournament)|"
    r"top ?scorer|onze d|guerin d.?oro|world soccer|pfa |fwa |golden foot|laureus",
    re.IGNORECASE,
)
_PRESTIGE = [
    (re.compile(r"ballon d.?or|fifa world player|the best fifa|fifa ballon", re.I), 5),
    (re.compile(r"world cup golden (ball|boot|shoe|glove)|european golden shoe|golden boy|kopa|yashin", re.I), 4),
    (re.compile(r"uefa|conmebol|caf|afc|concacaf|continental|african|asian|south american", re.I), 3),
    (re.compile(r"player of the year|footballer of the year|pfa|fwa|pichichi", re.I), 2),
]

_TEAM_LEVEL = [
    (re.compile(r"\b(?:under|u)[- ]?(\d{2})\b", re.I), None),
    (re.compile(r"\bolympic\b", re.I), "olympic"),
    (re.compile(r"\bnational (?:association )?football b team\b|\b b team\b", re.I), "b"),
]
_WOMEN = re.compile(r"\bwomen|\bladies\b|femenin|feminin|f[eé]minine|frauen|\bdamen\b|\bvrouwen", re.I)
_SKIP_TEAM = re.compile(r"futsal|beach soccer|beach football|indoor|esports|e-sports|rugby|basketball|handball",
                        re.I)
_YOUTH = re.compile(r"\b(?:under|u)[- ]?\d{2}\b|\byouth\b|\bacademy\b|\bjuvenil|\bprimavera\b|\bjunior\b", re.I)


def map_position(label: str | None) -> str | None:
    if not label:
        return None
    norm = normalize_name(label)
    for needle, code in POSITION_RULES:
        if needle in norm:
            return code
    return None


def map_continent(label: str | None) -> str | None:
    if not label:
        return None
    return CONTINENT_LABELS.get(label.strip().lower())


def map_foot(label: str | None) -> str | None:
    if not label:
        return None
    low = label.lower()
    if "ambi" in low or "both" in low:
        return "both"
    if "left" in low:
        return "left"
    if "right" in low:
        return "right"
    return None


def is_football_award(label: str | None, sport_ids: list[str]) -> bool:
    if "Q2736" in sport_ids:
        return True
    return bool(label and _FOOTBALL_AWARD.search(label))


def award_prestige(label: str) -> int:
    for pattern, score in _PRESTIGE:
        if pattern.search(label):
            return score
    return 1


def team_level(label: str) -> str:
    match = _TEAM_LEVEL[0][0].search(label)
    if match:
        age = match.group(1)
        return f"u{age}" if f"u{age}" in {"u23", "u21", "u20", "u19", "u18", "u17", "u16", "u15"} else "other"
    if _TEAM_LEVEL[1][0].search(label):
        return "olympic"
    if _TEAM_LEVEL[2][0].search(label):
        return "b"
    return "senior"


def is_women_label(label: str | None) -> bool:
    return bool(label and _WOMEN.search(label))


def is_skipped_team(label: str | None) -> bool:
    return bool(label and _SKIP_TEAM.search(label))


def is_youth_label(label: str | None) -> bool:
    return bool(label and _YOUTH.search(label))


def looks_like_national_team(team_label: str | None, class_labels: list[str]) -> bool:
    labels = [*(class_labels or []), team_label or ""]
    for text in labels:
        low = text.lower()
        if "national" in low and ("team" in low or "football" in low or "squad" in low):
            return True
    return False


def confederation_for(iso2: str | None, continent_code: str | None, name: str | None) -> str | None:
    if name and name.strip().lower() in HOME_NATIONS:
        return "UEFA"
    if iso2 and iso2.upper() in CONFEDERATION_EXCEPTIONS:
        return CONFEDERATION_EXCEPTIONS[iso2.upper()]
    return DEFAULT_CONFEDERATION_BY_CONTINENT.get(continent_code or "")
