"""Name normalisation shared by ingestion (stored columns) and search (query side).

``normalize_name("Zlatan Ibrahimović")`` -> ``"zlatan ibrahimovic"``. Both sides must use the
exact same function or trigram matching degrades.
"""

from __future__ import annotations

import re
import unicodedata

from anyascii import anyascii

_NON_ALNUM = re.compile(r"[^a-z0-9 ]+")
_SPACES = re.compile(r"\s+")


def normalize_name(value: str) -> str:
    text = unicodedata.normalize("NFKC", value or "")
    text = anyascii(text).lower()
    text = text.replace("-", " ").replace("'", "").replace("`", "").replace(".", " ")
    text = _NON_ALNUM.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def sql_like_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# Greek/Cyrillic letters that look identical to Latin ones. Wikidata labels occasionally mix
# scripts inside one word (e.g. a Greek capital alpha in "Arda"), which breaks exact matching.
_HOMOGLYPHS = str.maketrans({
    # Greek capitals A B E Z H I K M N O P T Y X, small omicron
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I",
    "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T",
    "Υ": "Y", "Χ": "X", "ο": "o",
    # Cyrillic capitals A B E K M H O P C T X and small a e o p c y x i j
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H",
    "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X", "а": "a",
    "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x",
    "і": "i", "ј": "j",
})


def _is_latin(char: str) -> bool:
    return char.isalpha() and "LATIN" in unicodedata.name(char, "")


def fix_mixed_script(value: str) -> str:
    """Replace look-alike Greek/Cyrillic letters inside otherwise-Latin words.

    Words written entirely in Greek or Cyrillic are left untouched.
    """
    words = value.split(" ")
    return " ".join(w.translate(_HOMOGLYPHS) if any(_is_latin(c) for c in w) else w for w in words)
