"""Low-level helpers for reading Wikidata entity JSON (wbgetentities / dump format)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.services.football.text import fix_mixed_script

# Properties retained when trimming raw entities for staging.
PLAYER_PROPS = {
    "P31", "P21", "P27", "P1532", "P19", "P569", "P570", "P413", "P54", "P18", "P166", "P2048", "P552",
    "P1559", "P1477", "P1449", "P735", "P734", "P106", "P2031", "P2032", "P641",
}
ITEM_PROPS = {
    "P31", "P279", "P17", "P118", "P30", "P297", "P298", "P1549", "P571", "P576", "P3983", "P2094", "P1448",
    "P641", "P1813", "P1532",
}
QUALIFIER_PROPS = {"P580", "P582", "P585", "P1350", "P1351", "P1642", "P518"}
LABEL_LANGS = ("en", "mul", "es", "pt", "fr", "de", "it", "nl", "pl", "tr")

PRECISION_NAMES = {11: "day", 10: "month", 9: "year", 8: "decade"}
_TIME_RE = re.compile(r"^([+-])(\d+)-(\d{2})-(\d{2})T")


@dataclass
class WikiTime:
    year: int
    date: date | None
    precision: str | None


@dataclass
class Statement:
    id: str | None
    rank: str
    value: Any  # raw datavalue.value
    qualifiers: dict[str, list[Any]] = field(default_factory=dict)

    @property
    def item(self) -> str | None:
        return item_id(self.value)

    def qualifier_item(self, prop: str) -> list[str]:
        return [q for q in (item_id(v) for v in self.qualifiers.get(prop, [])) if q]

    def qualifier_time(self, prop: str) -> WikiTime | None:
        for value in self.qualifiers.get(prop, []):
            parsed = parse_time(value)
            if parsed:
                return parsed
        return None

    def qualifier_int(self, prop: str) -> int | None:
        for value in self.qualifiers.get(prop, []):
            amount = quantity_amount(value)
            if amount is not None:
                return int(amount)
        return None


def item_id(value: Any) -> str | None:
    if isinstance(value, dict) and value.get("entity-type") == "item":
        return value.get("id") or f"Q{value.get('numeric-id')}"
    return None


def parse_time(value: Any) -> WikiTime | None:
    if not isinstance(value, dict) or "time" not in value:
        return None
    julian = value.get("calendarmodel", "").endswith("Q1985786")  # Julian calendar: keep year only
    match = _TIME_RE.match(value["time"])
    if not match:
        return None
    sign, year_s, month_s, day_s = match.groups()
    year = int(year_s) * (-1 if sign == "-" else 1)
    precision = PRECISION_NAMES.get(int(value.get("precision", 9)))
    if precision is None or year < 1800 or year > 2100:
        return None
    parsed_date: date | None = None
    month, day = int(month_s), int(day_s)
    if precision == "day" and not julian and month and day:
        try:
            parsed_date = date(year, month, day)
        except ValueError:
            parsed_date = None
    elif precision == "month" and not julian and month:
        parsed_date = date(year, month, 1)
    return WikiTime(year=year, date=parsed_date, precision=precision if parsed_date or precision in ("year", "decade")
                    else "year")


def quantity_amount(value: Any) -> float | None:
    if isinstance(value, dict) and "amount" in value:
        try:
            return float(value["amount"])
        except (TypeError, ValueError):
            return None
    return None


def statements(entity: dict[str, Any], prop: str, *, include_deprecated: bool = False) -> list[Statement]:
    """Statements for a property, preferred-rank first; deprecated statements are skipped."""
    out: list[Statement] = []
    for claim in entity.get("claims", {}).get(prop, []):
        rank = claim.get("rank", "normal")
        if rank == "deprecated" and not include_deprecated:
            continue
        snak = claim.get("mainsnak", {})
        if snak.get("snaktype") != "value":
            continue
        qualifiers = {
            qprop: [q.get("datavalue", {}).get("value") for q in qsnaks if q.get("snaktype") == "value"]
            for qprop, qsnaks in (claim.get("qualifiers") or {}).items()
        }
        out.append(Statement(id=claim.get("id"), rank=rank, value=snak.get("datavalue", {}).get("value"),
                             qualifiers=qualifiers))
    out.sort(key=lambda s: 0 if s.rank == "preferred" else 1)
    return out


def best_statements(entity: dict[str, Any], prop: str) -> list[Statement]:
    """Wikidata 'truthy' semantics: preferred statements if any exist, otherwise normal ones."""
    all_statements = statements(entity, prop)
    preferred = [s for s in all_statements if s.rank == "preferred"]
    return preferred or all_statements


def item_values(entity: dict[str, Any], prop: str, *, best: bool = False) -> list[str]:
    source = best_statements(entity, prop) if best else statements(entity, prop)
    return [s.item for s in source if s.item]


def first_string(entity: dict[str, Any], prop: str) -> str | None:
    for s in best_statements(entity, prop):
        if isinstance(s.value, str):
            return s.value
        if isinstance(s.value, dict) and "text" in s.value:
            return s.value["text"]
    return None


def monolingual(entity: dict[str, Any], prop: str, lang: str = "en") -> str | None:
    fallback = None
    for s in best_statements(entity, prop):
        if isinstance(s.value, dict) and "text" in s.value:
            if s.value.get("language") == lang:
                return s.value["text"]
            fallback = fallback or s.value["text"]
    return fallback if lang != "en" else None


def label(entity: dict[str, Any], langs: tuple[str, ...] = LABEL_LANGS) -> str | None:
    labels = entity.get("labels", {})
    for lang in langs:
        value = labels.get(lang)
        if value:
            return fix_mixed_script(value["value"] if isinstance(value, dict) else value)
    for value in labels.values():
        return fix_mixed_script(value["value"] if isinstance(value, dict) else value)
    return None


def description(entity: dict[str, Any], lang: str = "en") -> str | None:
    value = entity.get("descriptions", {}).get(lang)
    return (value["value"] if isinstance(value, dict) else value) if value else None


def aliases(entity: dict[str, Any]) -> list[tuple[str, str]]:
    out = []
    for lang, values in entity.get("aliases", {}).items():
        for v in values:
            out.append((fix_mixed_script(v["value"] if isinstance(v, dict) else v), lang))
    return out


def all_labels(entity: dict[str, Any]) -> list[tuple[str, str]]:
    return [((v["value"] if isinstance(v, dict) else v), lang) for lang, v in entity.get("labels", {}).items()]


def sitelinks_count(entity: dict[str, Any]) -> int:
    if "sitelinks_count" in entity:  # trimmed payload
        return int(entity["sitelinks_count"])
    return sum(1 for k in entity.get("sitelinks", {}) if k.endswith("wiki") and k != "commonswiki")


def enwiki_title(entity: dict[str, Any]) -> str | None:
    if "enwiki_title" in entity:
        return entity["enwiki_title"]
    link = entity.get("sitelinks", {}).get("enwiki")
    return link.get("title") if isinstance(link, dict) else None


def trim_entity(entity: dict[str, Any], *, is_player: bool) -> dict[str, Any]:
    """Keep only what the pipeline uses; the full entity can be refetched any time."""
    keep_props = PLAYER_PROPS if is_player else ITEM_PROPS
    claims: dict[str, Any] = {}
    for prop, prop_claims in entity.get("claims", {}).items():
        if prop not in keep_props:
            continue
        trimmed = []
        for claim in prop_claims:
            item = {"id": claim.get("id"), "rank": claim.get("rank"), "mainsnak": {
                "snaktype": claim.get("mainsnak", {}).get("snaktype"),
                "datavalue": claim.get("mainsnak", {}).get("datavalue"),
            }}
            quals = {p: v for p, v in (claim.get("qualifiers") or {}).items() if p in QUALIFIER_PROPS}
            if quals:
                item["qualifiers"] = {
                    p: [{"snaktype": q.get("snaktype"), "datavalue": q.get("datavalue")} for q in qs]
                    for p, qs in quals.items()
                }
            trimmed.append(item)
        claims[prop] = trimmed
    labels = {lang: v for lang, v in entity.get("labels", {}).items() if lang in LABEL_LANGS}
    trimmed_entity: dict[str, Any] = {
        "id": entity["id"],
        "lastrevid": entity.get("lastrevid"),
        "labels": labels,
        "descriptions": {k: v for k, v in entity.get("descriptions", {}).items() if k == "en"},
        "claims": claims,
        "sitelinks_count": sitelinks_count(entity),
        "enwiki_title": enwiki_title(entity),
    }
    if is_player:
        trimmed_entity["aliases"] = {lang: v for lang, v in entity.get("aliases", {}).items() if lang in LABEL_LANGS}
    return trimmed_entity
