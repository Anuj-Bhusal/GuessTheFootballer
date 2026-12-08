from __future__ import annotations

import pytest

from app.services.football.text import fix_mixed_script, normalize_name, sql_like_escape


@pytest.mark.parametrize("raw,expected", [
    ("Zlatan Ibrahimović", "zlatan ibrahimovic"),
    ("Kylian Mbappé", "kylian mbappe"),
    ("Jay-Jay Okocha", "jay jay okocha"),
    ("N'Golo Kanté", "ngolo kante"),
    ("  Thomas   Müller ", "thomas muller"),
    ("Mesut Özil", "mesut ozil"),
    ("Son Heung-min", "son heung min"),
])
def test_normalize_name(raw: str, expected: str) -> None:
    assert normalize_name(raw) == expected


def test_fix_mixed_script_only_touches_latin_words() -> None:
    assert fix_mixed_script("Αrda Güler") == "Arda Güler"  # Greek capital alpha
    assert fix_mixed_script("Андрей Аршавин") == "Андрей Аршавин"  # all-Cyrillic is legitimate
    assert fix_mixed_script("Ολυμπιακός") == "Ολυμπιακός"


def test_sql_like_escape() -> None:
    assert sql_like_escape("50%_" + "\\") == r"50\%\_\\"
