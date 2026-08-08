"""Property tests.

Three properties, from the project plan:

1. Idempotence. ``f(f(x)) == f(x)`` for every mode.
2. Preserved letters survive a round trip.
3. No mode turns a non-empty Urdu string into an empty one.

Inputs are the real corpus in ``corpus.py`` plus deterministic mutations of it.
Mutations use a fixed seed, so a failure is always reproducible and CI never
goes flaky.
"""

from __future__ import annotations

import random
import unicodedata

import pytest

from urdunorm import MODES, PRESERVED, apply_protocol, get_protocol, normalize
from urdunorm.chars import DIACRITICS, FORMAT_CONTROLS, normalize_chars
from urdunorm.segment import default_repairer

from . import corpus

SEED = 20260808
MUTATIONS_PER_SENTENCE = 6

#: Characters a mutation may inject. All of these appear in real scraped Urdu.
_NOISE = (
    "ـ"  # tatweel
    "​‌‍‎‏﻿"  # zero-width and bidi
    "ًَِّْٰ"  # harakat and superscript alef
    "يىكهة"  # Arabic-keyboard letter variants
)


def _mutate(text: str, rng: random.Random) -> str:
    """Inject plausible corpus noise into ``text``."""
    chars = list(text)
    for _ in range(rng.randint(1, 4)):
        if not chars:
            break
        position = rng.randrange(len(chars) + 1)
        chars.insert(position, rng.choice(_NOISE))
    return "".join(chars)


def _mutated_corpus() -> list[str]:
    rng = random.Random(SEED)
    out: list[str] = list(corpus.EVERYTHING)
    for text in corpus.ALL_URDU:
        for _ in range(MUTATIONS_PER_SENTENCE):
            out.append(_mutate(text, rng))
    return out


MUTATED = _mutated_corpus()


# --------------------------------------------------------------------------------
# 1. Idempotence
# --------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", MODES)
def test_idempotent_on_corpus(mode):
    for text in corpus.EVERYTHING:
        once = normalize(text, mode)
        twice = normalize(once, mode)
        assert twice == once, (
            f"mode={mode} not idempotent on {text!r}: {once!r} -> {twice!r}"
        )


@pytest.mark.parametrize("mode", MODES)
def test_idempotent_on_mutated_corpus(mode):
    failures = []
    for text in MUTATED:
        once = normalize(text, mode)
        if normalize(once, mode) != once:
            failures.append((text, once, normalize(once, mode)))
    assert not failures, f"{len(failures)} idempotence failures, first: {failures[0]}"


@pytest.mark.parametrize("mode", MODES)
def test_idempotent_with_numbers_to_words(mode):
    protocol = get_protocol(mode).with_(numbers_to_words=True)
    for text in corpus.NUMERIC + corpus.EDGE_CASES:
        once = apply_protocol(text, protocol)
        assert apply_protocol(once, protocol) == once, text


# --------------------------------------------------------------------------------
# 2. Preserved letters survive
# --------------------------------------------------------------------------------


# Scope note. There are two kinds of rule in this package and they have
# different guarantees.
#
# Character rules are blind and unconditional, so they must never drop a
# preserved character. That is the invariant that catches the do-chashmi heh bug.
#
# The space-repair lexicon is a whole-word substitution reviewed by a human, and
# respelling is exactly its job: کیلئے to کے لیے drops the
# ئ because standard orthography writes لیے. Holding the lexicon to
# the character invariant would forbid the correction.
#
# So: the invariant is absolute for the character pipeline, and for full modes it
# is "nothing but an explicit lexicon rule may drop a preserved character".


@pytest.mark.parametrize("remove_diacritics", [True, False])
def test_preserved_characters_survive_the_character_pipeline(remove_diacritics):
    """Absolute invariant. No character rule may drop a preserved character."""
    for text in corpus.EVERYTHING + tuple(MUTATED):
        normalized_input = unicodedata.normalize("NFC", text)
        out = normalize_chars(text, remove_diacritics=remove_diacritics)
        for ch in PRESERVED:
            before = normalized_input.count(ch)
            if before and out.count(ch) < before:
                pytest.fail(
                    f"remove_diacritics={remove_diacritics}: U+{ord(ch):04X} count "
                    f"fell from {before} to {out.count(ch)} in {text!r} -> {out!r}"
                )


@pytest.mark.parametrize("mode", MODES)
def test_preserved_characters_survive_when_no_lexicon_rule_fires(mode):
    """For text the lexicon does not touch, the invariant is absolute."""
    repairer = default_repairer()
    for text in corpus.EVERYTHING:
        char_normalized = normalize_chars(text, remove_diacritics=False)
        if repairer.explain(char_normalized):
            continue
        out = normalize(text, mode)
        for ch in PRESERVED:
            before = unicodedata.normalize("NFC", text).count(ch)
            if before and out.count(ch) < before:
                pytest.fail(
                    f"mode={mode}: U+{ord(ch):04X} count fell from {before} to "
                    f"{out.count(ch)} in {text!r} -> {out!r}, and no lexicon rule "
                    "fired to explain it"
                )


@pytest.mark.parametrize("mode", MODES)
def test_only_the_lexicon_may_drop_a_preserved_character(mode):
    """When a preserved character is lost, a lexicon rule must account for it.

    This closes the loophole the previous test leaves open: it is not enough that
    some rule fired, the rule that fired must be one that genuinely removes that
    character.
    """
    protocol = get_protocol(mode)
    repairer = default_repairer()
    for text in corpus.EVERYTHING:
        out = normalize(text, mode)
        before_text = unicodedata.normalize("NFC", text)
        for ch in PRESERVED:
            deficit = before_text.count(ch) - out.count(ch)
            if deficit <= 0:
                continue
            assert protocol.repair_spaces, (
                f"mode={mode} dropped U+{ord(ch):04X} from {text!r} with space "
                "repair disabled, so no lexicon rule can explain it"
            )
            fired = repairer.explain(normalize_chars(text, remove_diacritics=True))
            accounted = sum(
                variant.count(ch) - canonical.count(ch)
                for variant, canonical, _category in fired
            )
            assert accounted >= deficit, (
                f"mode={mode}: U+{ord(ch):04X} lost {deficit} occurrence(s) from "
                f"{text!r} -> {out!r}, but the rules that fired only account for "
                f"{accounted}. Rules fired: {fired}"
            )


def test_aspiration_survives_every_mutation():
    """The one merge that would look like an improvement in the metrics."""
    rng = random.Random(SEED)
    base = "بھائی نے کھانا کھایا اور دودھ پیا"
    expected = base.count("ھ")
    assert expected == 4
    for _ in range(200):
        noisy = _mutate(base, rng)
        for mode in MODES:
            out = normalize(noisy, mode)
            assert out.count("ھ") == expected, f"mode={mode}: {noisy!r} -> {out!r}"


# --------------------------------------------------------------------------------
# 3. No mode empties a non-empty Urdu string
# --------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", MODES)
def test_no_mode_empties_a_non_empty_urdu_string(mode):
    for text in corpus.ALL_URDU:
        out = normalize(text, mode)
        assert out.strip(), f"mode={mode} emptied {text!r}"


@pytest.mark.parametrize("mode", MODES)
def test_no_mode_empties_a_mutated_urdu_string(mode):
    for text in MUTATED:
        # Skip inputs that were only punctuation or whitespace to begin with.
        if not any(
            ch.isalnum() and ch not in DIACRITICS and ch not in FORMAT_CONTROLS
            for ch in text
        ):
            continue
        assert normalize(text, mode).strip(), f"mode={mode} emptied {text!r}"


# --------------------------------------------------------------------------------
# Further invariants worth pinning
# --------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", MODES)
def test_output_is_always_nfc(mode):
    for text in MUTATED:
        out = normalize(text, mode)
        assert out == unicodedata.normalize("NFC", out), text


@pytest.mark.parametrize("mode", MODES)
def test_output_has_no_leading_or_trailing_whitespace(mode):
    for text in MUTATED:
        out = normalize(text, mode)
        assert out == out.strip(), repr(text)


@pytest.mark.parametrize("mode", MODES)
def test_output_has_no_double_spaces(mode):
    for text in MUTATED:
        assert "  " not in normalize(text, mode), repr(text)


@pytest.mark.parametrize("mode", MODES)
def test_output_never_contains_format_controls(mode):
    for text in MUTATED:
        out = normalize(text, mode)
        leaked = FORMAT_CONTROLS & set(out)
        assert not leaked, (
            f"mode={mode} leaked {[f'U+{ord(c):04X}' for c in leaked]} from {text!r}"
        )


@pytest.mark.parametrize("mode", MODES)
def test_output_never_contains_tatweel(mode):
    for text in MUTATED:
        assert "ـ" not in normalize(text, mode), repr(text)


def test_eval_output_has_no_diacritics():
    for text in MUTATED:
        out = normalize(text, "eval")
        leaked = DIACRITICS & set(out)
        assert not leaked, f"{[f'U+{ord(c):04X}' for c in leaked]} from {text!r}"


def test_display_keeps_diacritics():
    vocalized = "مُحَمَّد"
    assert normalize(vocalized, "display") == vocalized


def test_display_keeps_punctuation():
    assert "۔" in normalize("یہ ایک جملہ ہے۔", "display")


def test_eval_and_display_agree_after_display_is_evaluated():
    """Check that display is a prefix of eval.

    Normalizing display output under eval must match normalizing the raw input
    under eval.

    If this breaks, the two modes disagree about character canonicalization, and
    a display transcript cannot be scored later.
    """
    for text in corpus.ALL_URDU:
        assert normalize(normalize(text, "display"), "eval") == normalize(
            text, "eval"
        ), repr(text)


def test_token_count_never_explodes():
    """Normalization may split a token, but not without bound."""
    for text in corpus.ALL_URDU:
        before = len(text.split())
        after = len(normalize(text, "eval").split())
        assert after <= before * 3 + 3, f"{text!r}: {before} -> {after}"


def test_unknown_mode_raises_and_lists_valid_modes():
    with pytest.raises(ValueError, match="unknown mode") as excinfo:
        normalize("ا", "evla")
    for mode in MODES:
        assert mode in str(excinfo.value)
