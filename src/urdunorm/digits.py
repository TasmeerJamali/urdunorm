"""Numeral normalization for Urdu.

Two separate jobs, and they are separate on purpose:

``unify_digits``
    Fold the three numeral systems that appear in Urdu text onto one. Lossless,
    safe, on in ``eval`` mode.

``numbers_to_words``
    Rewrite a digit string as its Urdu spoken form. Lossy and opinionated, so it
    is off by default. It matters for ASR scoring because a reference transcript
    usually spells numbers out while a model may emit digits, or the reverse. The
    word lists live in ``data/numbers_units.tsv`` and ``data/numbers_scales.tsv``
    so a native speaker can review them without reading Python.
"""

from __future__ import annotations

import re
from typing import Final

from ._data import load_number_scales, load_number_units

# --------------------------------------------------------------------------------
# Digit systems
# --------------------------------------------------------------------------------

ASCII_DIGITS: Final = "0123456789"
ARABIC_INDIC: Final = "٠١٢٣٤٥٦٧٨٩"  # U+0660 .. U+0669
EXTENDED_ARABIC_INDIC: Final = "۰۱۲۳۴۵۶۷۸۹"  # U+06F0 .. U+06F9

#: Every non-ASCII digit mapped to its ASCII equivalent. ASCII is the canonical
#: target: it is what every downstream tool tokenizes predictably.
_DIGIT_MAP: Final[dict[str, str]] = {
    **dict(zip(ARABIC_INDIC, ASCII_DIGITS)),
    **dict(zip(EXTENDED_ARABIC_INDIC, ASCII_DIGITS)),
}
_DIGIT_TABLE: Final = str.maketrans(_DIGIT_MAP)

#: Arabic decimal separator and thousands separator. Folded onto their ASCII
#: equivalents so ``۳٫۵`` and ``3.5`` compare equal.
_NUMERIC_PUNCT: Final = str.maketrans({"٫": ".", "٬": ","})

ALL_DIGITS: Final[frozenset[str]] = frozenset(
    ASCII_DIGITS + ARABIC_INDIC + EXTENDED_ARABIC_INDIC
)


def unify_digits(text: str, *, target: str = "ascii") -> str:
    """Fold Arabic-Indic and extended Arabic-Indic digits onto one system.

    Args:
        text: Input text.
        target: ``"ascii"`` for ``0-9``, ``"urdu"`` for ``۰-۹``.

    Returns:
        Text with a single numeral system.

    Raises:
        ValueError: If ``target`` is not a known system.
    """
    if target == "ascii":
        return text.translate(_DIGIT_TABLE).translate(_NUMERIC_PUNCT)
    if target == "urdu":
        text = text.translate(_DIGIT_TABLE).translate(_NUMERIC_PUNCT)
        return text.translate(str.maketrans(ASCII_DIGITS, EXTENDED_ARABIC_INDIC))
    raise ValueError(f"unknown digit target: {target!r}")


# --------------------------------------------------------------------------------
# Spoken form
# --------------------------------------------------------------------------------

# Urdu number words 0 to 99 are almost entirely irregular and cannot be generated
# from a tens-plus-units rule. The table is data, not code.
_ONES_TO_99: Final[dict[int, str]] = load_number_units()
_SCALES: Final[dict[str, str]] = load_number_scales()

# South Asian scale structure, largest first. Urdu groups by hundred after
# thousand: lakh is 10^5 and crore is 10^7, not 10^6 and 10^9.
_SCALE_VALUES: Final[tuple[tuple[int, str], ...]] = (
    (10**11, "kharab"),
    (10**9, "arab"),
    (10**7, "crore"),
    (10**5, "lakh"),
    (1000, "thousand"),
    (100, "hundred"),
)

#: A digit run, optionally with grouping commas and one decimal part.
_NUMBER_RE: Final = re.compile(r"\d[\d,]*(?:\.\d+)?")

#: Largest integer we will spell out. Above this the spoken form is not a single
#: number word sequence anyway, and a year-like or id-like digit run is better
#: left alone than mangled.
MAX_SPELLABLE: Final = 10**13


def _int_to_words(value: int) -> str:
    """Spell a non-negative integer in Urdu.

    Returns an empty string for values at or above :data:`MAX_SPELLABLE`, which
    the caller treats as "leave the digits alone".
    """
    if value >= MAX_SPELLABLE:
        return ""
    if value == 0:
        return _ONES_TO_99[0]
    parts: list[str] = []
    remaining = value
    for scale_value, scale_key in _SCALE_VALUES:
        if remaining >= scale_value:
            count = remaining // scale_value
            remaining %= scale_value
            head = _int_to_words(count)
            if not head:
                return ""
            parts.append(head)
            parts.append(_SCALES[scale_key])
    if remaining:
        parts.append(_ONES_TO_99[remaining])
    return " ".join(parts)


def _digits_individually(digits: str) -> str:
    """Read a digit run one digit at a time, the way years and ids are read."""
    return " ".join(_ONES_TO_99[int(d)] for d in digits)


def integer_to_words(value: int) -> str:
    """Return the Urdu spoken form of ``value``.

    Args:
        value: Any integer. Negative values are prefixed with ``منفی``.

    Returns:
        The spoken form, or the decimal digits unchanged if the value is too
        large to spell.
    """
    if value < 0:
        head = _int_to_words(-value)
        return f"{_SCALES['minus']} {head}" if head else str(value)
    return _int_to_words(value) or str(value)


def numbers_to_words(text: str, *, max_spellable: int = MAX_SPELLABLE) -> str:
    """Replace digit runs in ``text`` with their Urdu spoken form.

    Grouping commas inside a number are dropped before parsing, so ``1,500``
    reads as fifteen hundred rather than as one and five hundred. A decimal part
    is read digit by digit after ``اعشاریہ``, which is how Urdu speakers
    read decimals.

    Digit runs too long to spell are left exactly as they are. Silently emitting
    something wrong would be worse than emitting the digits.

    Args:
        text: Input with digits already unified to ASCII.
        max_spellable: Values at or above this are left as digits.

    Returns:
        Text with numbers spelled out.
    """

    def replace(match: re.Match[str]) -> str:
        raw = match.group(0)
        int_part, _, frac_part = raw.partition(".")
        int_part = int_part.replace(",", "")
        if not int_part:
            return raw
        try:
            value = int(int_part)
        except ValueError:  # pragma: no cover - regex guarantees digits
            return raw
        if value >= max_spellable:
            return raw
        # A leading zero means the run is being read as a sequence, not a
        # quantity: phone numbers, codes, times like 09.
        head = (
            _digits_individually(int_part)
            if int_part.startswith("0") and len(int_part) > 1
            else integer_to_words(value)
        )
        if not frac_part:
            return head
        return f"{head} {_SCALES['point']} {_digits_individually(frac_part)}"

    return _NUMBER_RE.sub(replace, text)


def has_digits(text: str) -> bool:
    """Return True if ``text`` contains a digit in any of the three systems."""
    return any(ch in ALL_DIGITS for ch in text)
