"""Tests for the shipped data files and their loader.

These files are edited by hand by people who are reviewing Urdu, not Python. The
loader must reject a malformed edit loudly, because a silently skipped row is a
silently wrong WER number.
"""

import unicodedata

import pytest

from urdunorm import PRESERVED
from urdunorm._data import DataFileError, load_merges, load_numbers
from urdunorm.chars import DIACRITICS, FORMAT_CONTROLS, normalize_chars

# --------------------------------------------------------------------------------
# Hygiene of the shipped lexicon
# --------------------------------------------------------------------------------


def test_lexicon_is_not_empty():
    assert len(load_merges()) >= 20


def test_lexicon_entries_are_nfc():
    """A row typed in a decomposed form would never match normalized text."""
    for rule in load_merges():
        for field in (rule.variant, rule.canonical):
            assert field == unicodedata.normalize("NFC", field), rule


def test_lexicon_entries_are_already_character_normalized():
    """Every entry must survive the character pipeline unchanged.

    Space repair runs after character normalization, so a rule written with an
    Arabic kaf or a stray diacritic can never fire. This test is the reason the
    lexicon works at all.
    """
    broken = []
    for rule in load_merges():
        for field in (rule.variant, rule.canonical):
            normalized = normalize_chars(field, remove_diacritics=True)
            if normalized != field:
                broken.append((field, normalized))
    assert not broken, (
        "lexicon entries that character normalization would rewrite, so they can "
        f"never match: {broken}"
    )


def test_lexicon_entries_contain_no_junk_characters():
    for rule in load_merges():
        for field in (rule.variant, rule.canonical):
            assert not (set(field) & FORMAT_CONTROLS), rule
            assert not (set(field) & DIACRITICS), rule
            assert "ـ" not in field, rule
            assert field == field.strip(), rule
            assert "  " not in field, rule


def test_lexicon_canonical_forms_are_stable_under_the_lexicon():
    """Applying the lexicon to a canonical form must be a no-op.

    Otherwise normalization is not idempotent, and the result depends on how many
    times you run it.
    """
    from urdunorm.segment import repair_spaces

    for rule in load_merges():
        assert repair_spaces(rule.canonical) == rule.canonical, rule


def test_lexicon_variants_actually_change_something():
    from urdunorm.segment import repair_spaces

    for rule in load_merges():
        assert repair_spaces(rule.variant) == rule.canonical, rule


def test_lexicon_has_no_single_character_variants():
    """A one-character variant would fire far too often to be safe."""
    for rule in load_merges():
        assert len(rule.variant) >= 2, rule


def test_lexicon_preserves_aspiration_exactly():
    """No lexicon rule may add or drop a do-chashmi heh.

    Unlike the nasal below, aspiration has no positional spelling rule. A rule
    that changed the count of ھ would be performing the merge this
    package exists to forbid.
    """
    for rule in load_merges():
        assert rule.variant.count("ھ") == rule.canonical.count("ھ"), (
            f"rule {rule.variant!r} -> {rule.canonical!r} changes the count of "
            "U+06BE do-chashmi heh, which is phonemic and has no positional variant"
        )


def test_lexicon_preserves_nasalization_allowing_the_positional_rule():
    """Nasal count is preserved, but ں may become ن when joined.

    Urdu writes noon ghunna only in word-final position. Nasalization in the
    middle of a word is written with plain noon. So joining
    کیوں کہ into کیونکہ correctly turns the ں into a
    ن, and joining حالاں کہ into حالانکہ does the
    same. The nasal is not lost, it is respelled.

    What must never happen is the nasal disappearing altogether, which is why
    this checks the combined count.
    """
    for rule in load_merges():
        before = rule.variant.count("ں") + rule.variant.count("ن")
        after = rule.canonical.count("ں") + rule.canonical.count("ن")
        assert before == after, (
            f"rule {rule.variant!r} -> {rule.canonical!r} changes the total nasal "
            f"count from {before} to {after}, so a nasal was added or lost rather "
            "than respelled"
        )


def test_noon_ghunna_only_shifts_to_noon_when_it_stops_being_word_final():
    """Guard the positional rule itself, so it cannot be used as an excuse.

    A rule may only replace ں with ن if the ں was
    word-final in the variant and the join makes it medial.
    """
    for rule in load_merges():
        lost = rule.variant.count("ں") - rule.canonical.count("ں")
        if lost <= 0:
            continue
        variant_tokens = rule.variant.split()
        canonical_tokens = rule.canonical.split()
        assert len(canonical_tokens) < len(variant_tokens), (
            f"rule {rule.variant!r} -> {rule.canonical!r} drops a ں "
            "without joining tokens, so the positional rule does not apply"
        )
        final_nasals = sum(1 for token in variant_tokens if token.endswith("ں"))
        assert lost <= final_nasals, (
            f"rule {rule.variant!r} -> {rule.canonical!r} drops {lost} "
            f"ں but only {final_nasals} were word-final"
        )


def test_lexicon_notes_are_optional():
    """Reviewers should not have to count tabs to leave a note blank."""
    assert any(rule.note == "" for rule in load_merges())


def test_preserved_set_is_documented_and_non_empty():
    assert len(PRESERVED) >= 10
    assert "ھ" in PRESERVED
    assert "ں" in PRESERVED


# --------------------------------------------------------------------------------
# Number tables
# --------------------------------------------------------------------------------


def test_units_table_is_complete():
    units = load_numbers("units")
    assert set(units) == set(range(100))


def test_units_table_is_character_normalized():
    for value, word in load_numbers("units").items():
        assert normalize_chars(word, remove_diacritics=True) == word, (value, word)


def test_units_table_words_are_urdu_not_latin():
    for value, word in load_numbers("units").items():
        assert not any("a" <= ch.lower() <= "z" for ch in word), (value, word)


def test_scales_table_has_the_required_keys():
    scales = load_numbers("scales")
    for key in (
        "hundred",
        "thousand",
        "lakh",
        "crore",
        "arab",
        "kharab",
        "point",
        "minus",
    ):
        assert key in scales


def test_scales_are_character_normalized():
    for key, word in load_numbers("scales").items():
        assert normalize_chars(word, remove_diacritics=True) == word, (key, word)


def test_unknown_numbers_section_raises():
    with pytest.raises(DataFileError, match="unknown numbers section"):
        load_numbers("ordinals")


# --------------------------------------------------------------------------------
# The loader rejects bad edits
# --------------------------------------------------------------------------------


def test_loader_rejects_a_row_with_too_few_fields(tmp_path, monkeypatch):
    from urdunorm import _data

    _data.reset_caches()
    monkeypatch.setattr(_data, "_read_text", lambda _f: "v\tc\tcat\tnote\nonly-one\n")
    with pytest.raises(DataFileError, match="tab-separated fields"):
        _data.load_merges()
    _data.reset_caches()


def test_loader_rejects_a_self_mapping_row(tmp_path, monkeypatch):
    from urdunorm import _data

    _data.reset_caches()
    monkeypatch.setattr(
        _data, "_read_text", lambda _f: "v\tc\tcat\tnote\nکتاب\tکتاب\tcompound\t\n"
    )
    with pytest.raises(DataFileError, match="maps to itself"):
        _data.load_merges()
    _data.reset_caches()


def test_loader_rejects_a_duplicate_variant(monkeypatch):
    from urdunorm import _data

    _data.reset_caches()
    body = "v\tc\tcat\tnote\nاسکا\tاس کا\tp\t\nاسکا\tان کا\tp\t\n"
    monkeypatch.setattr(_data, "_read_text", lambda _f: body)
    with pytest.raises(DataFileError, match="duplicate variant"):
        _data.load_merges()
    _data.reset_caches()


def test_loader_rejects_a_chain(monkeypatch):
    """X -> y together with y -> z makes the result order dependent."""
    from urdunorm import _data

    _data.reset_caches()
    body = "v\tc\tcat\tnote\nالف\tبے\tp\t\nبے\tجیم\tp\t\n"
    monkeypatch.setattr(_data, "_read_text", lambda _f: body)
    with pytest.raises(DataFileError, match="both a variant and the canonical"):
        _data.load_merges()
    _data.reset_caches()


def test_loader_rejects_a_file_with_no_header(monkeypatch):
    from urdunorm import _data

    _data.reset_caches()
    monkeypatch.setattr(_data, "_read_text", lambda _f: "# only a comment\n")
    with pytest.raises(DataFileError, match="no header row"):
        _data.load_merges()
    _data.reset_caches()


def test_loader_rejects_an_incomplete_units_table(monkeypatch):
    from urdunorm import _data

    _data.reset_caches()
    monkeypatch.setattr(_data, "_read_text", lambda _f: "value\tword\n0\tصفر\n")
    with pytest.raises(DataFileError, match="missing values"):
        _data.load_numbers("units")
    _data.reset_caches()


def test_loader_rejects_a_non_integer_unit_value(monkeypatch):
    from urdunorm import _data

    _data.reset_caches()
    monkeypatch.setattr(_data, "_read_text", lambda _f: "value\tword\nzero\tصفر\n")
    with pytest.raises(DataFileError, match="not an integer"):
        _data.load_numbers("units")
    _data.reset_caches()


def test_comments_and_blank_lines_are_ignored(monkeypatch):
    from urdunorm import _data

    _data.reset_caches()
    body = (
        "# a comment\n"
        "\n"
        "variant\tcanonical\tcategory\tnote\n"
        "# another comment\n"
        "اسکا\tاس کا\tpostposition\ttest\n"
        "\n"
    )
    monkeypatch.setattr(_data, "_read_text", lambda _f: body)
    rules = _data.load_merges()
    assert len(rules) == 1
    assert rules[0].variant == "اسکا"
    _data.reset_caches()


def test_data_is_a_real_package_not_a_namespace_package():
    """urdunorm/data must have an __init__.py, or Python 3.9 cannot read it.

    ``importlib.resources.files()`` on 3.9 resolves a package through
    ``spec.origin``. For a namespace package that is ``None`` and the call raises
    ``TypeError: expected str, bytes or os.PathLike object, not NoneType``.
    Newer Pythons handle it, so this only shows up on the oldest supported
    version, which is exactly the kind of break a matrix exists to catch.
    """
    import urdunorm.data

    assert urdunorm.data.__file__ is not None, (
        "urdunorm/data/__init__.py is missing, so the rule files are "
        "unreadable on Python 3.9"
    )
    assert urdunorm.data.__spec__ is not None
    assert urdunorm.data.__spec__.origin is not None
