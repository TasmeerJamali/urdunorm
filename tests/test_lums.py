"""Tests for the faithful WER We Stand reproduction.

These tests pin behaviour we believe is wrong. That is the point: the module
exists to validate our harness against their published table, so if any of these
start passing "correctly" the reproduction has drifted.
"""

import pytest

from urdunorm import lums, normalize

# --------------------------------------------------------------------------------
# The five-character punctuation class
# --------------------------------------------------------------------------------


def test_punctuation_class_is_exactly_five_characters():
    assert {"،", ".", "!", "'", '"'} == lums.PUNCTUATION
    assert len(lums.PUNCTUATION) == 5


def test_the_urdu_full_stop_is_not_in_their_punctuation_class():
    """The single most consequential omission in their scorer.

    ۔ U+06D4 is what ends an Urdu sentence, so "removing punctuation"
    leaves it attached to every sentence-final word.
    """
    assert "۔" not in lums.PUNCTUATION
    assert lums.normalize_reference("یہ ٹھیک ہے۔") == "یہ ٹھیک ہے۔"


def test_other_urdu_punctuation_also_survives():
    for mark in ["؟", "؛", "٪"]:
        assert mark not in lums.PUNCTUATION
        assert mark in lums.normalize_reference(f"کیا{mark}")


def test_the_five_characters_are_removed():
    assert lums.normalize_reference("لاہور، کراچی") == "لاہور کراچی"
    assert lums.normalize_reference('وہ "ہاں" کہا!') == "وہ ہاں کہا"


def test_reference_normalization_collapses_whitespace():
    assert lums.normalize_reference("  یہ    ہے  ") == "یہ ہے"


# --------------------------------------------------------------------------------
# Hypothesis side
# --------------------------------------------------------------------------------


def test_disfluency_markers_are_removed():
    """Their stated rule, for Seamless output."""
    assert lums.normalize_hypothesis("#um یہ ٹھیک ہے") == "یہ ٹھیک ہے"
    assert lums.normalize_hypothesis("یہ #uh ٹھیک") == "یہ ٹھیک"


def test_a_bare_hash_is_not_a_disfluency():
    r"""Their regex is #\S+, which needs a character after the hash.

    This matters for a claim we do not make: if Latin were stripped before the
    disfluency pass, #um would already be a bare # and their stated rule could
    never have fired. So Latin is probably not stripped first.
    """
    assert "#" not in lums.RECONSTRUCTED_CHARSET
    assert lums.normalize_hypothesis("یہ # ٹھیک") == "یہ ٹھیک"


def test_hypothesis_whitelist_drops_the_urdu_full_stop():
    """Asymmetry in action: ۔ survives on the reference, dies on the hypothesis."""
    assert "۔" not in lums.RECONSTRUCTED_CHARSET
    assert lums.normalize_hypothesis("یہ ٹھیک ہے۔") == "یہ ٹھیک ہے"
    assert lums.normalize_reference("یہ ٹھیک ہے۔") == "یہ ٹھیک ہے۔"


def test_the_asymmetry_manufactures_an_error():
    """The concrete consequence, on a hypothesis that is otherwise perfect."""
    sentence = "یہ ٹھیک ہے۔"
    reference = lums.normalize_reference(sentence)
    hypothesis = lums.normalize_hypothesis(sentence)
    assert reference != hypothesis
    assert reference.split()[-1] == "ہے۔"
    assert hypothesis.split()[-1] == "ہے"


def test_a_custom_charset_can_be_passed_for_sensitivity_analysis():
    """chars.json is missing, so the whitelist has to be a parameter."""
    tiny = frozenset(" ابج")
    assert lums.normalize_hypothesis("ابج دہو", charset=tiny) == "ابج"
    assert lums.normalize_hypothesis("دہو", charset=tiny) == ""


def test_dataset_recovered_set_is_44_characters():
    """Recovered by diffing all 471 released raw and cleaned transcriptions."""
    assert len(lums._RECOVERED_FROM_DATASET) == 44


def test_reconstructed_charset_adds_harakat_and_digits():
    """The recovered set alone is a lower bound; the validated set is wider.

    The dataset diff cannot see characters that never occur in the 471
    references. Their own notebook proves the five harakat are in chars.json, and
    adding the eight missing ASCII digits is what closes most of the residual
    against their published table.
    """
    extra = lums.RECONSTRUCTED_CHARSET - lums._RECOVERED_FROM_DATASET
    assert extra == set("ًَُِّ") | set("023567 89".replace(" ", ""))
    assert len(lums.RECONSTRUCTED_CHARSET) == 57


def test_removed_set_is_18_characters():
    assert len(lums.REMOVED_BY_DATASET_CLEANING) == 18


def test_the_two_recovered_sets_are_disjoint():
    """Both come from the same diff, so an overlap means one was misread."""
    assert not (lums._RECOVERED_FROM_DATASET & lums.REMOVED_BY_DATASET_CLEANING)


def test_charset_uses_arabic_yeh_not_farsi_yeh():
    """Their reference text contains both and unifies neither.

    U+064A is in the recovered set because it occurs in their references. That is
    the divergence from our eval mode, stated rather than hidden.
    """
    assert "ي" in lums.RECONSTRUCTED_CHARSET  # U+064A
    assert "ی" in lums.RECONSTRUCTED_CHARSET  # U+06CC


def test_charset_preserves_aspiration_and_nasalization():
    """Whatever else is wrong with it, it does not merge the phonemic pairs."""
    assert "ھ" in lums.RECONSTRUCTED_CHARSET
    assert "ں" in lums.RECONSTRUCTED_CHARSET
    assert "ے" in lums.RECONSTRUCTED_CHARSET
    assert "آ" in lums.RECONSTRUCTED_CHARSET


def test_charset_drops_hamza_on_the_line():
    """ء U+0621 standalone hamza is removed, while ئ and ؤ survive."""
    assert "ء" not in lums.RECONSTRUCTED_CHARSET
    assert "ئ" in lums.RECONSTRUCTED_CHARSET
    assert "ؤ" in lums.RECONSTRUCTED_CHARSET


def test_only_two_digits_occur_in_their_references():
    """Which is why the dataset diff alone could not settle the digit question."""
    digits = {c for c in lums._RECOVERED_FROM_DATASET if c.isdigit()}
    assert digits == {"1", "4"}


def test_validated_charset_holds_every_ascii_digit():
    digits = {c for c in lums.RECONSTRUCTED_CHARSET if c.isdigit()}
    assert digits == set("0123456789")


# --------------------------------------------------------------------------------
# The released dataset's cleaning
# --------------------------------------------------------------------------------


def test_newline_becomes_a_word_boundary_not_a_join():
    """The step order that reproduces 471 of 471 released rows.

    Their repo's own clean() strips at the end and reproduces only 366. The
    difference changes the token count, which changes the WER denominator.
    """
    assert lums.clean_like_released_dataset("ہم نے\nجی جی") == "ہم نے جی جی"


def test_nbsp_becomes_a_space():
    assert lums.clean_like_released_dataset("ہم نے") == "ہم نے"


def test_dataset_cleaning_uses_the_recovered_set_not_the_validated_one():
    """The dataset cleaning and chars.json are different transforms.

    The released transcription column strips harakat. chars.json keeps them. Using
    the wider set here would stop reproducing the 471 released rows.
    """
    assert "ُ" in lums.RECONSTRUCTED_CHARSET
    assert "ُ" not in lums._RECOVERED_FROM_DATASET


def test_cleaning_removes_the_urdu_full_stop_and_harakat():
    got = lums.clean_like_released_dataset("مُحَمَّد ہے۔")
    assert "۔" not in got
    assert "ُ" not in got


def test_cleaning_can_leave_a_trailing_space():
    """Five released transcriptions end in a space, which clean() cannot produce.

    Deletion happens after the strip, so a stripped-then-deleted final character
    leaves the space that preceded it.
    """
    assert lums.clean_like_released_dataset("ہاں ۔") == "ہاں "


def test_cleaning_is_not_idempotent_in_the_whitespace_it_leaves():
    """Recorded, not fixed. Idempotence is our property, not theirs."""
    once = lums.clean_like_released_dataset("ہاں ۔")
    assert once.endswith(" ")


# --------------------------------------------------------------------------------
# Relationship to the symmetric lums-compat mode
# --------------------------------------------------------------------------------


def test_lums_compat_mode_shares_the_punctuation_class():
    from urdunorm.segment import LUMS_PUNCTUATION

    assert LUMS_PUNCTUATION == lums.PUNCTUATION


def test_lums_compat_mode_is_symmetric_unlike_the_reproduction():
    """The mode we report under applies one transform to both sides."""
    sentence = "یہ ٹھیک ہے۔"
    assert normalize(sentence, "lums-compat") == normalize(
        normalize(sentence, "lums-compat"), "lums-compat"
    )


def test_lums_compat_mode_does_more_than_the_reproduction():
    """We unify characters where they do not, and say so in the notes."""
    assert normalize("كتاب", "lums-compat") == "کتاب"
    assert lums.normalize_reference("كتاب") == "كتاب"


@pytest.mark.parametrize(
    "text",
    ["", " ", "۔", "#um", "#", "\n", "abc", "123"],
)
def test_no_crash_on_edge_cases(text):
    lums.normalize_reference(text)
    lums.normalize_hypothesis(text)
    lums.clean_like_released_dataset(text)
