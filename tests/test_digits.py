"""Numeral tests."""

import pytest

from urdunorm import digits
from urdunorm.digits import integer_to_words, numbers_to_words, unify_digits


def test_three_numeral_systems_fold_to_ascii():
    assert unify_digits("١٢٣") == "123"  # Arabic-Indic U+0660..
    assert unify_digits("۱۲۳") == "123"  # Extended Arabic-Indic U+06F0..
    assert unify_digits("123") == "123"


def test_mixed_systems_in_one_sentence():
    raw = "۱۹۹۸ میں ١٥ فیصد اور 25 گنا"
    assert unify_digits(raw) == "1998 میں 15 فیصد اور 25 گنا"


def test_fold_to_urdu_digits():
    assert unify_digits("123", target="urdu") == "۱۲۳"
    assert unify_digits("١٢٣", target="urdu") == "۱۲۳"


def test_unknown_target_raises():
    with pytest.raises(ValueError, match="unknown digit target"):
        unify_digits("1", target="roman")


def test_arabic_decimal_and_thousands_separators_fold():
    assert unify_digits("۳٫۵") == "3.5"
    assert unify_digits("۱٬۰۰۰") == "1,000"


def test_digits_do_not_touch_urdu_letters():
    word = "پانی"
    assert unify_digits(word) == word


def test_has_digits():
    assert digits.has_digits("۵")
    assert digits.has_digits("abc5")
    assert not digits.has_digits("پانی")


# --------------------------------------------------------------------------------
# Spoken form. The word tables are unreviewed, so these tests pin the *structure*
# and read the expected words from the table rather than hardcoding them twice.
# --------------------------------------------------------------------------------

UNITS = digits._ONES_TO_99
SCALES = digits._SCALES


def test_all_hundred_units_present():
    assert set(UNITS) == set(range(100))
    assert all(word.strip() for word in UNITS.values())


def test_unit_words_are_unique():
    """Two different numbers spelling the same word would be a table typo."""
    seen: dict[str, int] = {}
    duplicates = []
    for value, word in UNITS.items():
        if word in seen:
            duplicates.append((seen[word], value, word))
        seen[word] = value
    assert not duplicates, f"duplicate number words: {duplicates}"


@pytest.mark.parametrize("value", [0, 1, 9, 10, 19, 20, 50, 99])
def test_small_integers_use_the_table_directly(value):
    assert integer_to_words(value) == UNITS[value]


def test_hundreds_thousands_and_south_asian_scales():
    assert integer_to_words(100) == f"{UNITS[1]} {SCALES['hundred']}"
    assert integer_to_words(200) == f"{UNITS[2]} {SCALES['hundred']}"
    assert integer_to_words(1000) == f"{UNITS[1]} {SCALES['thousand']}"
    assert integer_to_words(100_000) == f"{UNITS[1]} {SCALES['lakh']}"
    assert integer_to_words(10_000_000) == f"{UNITS[1]} {SCALES['crore']}"
    assert integer_to_words(10**9) == f"{UNITS[1]} {SCALES['arab']}"


def test_lakh_not_million():
    """South Asian grouping: 10^6 is ten lakh, never one million."""
    out = integer_to_words(1_000_000)
    assert out == f"{UNITS[10]} {SCALES['lakh']}"


def test_compound_number():
    assert integer_to_words(1500) == (
        f"{UNITS[1]} {SCALES['thousand']} {UNITS[5]} {SCALES['hundred']}"
    )
    assert integer_to_words(2026) == (f"{UNITS[2]} {SCALES['thousand']} {UNITS[26]}")


def test_negative_numbers():
    assert integer_to_words(-5) == f"{SCALES['minus']} {UNITS[5]}"


def test_numbers_too_large_are_left_as_digits():
    """Better to emit the digits than to emit something wrong."""
    huge = 10**14
    assert integer_to_words(huge) == str(huge)
    assert numbers_to_words(str(huge)) == str(huge)


def test_numbers_to_words_in_a_sentence():
    assert numbers_to_words("25 فیصد") == f"{UNITS[25]} فیصد"


def test_grouping_commas_are_one_number():
    """1,500 is fifteen hundred, not one and five hundred."""
    assert numbers_to_words("1,500") == integer_to_words(1500)


def test_decimal_read_digit_by_digit():
    assert numbers_to_words("3.5") == f"{UNITS[3]} {SCALES['point']} {UNITS[5]}"
    assert numbers_to_words("0.25") == (
        f"{UNITS[0]} {SCALES['point']} {UNITS[2]} {UNITS[5]}"
    )


def test_leading_zero_reads_as_a_sequence():
    """A leading zero means an id or a time, not a quantity."""
    assert numbers_to_words("09") == f"{UNITS[0]} {UNITS[9]}"
    assert numbers_to_words("007") == f"{UNITS[0]} {UNITS[0]} {UNITS[7]}"


def test_numbers_to_words_leaves_urdu_untouched():
    assert numbers_to_words("پانی") == "پانی"


def test_numbers_to_words_is_idempotent_on_its_own_output():
    once = numbers_to_words("25 فیصد")
    assert numbers_to_words(once) == once
