"""Tests for the name key used to match sportsbook names to balldontlie names."""

import pytest

from transform.names import ALIASES, name_key, player_key


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("R.J. Barrett", "RJ Barrett"),  # full stops in initials
        ("Jaren Jackson Jr", "Jaren Jackson Jr."),  # suffix with and without a stop
        ("Jabari Smith Jr", "Jabari Smith"),  # suffix present and absent
        ("Trey Murphy III", "Trey Murphy"),
        ("Ronald Holland II", "ronald holland"),
        ("Luka Doncic", "Luka Dončić"),  # accents
        ("Nikola Jokic", "Nikola Jokić"),
        ("Hugo Gonzalez", "Hugo González"),
        ("De'Aaron Fox", "DeAaron Fox"),  # apostrophe
        ("De’Aaron Fox", "De'Aaron Fox"),  # curly apostrophe
        ("Shai Gilgeous-Alexander", "Shai Gilgeous Alexander"),  # hyphen
        ("  Jayson   Tatum ", "jayson tatum"),  # spaces and case
    ],
)
def test_spellings_of_one_name_share_a_key(one, other):
    assert name_key(one) == name_key(other)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("Jalen Williams", "Jaylin Williams"),
        ("Marcus Morris", "Markieff Morris"),
        ("Seth Curry", "Stephen Curry"),
        ("Keegan Murray", "Kris Murray"),
    ],
)
def test_different_players_keep_different_keys(one, other):
    assert name_key(one) != name_key(other)


@pytest.mark.parametrize("empty", [None, "", "   ", "..."])
def test_name_with_nothing_in_it_has_no_key(empty):
    assert name_key(empty) is None


def test_a_name_that_is_only_a_suffix_word_is_kept():
    # "V" alone is a name, not a suffix to strip.
    assert name_key("V") == "v"


def test_suffix_in_the_middle_of_a_name_is_kept():
    assert name_key("Jr Smith") == "jr smith"


def test_alias_turns_a_short_name_into_the_full_one():
    assert player_key("Herb Jones") == name_key("Herbert Jones")
    assert player_key("Nic Claxton") == name_key("Nicolas Claxton")
    assert player_key("Ace Bailey") == name_key("Airious Bailey")
    assert player_key("Alex Sarr") == name_key("Alexandre Sarr")


def test_name_without_an_alias_is_unchanged():
    assert player_key("Jayson Tatum") == "jayson tatum"
    assert player_key(None) is None


def test_aliases_are_written_as_keys():
    # An alias only works if both sides are already in key form.
    for short, full in ALIASES.items():
        assert name_key(short) == short
        assert name_key(full) == full


def test_team_names_are_turned_into_the_stats_source_spelling():
    from transform.names import team_name

    assert team_name("Los Angeles Clippers") == "LA Clippers"
    assert team_name("Los Angeles Lakers") == "Los Angeles Lakers"
    assert team_name(None) is None
