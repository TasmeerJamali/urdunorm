"""Character rule tests.

Every rule is tested with a real Urdu word, not a synthetic string. A rule that
only works on ``"aXb"`` is not a rule about Urdu.
"""

import unicodedata

import pytest

from urdunorm import chars
from urdunorm.chars import normalize_chars

# --------------------------------------------------------------------------------
# The two merges that must never happen
# --------------------------------------------------------------------------------


def test_aspiration_is_not_merged_into_heh_goal():
    """بھائی (brother) must not become بہائی.

    Merging U+06BE do-chashmi heh into U+06C1 heh goal is the single most common
    normalizer bug in Urdu. It lowers reported WER by destroying a phonemic
    contrast.
    """
    for word in ["بھائی", "بھوک", "کھانا", "پھول", "دودھ", "بھی", "تھا", "چھوٹا"]:
        out = normalize_chars(word, remove_diacritics=True)
        assert chars.DO_CHASHMI_HEH in out, f"{word!r} lost its aspiration: {out!r}"
        assert out == word, f"{word!r} was altered to {out!r}"


def test_bha_and_bah_stay_distinct():
    """بھ and بہ are different sequences and must remain so."""
    aspirated = "بھار"  # with do-chashmi heh
    plain = "بہار"  # with heh goal, "spring"
    assert aspirated != plain
    got_aspirated = normalize_chars(aspirated, remove_diacritics=True)
    got_plain = normalize_chars(plain, remove_diacritics=True)
    assert got_aspirated != got_plain
    assert got_aspirated == aspirated
    assert got_plain == plain


def test_noon_ghunna_is_not_merged_into_noon():
    """ہاں (yes) must not become ہان."""
    for word in ["ہاں", "میں", "نہیں", "کہاں", "یہاں", "دونوں", "ماں"]:
        out = normalize_chars(word, remove_diacritics=True)
        assert out == word, f"{word!r} was altered to {out!r}"
    assert normalize_chars("ہاں", remove_diacritics=True) != "ہان"


def test_barree_yeh_is_not_merged_into_farsi_yeh():
    """کے and کی are different words; ے must survive."""
    assert normalize_chars("کے", remove_diacritics=True) == "کے"
    assert normalize_chars("کے", remove_diacritics=True) != "کی"
    assert normalize_chars("لیے", remove_diacritics=True) == "لیے"


def test_alef_madda_survives():
    """آج (today) must not become اج."""
    for word in ["آج", "آپ", "آنا", "آگ", "آدمی"]:
        assert normalize_chars(word, remove_diacritics=True) == word


def test_retroflex_and_perso_urdu_letters_survive():
    for word in ["ٹماٹر", "ڈاکٹر", "لڑکا", "پانی", "چاول", "ژالہ", "گھر"]:
        assert normalize_chars(word, remove_diacritics=True) == word


# --------------------------------------------------------------------------------
# Unification, one real word per rule
# --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected", "rule"),
    [
        ("علي", "علی", "ARABIC YEH U+064A -> FARSI YEH U+06CC"),
        ("عربي", "عربی", "ARABIC YEH in a common adjective"),
        ("موسى", "موسی", "ALEF MAKSURA U+0649 -> FARSI YEH"),
        ("كتاب", "کتاب", "ARABIC KAF U+0643 -> KEHEH U+06A9"),
        ("كراچي", "کراچی", "both kaf and yeh in one word"),
        ("بهت", "بہت", "ARABIC HEH U+0647 -> HEH GOAL U+06C1"),
        ("مكتبة", "مکتبہ", "TEH MARBUTA U+0629 -> HEH GOAL"),
        ("مکتبۃ", "مکتبہ", "TEH MARBUTA GOAL U+06C3 -> HEH GOAL"),
    ],
)
def test_canonical_map(raw, expected, rule):
    assert normalize_chars(raw, remove_diacritics=True) == expected, rule


def test_heh_with_yeh_above_becomes_heh_goal_with_hamza():
    raw = "ۀ"
    assert normalize_chars(raw, remove_diacritics=True) == "ۂ"


def test_arabic_alef_forms_fold_to_plain_alef():
    """أ إ ٱ carry no Urdu contrast."""
    assert normalize_chars("أحمد", remove_diacritics=True) == "احمد"
    assert normalize_chars("إسلام", remove_diacritics=True) == "اسلام"
    assert normalize_chars("ٱللہ", remove_diacritics=True) == "اللہ"


def test_arabic_alef_folding_can_be_disabled():
    out = normalize_chars("أحمد", remove_diacritics=True, fold_arabic_alef=False)
    assert out == "أحمد"


# --------------------------------------------------------------------------------
# Diacritics
# --------------------------------------------------------------------------------


def test_harakat_stripped_in_eval_kept_in_display():
    vocalized = "مُحَمَّد"
    assert normalize_chars(vocalized, remove_diacritics=True) == "محمد"
    assert normalize_chars(vocalized, remove_diacritics=False) == vocalized


def test_superscript_alef_stripped():
    assert normalize_chars("لہٰذا", remove_diacritics=True) == "لہذا"


def test_hamza_carriers_are_not_stripped_as_diacritics():
    """The critical exclusion: ٔ is a carrier, not a vowel mark.

    ئ U+0626 decomposes under NFD to yeh plus U+0654. If U+0654 were
    treated as a diacritic, کوئی would become کوی.
    """
    for word in ["کوئی", "جاؤ", "لیے", "آئے", "ہوئے", "گئے", "بھائی"]:
        out = normalize_chars(word, remove_diacritics=True)
        assert out == word, f"{word!r} became {out!r}"
    assert chars.HAMZA_ABOVE not in chars.DIACRITICS
    assert chars.HAMZA_BELOW not in chars.DIACRITICS


def test_decomposed_hamza_composes_to_precomposed_form():
    """Text using Farsi yeh plus combining hamza must equal ئ.

    NFC cannot do this: U+0626 decomposes to the *Arabic* yeh, so a corpus that
    already uses U+06CC keeps a dangling mark forever.
    """
    decomposed = "کو" + chars.FARSI_YEH + chars.HAMZA_ABOVE + "ی"
    assert unicodedata.normalize("NFC", decomposed) == decomposed  # NFC is a no-op
    assert normalize_chars(decomposed, remove_diacritics=True) == "کوئی"


def test_decomposed_waw_hamza_composes():
    decomposed = "جا" + chars.WAW + chars.HAMZA_ABOVE
    assert normalize_chars(decomposed, remove_diacritics=True) == "جاؤ"


def test_decomposed_alef_hamza_folds_to_plain_alef():
    """ا + ٔ composes to أ, which then folds to ا.

    This is why the pipeline runs compose and unify a second time.
    """
    decomposed = chars.ALEF + chars.HAMZA_ABOVE + "حمد"
    assert normalize_chars(decomposed, remove_diacritics=True) == "احمد"


# --------------------------------------------------------------------------------
# Controls and presentation forms
# --------------------------------------------------------------------------------


def test_tatweel_removed_in_every_mode():
    assert normalize_chars("کــتاب", remove_diacritics=False) == "کتاب"
    assert normalize_chars("کــتاب", remove_diacritics=True) == "کتاب"


def test_noise_controls_are_deleted():
    """ZWJ, bidi marks, and the BOM carry no boundary information."""
    for control in sorted(chars.FORMAT_CONTROLS):
        raw = f"کتا{control}ب"
        assert normalize_chars(raw, remove_diacritics=True) == "کتاب", (
            f"U+{ord(control):04X} survived"
        )


def test_boundary_controls_become_a_space():
    """ZWNJ and ZWSP mark a word boundary, so they must not be deleted.

    U+200C sits exactly where an Urdu compound boundary falls. Deleting it gives
    the run-together spelling, turning it into a space gives the spaced spelling,
    and the two have different token counts, which changes the WER denominator.
    Converting to a space lets the space-repair lexicon decide.
    """
    for control in sorted(chars.BOUNDARY_CONTROLS):
        raw = f"خوش{control}حال"
        got = normalize_chars(raw, remove_diacritics=True)
        assert got == "خوش حال", f"U+{ord(control):04X} gave {got!r}"


def test_no_control_is_both_deleted_and_spaced():
    assert not (chars.FORMAT_CONTROLS & chars.BOUNDARY_CONTROLS)


def test_zwnj_converges_with_the_spaced_and_joined_spellings():
    """The point of the ZWNJ rule: three encodings, one normalized form."""
    from urdunorm import normalize

    with_zwnj = normalize("کے‌لیے", "eval")
    spaced = normalize("کے لیے", "eval")
    joined = normalize("کیلئے", "eval")
    assert with_zwnj == spaced == joined == "کے لیے"


def test_presentation_forms_folded():
    """PDF-extracted and scraped Urdu is full of these."""
    assert normalize_chars("ﻻہور", remove_diacritics=True) == "لاہور"


def test_presentation_form_ligature_expands_to_phrase():
    """ﷺ expands, because an ASR reference spells the phrase out."""
    out = normalize_chars("ﷺ", remove_diacritics=True)
    assert "صلی" in out or "صلى" in out or len(out) > 5


# --------------------------------------------------------------------------------
# Invariants
# --------------------------------------------------------------------------------


def test_preserved_set_is_never_a_mapping_source():
    for table in (chars.CANONICAL_MAP, chars.ARABIC_ALEF_MAP):
        assert not (set(table) & chars.PRESERVED)


def test_removal_sets_never_touch_preserved():
    for removal in (chars.DIACRITICS, chars.FORMAT_CONTROLS, chars.ALWAYS_REMOVE):
        assert not (removal & chars.PRESERVED)


def test_every_preserved_character_survives_round_trip():
    """Each preserved character alone, and inside a word, must come out intact."""
    for ch in sorted(chars.PRESERVED):
        for probe in (ch, f"ا{ch}ا", f"{ch}کتاب"):
            for strip in (True, False):
                out = normalize_chars(probe, remove_diacritics=strip)
                assert ch in out, (
                    f"U+{ord(ch):04X} lost from {probe!r} "
                    f"(remove_diacritics={strip}): {out!r}"
                )


def test_output_is_nfc():
    for word in ["کوئی", "مُحَمَّد", "آج", "بھائی"]:
        out = normalize_chars(word, remove_diacritics=False)
        assert out == unicodedata.normalize("NFC", out)


def test_empty_and_whitespace_only():
    assert normalize_chars("", remove_diacritics=True) == ""
    assert normalize_chars("   ", remove_diacritics=True) == "   "
