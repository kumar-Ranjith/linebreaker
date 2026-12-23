"""Turn a person's name into a key that survives small spelling differences.

The Odds API and balldontlie write some names differently: "R.J. Barrett" and
"RJ Barrett", "Jaren Jackson Jr" and "Jaren Jackson Jr.", "Luka Doncic" and
"Luka Dončić". ``name_key`` removes those differences. A few players go by a
short name at sportsbooks; ``ALIASES`` lists them by hand.
"""

import re
import unicodedata

SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}

# Sportsbook name key -> balldontlie name key. Add a line when the nightly
# job logs an unmatched name that is a nickname or short form.
ALIASES = {
    "ace bailey": "airious bailey",
    "alex sarr": "alexandre sarr",
    "herb jones": "herbert jones",
    "nic claxton": "nicolas claxton",
}

# Sportsbook team name -> balldontlie team name, where the two differ.
TEAM_ALIASES = {
    "Los Angeles Clippers": "LA Clippers",
}


def team_name(name: str | None) -> str | None:
    """A sportsbook's team name as balldontlie writes it."""
    return TEAM_ALIASES.get(name, name)


def name_key(name: str | None) -> str | None:
    """Lower case, no accents, no punctuation, no Jr/Sr/II/III suffix."""
    if name is None:
        return None
    # Split accented letters into letter + accent mark, then drop the marks.
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(ch for ch in plain if not unicodedata.combining(ch)).lower()
    plain = re.sub(r"[.'’`]", "", plain)  # R.J. -> rj, De'Aaron -> deaaron
    plain = re.sub(r"[^a-z0-9]+", " ", plain)  # hyphens and anything else -> space
    words = plain.split()
    while len(words) > 1 and words[-1] in SUFFIXES:
        words.pop()
    return " ".join(words) or None


def player_key(name: str | None) -> str | None:
    """``name_key``, then the hand-kept alias if the name has one."""
    key = name_key(name)
    return ALIASES.get(key, key)
