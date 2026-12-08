"""Names for guest accounts: a famous footballer plus a unique number, e.g. "Zidane #48213".

The names come from this fixed list of well-known players, never from the football
database, so a guest name cannot reveal anything about the private data or a hidden answer.
"""

from __future__ import annotations

import re
import secrets

from anyascii import anyascii

FOOTBALLERS: tuple[str, ...] = (
    "Pelé", "Maradona", "Cruyff", "Beckenbauer", "Zidane", "Ronaldinho", "Ronaldo", "Messi", "Eusébio",
    "Puskás", "Di Stéfano", "Garrincha", "Zico", "Sócrates", "Platini", "Van Basten", "Gullit", "Rijkaard",
    "Baresi", "Maldini", "Baggio", "Totti", "Del Piero", "Pirlo", "Buffon", "Cannavaro", "Nesta", "Xavi",
    "Iniesta", "Puyol", "Casillas", "Raúl", "Figo", "Rui Costa", "Henry", "Bergkamp", "Vieira", "Pires",
    "Shearer", "Lineker", "Charlton", "Bobby Moore", "Best", "Dalglish", "Gerrard", "Lampard", "Scholes",
    "Beckham", "Giggs", "Rooney", "Cantona", "Kane", "Salah", "Mané", "Drogba", "Eto'o", "Weah", "Okocha",
    "Yaya Touré", "Kaká", "Rivaldo", "Romário", "Cafu", "Roberto Carlos", "Neymar", "Marcelo", "Suárez",
    "Forlán", "Cavani", "Batistuta", "Riquelme", "Zanetti", "Agüero", "Di María", "Mascherano", "Valderrama",
    "Higuita", "Falcao", "Hagi", "Stoichkov", "Nedvěd", "Shevchenko", "Yashin", "Lewandowski", "Boniek",
    "Laudrup", "Schmeichel", "Ibrahimović", "Larsson", "Müller", "Matthäus", "Klinsmann", "Lahm", "Neuer",
    "Kroos", "Kahn", "Modrić", "Šuker", "Haaland", "Mbappé", "Griezmann", "Benzema", "Ribéry", "Kanté",
    "Pogba", "Özil", "De Bruyne", "Hazard", "Van Dijk", "Robben", "Sneijder", "Seedorf", "Davids",
    "Kluivert", "Eriksen", "Son", "Nakata", "Cahill", "Donovan", "Pulisic", "Hierro", "Butragueño",
    "Rummenigge", "Gerd Müller", "Eder", "Jairzinho", "Tostão", "Kempes", "Francescoli", "Pantić",
)

# Usernames allow letters, digits and underscores (3–20 characters): a 14-letter name,
# "_" and five digits fit exactly.
_MAX_NAME_CHARS = 14
_NOT_ALNUM = re.compile(r"[^A-Za-z0-9]")


def username_stem(name: str) -> str:
    """ "Di Stéfano" -> "DiStefano", "Eto'o" -> "Etoo" (ASCII letters and digits only)."""
    return _NOT_ALNUM.sub("", anyascii(name))[:_MAX_NAME_CHARS]


def random_guest_name() -> tuple[str, str]:
    """Return ``(username, display_name)``, e.g. ``("Mbappe_48213", "Mbappé #48213")``.

    Uniqueness is enforced by the database; callers retry on a collision. With about 130
    names and 90,000 numbers there are ~12 million combinations.
    """
    name = secrets.choice(FOOTBALLERS)
    number = 10_000 + secrets.randbelow(90_000)
    return f"{username_stem(name)}_{number}", f"{name} #{number}"
