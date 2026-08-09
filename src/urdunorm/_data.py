"""Loaders for the reviewable data files shipped inside the package.

Every rule a native Urdu speaker might want to check lives in a TSV under
``src/urdunorm/data/``, not in Python. This module is the only place that reads
them.

TSV conventions, identical in every file:

* Tab separated. Never comma: Urdu text contains ``،`` and a comma format
  invites confusion with it.
* ``#`` starts a comment line. Blank lines are ignored.
* The first non-comment line is a header naming the columns.
* Trailing whitespace on a line is stripped, but never inside a field, because a
  space is meaningful data in the segmentation files.
"""

from __future__ import annotations

from functools import cache
from importlib.resources import files as _resource_files
from typing import NamedTuple

_DATA_PACKAGE = "urdunorm.data"


class DataFileError(ValueError):
    """Raised when a shipped data file is malformed.

    Loud by design. A silently skipped bad row is a silently wrong WER number.
    """


def _read_text(filename: str) -> str:
    return _resource_files(_DATA_PACKAGE).joinpath(filename).read_text(encoding="utf-8")


def _rows(
    filename: str, *, expected_columns: int, optional_trailing: int = 0
) -> list[list[str]]:
    """Parse a shipped TSV into rows, excluding comments and the header.

    Trailing columns may be omitted rather than left as empty fields. A reviewer
    editing these files by hand should not have to count tabs to leave a comment
    column blank.

    Args:
        filename: File name inside ``urdunorm/data``.
        expected_columns: Full width of a data row.
        optional_trailing: How many of the rightmost columns may be omitted.
            Omitted columns come back as empty strings.

    Returns:
        The data rows, each padded to ``expected_columns`` fields.

    Raises:
        DataFileError: On a row with the wrong number of fields, or no header.
    """
    minimum = expected_columns - optional_trailing
    rows: list[list[str]] = []
    header_seen = False
    for lineno, raw_line in enumerate(_read_text(filename).splitlines(), start=1):
        line = raw_line.rstrip("\r\n").rstrip("\t ")
        if not line or line.lstrip().startswith("#"):
            continue
        if not header_seen:
            header_seen = True
            # Treating the first non-comment line as the header regardless of
            # content means a file whose header was deleted silently loses its
            # first rule. Header columns are ASCII field names, so a line
            # carrying Urdu is data, not a header.
            if any("\u0600" <= ch <= "\u06ff" for ch in line):
                raise DataFileError(
                    f"{filename}:{lineno}: expected a header row naming the "
                    f"columns, found what looks like data: {line!r}"
                )
            continue
        fields = line.split("\t")
        if not minimum <= len(fields) <= expected_columns:
            want = (
                str(expected_columns)
                if minimum == expected_columns
                else f"{minimum} to {expected_columns}"
            )
            raise DataFileError(
                f"{filename}:{lineno}: expected {want} tab-separated fields, "
                f"found {len(fields)}: {line!r}"
            )
        fields += [""] * (expected_columns - len(fields))
        rows.append(fields)
    if not header_seen:
        raise DataFileError(f"{filename}: no header row found")
    return rows


class MergeRule(NamedTuple):
    """One entry of the space-repair lexicon.

    Attributes:
        variant: The spelling as it appears in the wild.
        canonical: The spelling both reference and hypothesis are folded to.
        category: Linguistic bucket, for reporting which class of repair fired.
        note: Free text for the reviewer. Never used by code.
    """

    variant: str
    canonical: str
    category: str
    note: str


@cache
def load_merges() -> tuple[MergeRule, ...]:
    """Load ``space_merges.tsv``.

    Returns:
        The lexicon, sorted longest variant first so that a longer entry always
        wins over a shorter one that is its prefix.

    Raises:
        DataFileError: On a duplicate variant, an empty field, or a rule whose
            variant equals its canonical form.
    """
    rules: list[MergeRule] = []
    seen: dict[str, str] = {}
    for fields in _rows("space_merges.tsv", expected_columns=4, optional_trailing=1):
        variant, canonical, category, note = fields
        if not variant or not canonical:
            raise DataFileError(
                f"space_merges.tsv: empty variant or canonical in {fields!r}"
            )
        if not category.strip():
            raise DataFileError(
                f"space_merges.tsv: {variant!r} has an empty category, which "
                "would show up as an unnamed bucket in the attribution report"
            )
        if variant == canonical:
            raise DataFileError(
                f"space_merges.tsv: {variant!r} maps to itself, which is a no-op"
            )
        if variant in seen:
            raise DataFileError(
                f"space_merges.tsv: duplicate variant {variant!r}, already maps to "
                f"{seen[variant]!r}"
            )
        seen[variant] = canonical
        rules.append(MergeRule(variant, canonical, category, note))
    # A variant that is itself the canonical form of another rule would make the
    # lexicon order dependent. Catch it rather than letting it bite silently.
    canonicals = {r.canonical for r in rules}
    for rule in rules:
        if rule.variant in canonicals:
            raise DataFileError(
                f"space_merges.tsv: {rule.variant!r} is both a variant and the "
                "canonical form of another rule, so the result depends on order"
            )
    return tuple(sorted(rules, key=lambda r: (-len(r.variant), r.variant)))


@cache
def load_number_units() -> dict[int, str]:
    """Load ``numbers_units.tsv``, the Urdu words for the integers 0 to 99.

    Returns:
        ``{value: word}`` for every value in 0..99.

    Raises:
        DataFileError: On a non-integer value, a duplicate, an empty word, or a
            gap in 0..99.
    """
    table: dict[int, str] = {}
    for fields in _rows("numbers_units.tsv", expected_columns=2):
        value_text, word = fields
        try:
            value = int(value_text)
        except ValueError as exc:
            raise DataFileError(
                f"numbers_units.tsv: {value_text!r} is not an integer"
            ) from exc
        if value in table:
            raise DataFileError(f"numbers_units.tsv: duplicate value {value}")
        if not word:
            raise DataFileError(f"numbers_units.tsv: empty word for {value}")
        table[value] = word
    missing = sorted(set(range(100)) - table.keys())
    if missing:
        raise DataFileError(
            f"numbers_units.tsv: missing values {missing[:10]}"
            f"{' and more' if len(missing) > 10 else ''}"
        )
    return table


@cache
def load_number_scales() -> dict[str, str]:
    """Load ``numbers_scales.tsv``, the multiplier and connective words.

    Returns:
        ``{key: word}``.

    Raises:
        DataFileError: On a duplicate key or a missing required key.
    """
    scales: dict[str, str] = {}
    for fields in _rows("numbers_scales.tsv", expected_columns=3, optional_trailing=1):
        key, word, _note = fields
        if key in scales:
            raise DataFileError(f"numbers_scales.tsv: duplicate key {key!r}")
        scales[key] = word
    required = {
        "hundred",
        "thousand",
        "lakh",
        "crore",
        "arab",
        "kharab",
        "point",
        "minus",
    }
    missing_keys = sorted(required - scales.keys())
    if missing_keys:
        raise DataFileError(f"numbers_scales.tsv: missing keys {missing_keys}")
    return scales


def load_numbers(section: str) -> dict[int, str] | dict[str, str]:
    """Dispatch to the number table named by ``section``.

    Args:
        section: ``"units"`` or ``"scales"``.

    Returns:
        The requested table.

    Raises:
        DataFileError: On an unknown section name. Callers that want a precisely
            typed result should call :func:`load_number_units` or
            :func:`load_number_scales` directly.
    """
    if section == "units":
        return load_number_units()
    if section == "scales":
        return load_number_scales()
    raise DataFileError(f"unknown numbers section: {section!r}")


def reset_caches() -> None:
    """Clear every data-file cache.

    Only tests need this, and only because they patch the file reader to feed the
    loader deliberately malformed input.
    """
    load_merges.cache_clear()
    load_number_units.cache_clear()
    load_number_scales.cache_clear()
