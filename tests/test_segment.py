"""Space repair, punctuation, and tokenization tests."""

import pytest

from urdunorm._data import MergeRule, load_merges
from urdunorm.segment import (
    SpaceRepairer,
    collapse_whitespace,
    is_latin_token,
    lowercase_latin,
    repair_spaces,
    strip_punctuation,
    tokenize,
)

# --------------------------------------------------------------------------------
# The substring trap. This is the test that matters most in this file.
# --------------------------------------------------------------------------------


def test_merge_rules_never_match_inside_a_longer_token():
    """اسکاٹ لینڈ must survive the اسکا rule.

    A substring implementation of the lexicon rewrites Scotland into
    اس کاٹ لینڈ. Whole-token matching is not an optimization here, it is
    the difference between a correct normalizer and a corrupted corpus.
    """
    assert repair_spaces("اسکاٹ لینڈ") == "اسکاٹ لینڈ"


@pytest.mark.parametrize(
    "token",
    [
        "اسکاٹ",  # Scotland, contains اسکا
        "اسکول",  # school
        "اسکیم",  # scheme
        "انکار",  # refusal, contains انکا
        "انکشاف",  # revelation
        "جسکارڈ",  # a made-up but plausible loan token
        "کسکٹ",
    ],
)
def test_longer_tokens_containing_a_variant_are_untouched(token):
    assert repair_spaces(token) == token


def test_repair_fires_on_the_exact_token():
    assert repair_spaces("اسکا گھر") == "اس کا گھر"
    assert repair_spaces("یہ کیلئے ہے") == "یہ کے لیے ہے"


def test_unattested_homograph_risks_stay_parked():
    """کس* is still parked, and must stay that way.

    The candidates file flagged four joined forms as sitting inside unrelated CLE
    paradigms. Corpus inspection cleared three of them: across 210k tokens of
    Urdu Wikipedia, all 56 occurrences of the ان and اس families
    and of لیکر read as pronoun plus postposition or as
    سے لے کر, never as the unrelated word. Those were promoted.

    کسکو was not cleared. It sits in the کسک "pang" paradigm
    and the whole کس family is near-unattested, so promoting it would
    take a real risk for no measurable gain.
    """
    variants = {rule.variant for rule in load_merges()}
    for risky in ["کسکو", "کسکا", "کسکی", "کسکے"]:
        assert risky not in variants, (
            f"{risky!r} is an unattested homograph risk and must stay in "
            "docs/space-merges-candidates.tsv"
        )


def test_proper_nouns_are_not_in_the_shipped_lexicon():
    """Proper nouns are excluded from space repair, pending a policy decision."""
    variants = {rule.variant for rule in load_merges()}
    assert "عبداللہ" not in variants
    assert "وزیراعظم" not in variants


# --------------------------------------------------------------------------------
# Lexicon behaviour
# --------------------------------------------------------------------------------


def test_ke_liye_family_folds_to_one_spelling():
    canonical = "کے لیے"
    for variant in ["کیلئے", "کیلیے", "کےلیے", "کےلئے"]:
        assert repair_spaces(variant) == canonical, variant


def test_is_liye_family_folds_to_one_spelling():
    for variant in ["اسلئے", "اسلیے"]:
        assert repair_spaces(variant) == "اس لیے"


def test_lam_yeh_hamza_word_folds():
    """کے لئے and کے لیے must compare equal."""
    assert repair_spaces("کے لئے") == repair_spaces("کے لیے") == "کے لیے"


def test_multi_token_variant_matches():
    """کیوں کہ is two tokens folding to one."""
    assert repair_spaces("کیوں کہ وہ آیا") == "کیونکہ وہ آیا"
    assert repair_spaces("جب کہ") == "جبکہ"


def test_longest_variant_wins():
    rules = (
        MergeRule("a", "A", "test", ""),
        MergeRule("a b", "AB", "test", ""),
    )
    repairer = SpaceRepairer(rules)
    assert repairer.repair("a b") == "AB"
    assert repairer.repair("a c") == "A c"


def test_replacement_is_not_rescanned():
    """A canonical form must not be fed back into the matcher.

    Otherwise a lexicon where x -> y and y -> z silently chains, and the result
    depends on rule order.
    """
    rules = (
        MergeRule("x", "y", "test", ""),
        MergeRule("y", "z", "test", ""),
    )
    repairer = SpaceRepairer(rules)
    assert repairer.repair("x") == "y"


def test_already_canonical_text_is_unchanged():
    for text in ["اس کا گھر", "کے لیے", "کیونکہ", "ان کو", "جبکہ"]:
        assert repair_spaces(text) == text


def test_repair_is_idempotent():
    for text in ["کیلئے", "اسکا", "کیوں کہ", "اسلئے وہ گیا"]:
        once = repair_spaces(text)
        assert repair_spaces(once) == once, text


def test_empty_input():
    assert repair_spaces("") == ""
    assert SpaceRepairer(()).repair("کیلئے") == "کیلئے"


def test_explain_reports_which_rules_fired():
    fired = SpaceRepairer().explain("اسکا گھر کیلئے")
    variants = [f[0] for f in fired]
    assert "اسکا" in variants
    assert "کیلئے" in variants
    categories = {f[2] for f in fired}
    assert categories <= {"yeh-hamza", "postposition", "conjunction", "compound"}


def test_shipped_lexicon_loads_and_is_sorted_longest_first():
    rules = load_merges()
    assert rules
    lengths = [len(r.variant) for r in rules]
    assert lengths == sorted(lengths, reverse=True)


def test_shipped_lexicon_has_no_rule_that_undoes_another():
    """No variant may also be some other rule's canonical form."""
    rules = load_merges()
    canonicals = {r.canonical for r in rules}
    offenders = [r.variant for r in rules if r.variant in canonicals]
    assert not offenders, offenders


def test_shipped_lexicon_categories_are_from_the_documented_set():
    allowed = {"yeh-hamza", "postposition", "conjunction", "compound", "numeral"}
    unknown = {r.category for r in load_merges()} - allowed
    assert not unknown, f"undocumented categories: {unknown}"


# --------------------------------------------------------------------------------
# Punctuation and whitespace
# --------------------------------------------------------------------------------


def test_urdu_punctuation_removed():
    assert collapse_whitespace(strip_punctuation("لاہور، کراچی۔")) == "لاہور کراچی"
    assert collapse_whitespace(strip_punctuation("کیا؟")) == "کیا"
    assert collapse_whitespace(strip_punctuation("ہاں؛ ٹھیک")) == "ہاں ٹھیک"


def test_punctuation_becomes_a_space_not_nothing():
    """لاہور،کراچی without a space must become two tokens, not one."""
    out = collapse_whitespace(strip_punctuation("لاہور،کراچی"))
    assert tokenize(out) == ["لاہور", "کراچی"]


def test_apostrophe_is_deleted_not_split():
    out = collapse_whitespace(strip_punctuation("don't"))
    assert out == "dont"


def test_hyphen_becomes_a_space():
    out = collapse_whitespace(strip_punctuation("well-known"))
    assert out == "well known"


def test_whitespace_collapse_handles_tabs_newlines_and_nbsp():
    assert collapse_whitespace("  ا\tب\nج د  ") == "ا ب ج د"


def test_urdu_full_stop_is_not_the_ascii_period():
    assert ord("۔") != ord(".")
    assert collapse_whitespace(strip_punctuation("۔")) == ""
    assert collapse_whitespace(strip_punctuation(".")) == ""


# --------------------------------------------------------------------------------
# Code switching
# --------------------------------------------------------------------------------


def test_latin_token_detection():
    assert is_latin_token("Cricket")
    assert not is_latin_token("کرکٹ")
    assert not is_latin_token("cricket کرکٹ")  # mixed inside one token


def test_latin_lowercased_urdu_untouched():
    assert lowercase_latin("Pakistan میں Cricket") == "pakistan میں cricket"


def test_latin_is_never_transliterated():
    out = lowercase_latin("computer")
    assert out == "computer"
    assert all(ord(c) < 128 for c in out)
