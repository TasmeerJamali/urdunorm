r"""Independent adversarial tests, written against the documented contract only.

These were written without reference to the assumptions in the other test
modules. The goal is to break the package, not to demonstrate it.

Every Urdu string here is a real, correctly spelled word or sentence. Several
minimal pairs do the heavy lifting, because they are the only inputs where a
merged character is visible:

* ``پھر`` "again" against ``پہر`` "a three-hour watch of the day".
  Aspiration is the only difference.
* ``دھن`` "wealth, melody" against ``دہن`` "mouth". Same.
* ``ماں`` "mother" against ``مان`` "acceptance, pride". Nasalization is the
  only difference.

A normalizer that merges either pair reports a lower WER by destroying
information. That is the failure this file exists to catch.

Defects found during writing are recorded as ``xfail(strict=False)`` so the
suite still passes while the defect stays visible. Tests that carry no marker
but read like a bug report are guarding a defect that was found here and has
since been fixed; the wording is kept so the regression is recognisable if it
comes back.
"""

from __future__ import annotations

import dataclasses
import json
import random
import subprocess
import sys
import unicodedata

import pytest

from urdunorm import (
    DISPLAY,
    EVAL,
    LUMS_COMPAT,
    MODES,
    PRESERVED,
    Protocol,
    SpaceRepairer,
    _data,
    apply_protocol,
    cer,
    chars,
    lums,
    normalize,
    score,
    segment,
    wer,
)
from urdunorm._data import DataFileError, MergeRule, load_merges

# --------------------------------------------------------------------------------
# Shared fixtures and helpers
# --------------------------------------------------------------------------------

#: Real Urdu minimal pairs. Left and right differ in exactly one codepoint, and
#: that codepoint is phonemic. Both members of every pair are dictionary words.
ASPIRATION_PAIRS = (
    ("پھر", "پہر"),  # again / a watch of the day
    ("دھن", "دہن"),  # wealth, melody / mouth
    ("بھر", "بہر"),  # to fill / in the phrase بہر حال
)

NASAL_PAIRS = (
    ("ماں", "مان"),  # mother / acceptance, pride
    ("ہاں", "ہان"),  # yes / not a word, the canonical counterexample
)

#: Real Urdu sentences, used where a whole sentence is needed.
SENTENCES = (
    "میں کل اپنے بھائی کے ساتھ لاہور جا رہا ہوں۔",
    "یہ کتاب بچوں کے لیے بہت اچھی ہے۔",
    "ماں نے دودھ اور پھول خریدے۔",
    "ڈاکٹر صاحب نے دوا لکھ دی، اور آرام کا مشورہ دیا۔",
    "کیا آپ نے کھانا کھا لیا؟ ہاں، میں نے کھا لیا۔",
    "اردو زبان کی اپنی ایک تہذیب ہے۔",
)

#: Words that contain a token which is a lexicon variant as a substring. None of
#: these may be rewritten: they are unrelated words.
LONGER_WORDS_CONTAINING_A_VARIANT = (
    "اسکاٹ",  # Scott, as in اسکاٹ لینڈ
    "اسکول",  # school
    "اسکیم",  # scheme
    "اسکرین",  # screen
    "خلیے",  # cells
    "ڈالیے",  # put (polite imperative)
    "چاہئیں",  # are needed (plural)
)

ALL_PROTOCOLS = (
    EVAL,
    DISPLAY,
    LUMS_COMPAT,
    EVAL.with_(repair_spaces=False),
    EVAL.with_(numbers_to_words=True),
    EVAL.with_(digit_target="urdu"),
    EVAL.with_(fold_arabic_alef=False),
    DISPLAY.with_(remove_punctuation=True),
    LUMS_COMPAT.with_(punctuation_set="full"),
)


def levenshtein(a: list[str], b: list[str]) -> int:
    """Textbook Levenshtein, written independently of urdunorm's aligner."""
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, start=1):
        current = [i]
        for j, y in enumerate(b, start=1):
            current.append(
                min(previous[j - 1] + (x != y), previous[j] + 1, current[j - 1] + 1)
            )
        previous = current
    return previous[-1]


def run_cli(args: list[str], stdin: str = "") -> subprocess.CompletedProcess[str]:
    """Invoke the installed CLI in a subprocess the way a shell user would."""
    return subprocess.run(
        [sys.executable, "-m", "urdunorm.cli", *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


# ================================================================================
# 1. Unicode edge cases
# ================================================================================


@pytest.mark.parametrize(
    "precomposed",
    ["آ", "ۂ", "ۓ", "ئ", "ؤ", "أ", "إ", "ٱ", "ة", "ۀ"],
)
@pytest.mark.parametrize("form", ["NFD", "NFKD", "NFKC", "NFC"])
def test_every_unicode_normal_form_of_a_hamza_carrier_agrees(precomposed, form):
    """Guards against text from a source that stores NFD scoring differently.

    Transcripts arrive from macOS filesystems (NFD), from copy-paste (NFC), and
    from PDF extraction (compatibility forms). If any of those four inputs
    normalizes to a different string, the same transcript gets two different WER
    numbers depending on where the file came from.
    """
    variant = unicodedata.normalize(form, precomposed)
    for mode in MODES:
        assert normalize(variant, mode) == normalize(precomposed, mode), (
            f"{form} of U+{ord(precomposed):04X} diverges under {mode}"
        )


@pytest.mark.parametrize("sentence", SENTENCES)
@pytest.mark.parametrize("form", ["NFD", "NFKD", "NFKC"])
def test_whole_sentences_survive_every_input_normal_form(sentence, form):
    """Guards against a per-character rule that a real sentence defeats.

    Character rules are usually tested one glyph at a time. Real text puts marks,
    punctuation, and script switches next to each other, which is where the
    combining classes start to matter.
    """
    for mode in MODES:
        assert normalize(unicodedata.normalize(form, sentence), mode) == normalize(
            sentence, mode
        )


@pytest.mark.parametrize("mode", MODES)
def test_output_is_nfc_for_every_mode_on_dirty_input(mode):
    """Guards against downstream string comparison failing on equal text.

    Two byte sequences that are canonically equivalent but differently composed
    compare unequal in Python, so a non-NFC output silently inflates WER when the
    other side happens to be NFC.
    """
    dirty = [
        "مُحَمَّد صَاحِب",  # fully vocalized
        "ﻻہور ﺍﻳﮏ ﺑﮍﺍ ﺷﮩﺮ ﮨﮯ",  # presentation forms
        "کــتاب کــا صــفحہ",  # tatweel
        "﻿پہلی سطر",  # BOM
        "لہٰذا ہمیں محتاط رہنا چاہیے",  # superscript alef
        "یہ​ایک‌جملہ‍ہے",  # zero-width junk
    ]
    for text in dirty:
        out = normalize(text, mode)
        assert unicodedata.normalize("NFC", out) == out, repr(out)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    "text",
    ["", " ", "\t", "\n", "\r\n", "   \t \n  ", " ", "​", "　", "﻿"],
)
def test_empty_and_whitespace_only_input_never_crashes(mode, text):
    """Guards against a crash on a blank manifest line.

    Blank lines happen in every corpus. They must normalize to the empty string
    without an exception, because a crash mid-corpus loses the whole run.
    """
    assert normalize(text, mode) == ""


def test_lone_surrogate_does_not_crash():
    """Guards against a crash on text decoded with surrogateescape.

    Reading a mis-encoded transcript with errors="surrogateescape" produces lone
    surrogates. Normalizing must not raise; the caller can then decide to drop
    the line.
    """
    for mode in MODES:
        normalize("\ud800", mode)
        normalize("کتاب\udcffگھر", mode)


def test_a_long_tatweel_run_collapses_to_nothing():
    """Guards against justification glyphs surviving as content.

    Nastaliq typesetting inserts long kashida runs. ``کتاب`` stretched with
    fifty tatweels is the same word and must produce the same token.
    """
    stretched = "ک" + "ـ" * 50 + "تاب"
    assert normalize(stretched) == "کتاب"
    assert normalize(stretched, "display") == "کتاب"


def test_normalization_is_linear_not_quadratic_in_input_length():
    """Guards against a pipeline step that rescans the whole string per token.

    A quadratic step is invisible on a test string and fatal on a 100 MB corpus.
    Ten times the input must not cost more than roughly thirty times the work.
    """
    import time

    unit = "یہ کتاب بچوں کے لیے ہے۔ "
    small, large = unit * 2_000, unit * 20_000
    normalize(small)  # warm any lazily built table
    t0 = time.perf_counter()
    normalize(small)
    small_secs = time.perf_counter() - t0
    t0 = time.perf_counter()
    normalize(large)
    large_secs = time.perf_counter() - t0
    assert large_secs < max(small_secs * 30, 0.5), (
        f"10x input cost {large_secs / max(small_secs, 1e-9):.1f}x the time"
    )


@pytest.mark.parametrize(
    "control",
    ["‎", "‏", "‪", "‮", "⁦", "⁩", "﻿", "­"],
)
def test_bidi_and_format_controls_do_not_split_a_word(control):
    """Guards against invisible characters changing the token count.

    Copy-pasting Urdu out of a browser embeds RLM and bidi isolates inside words.
    If those became spaces, one token would become two and the WER denominator
    would move.
    """
    assert normalize(f"کت{control}اب") == "کتاب"
    assert len(normalize(f"کت{control}اب").split()) == 1


@pytest.mark.parametrize("boundary", ["​", "‌"])
def test_boundary_controls_converge_with_both_written_spellings(boundary):
    """Guards against ZWNJ-marked text scoring differently from spaced text.

    ``کے لیے`` appears spaced, run together, and separated by ZWNJ. All three
    must land on one key or the same phrase scores as an error against itself.
    """
    joined = normalize("کیلئے")
    assert normalize(f"کے{boundary}لیے") == joined
    assert normalize("کے لیے") == joined


def test_hamza_with_no_composable_base_is_left_alone_and_stays_stable():
    """Guards against a stray combining hamza being turned into a letter.

    ``ٔ`` is deliberately not treated as a diacritic, because it carries ``ئ``
    and ``ؤ``. On a base that has no precomposed form it must simply survive,
    and survive a second pass unchanged.
    """
    for text in ["ٔ", "ٔٔ", "بٔ", "ٔا"]:
        once = normalize(text)
        assert normalize(once) == once


def test_presentation_forms_of_every_preserved_character_fold_back_to_it():
    """Guards against PDF-extracted Urdu losing a phonemic letter.

    Arabic Presentation Forms-A and -B hold positional variants of ``ھ``,
    ``ں``, ``ٹ``, ``ڈ``, ``ڑ`` and the rest. If any of them folded to the wrong
    nominal letter, every PDF-sourced transcript would be silently corrupted.
    """
    ranges = ((0xFB50, 0xFDFF), (0xFE70, 0xFEFC))
    checked = 0
    for preserved in sorted(PRESERVED):
        for lo, hi in ranges:
            for cp in range(lo, hi + 1):
                glyph = chr(cp)
                if unicodedata.category(glyph) == "Cn":
                    continue
                if unicodedata.normalize("NFKC", glyph) != preserved:
                    continue
                checked += 1
                assert (
                    chars.normalize_chars(glyph, remove_diacritics=True) == preserved
                ), f"U+{cp:04X} should fold to U+{ord(preserved):04X}"
    assert checked > 30, "expected presentation forms for most preserved letters"


def test_allah_and_salawat_ligatures_expand_to_spelled_out_urdu():
    """Guards against a single-codepoint ligature scoring as one token.

    ASR references spell these phrases out. If ``ﷺ`` stayed one codepoint the
    reference would have one token where the hypothesis has four.
    """
    assert normalize("ﷲ") == "اللہ"
    assert normalize("ﷺ").split() == ["صلی", "اللہ", "علیہ", "وسلم"]


def test_variation_selectors_are_removed():
    """Guards against emoji-style variation selectors surviving in transcripts.

    They are zero-width, so a reference carrying one would never match a
    hypothesis without one.
    """
    assert normalize("کتاب️") == "کتاب"


def test_already_normalized_text_is_a_fixed_point():
    """Guards against a rule that fires on its own output.

    Every pipeline in the project may normalize text that has already been
    normalized once. If that is not a no-op, the number depends on how many
    times the file was processed.
    """
    for sentence in SENTENCES:
        for mode in MODES:
            once = normalize(sentence, mode)
            assert normalize(once, mode) == once


# ================================================================================
# 2. The phonemic guards
# ================================================================================


@pytest.mark.parametrize("aspirated,unaspirated", ASPIRATION_PAIRS)
@pytest.mark.parametrize("mode", MODES)
def test_real_aspiration_minimal_pairs_stay_distinct(aspirated, unaspirated, mode):
    """Guards against the single worst bug this package can have.

    ``پھر`` and ``پہر`` are both common Urdu words. Merging ``ھ`` into ``ہ``
    makes them equal, which LOWERS reported WER by destroying a real
    distinction, so it looks like an improvement.
    """
    assert normalize(aspirated, mode) != normalize(unaspirated, mode)
    assert normalize(aspirated, mode).count("ھ") == aspirated.count("ھ")


@pytest.mark.parametrize("nasal,plain", NASAL_PAIRS)
@pytest.mark.parametrize("mode", MODES)
def test_real_nasalization_minimal_pairs_stay_distinct(nasal, plain, mode):
    """Guards against noon ghunna being merged into plain noon.

    ``ماں`` "mother" against ``مان`` "acceptance". Same failure mode as
    aspiration: merging them cannot raise WER, only lower it.
    """
    assert normalize(nasal, mode) != normalize(plain, mode)
    assert normalize(nasal, mode).count("ں") == nasal.count("ں")


@pytest.mark.parametrize("mode", MODES)
def test_no_neighbouring_codepoint_can_destroy_aspiration(mode):
    """Guards against a context-sensitive rule eating ``ھ``.

    Character rules are usually written and tested in isolation. This puts every
    Arabic-block codepoint next to ``بھائی`` in four positions and checks the
    aspiration count is never reduced.
    """
    word = "بھائی"
    ranges = list(range(0x0600, 0x0700)) + list(range(0xFB50, 0xFC00))
    for cp in ranges:
        glyph = chr(cp)
        for text in (word + glyph, glyph + word, "ب" + glyph + "ھائی"):
            assert normalize(text, mode).count("ھ") >= 1, (
                f"U+{cp:04X} in {text!r} destroyed aspiration under {mode}"
            )


@pytest.mark.parametrize("mode", MODES)
def test_no_neighbouring_codepoint_can_destroy_nasalization(mode):
    """Guards against a context-sensitive rule eating ``ں``.

    Same sweep as the aspiration one, for noon ghunna.
    """
    word = "ماں"
    for cp in list(range(0x0600, 0x0700)) + list(range(0xFB50, 0xFC00)):
        glyph = chr(cp)
        for text in (word + glyph, glyph + word):
            assert normalize(text, mode).count("ں") >= 1, (
                f"U+{cp:04X} in {text!r} destroyed nasalization under {mode}"
            )


@pytest.mark.parametrize("mode", MODES)
def test_normalization_never_invents_aspiration_or_nasalization(mode):
    """Guards against the mirror-image bug: adding a phonemic mark.

    Turning ``بہت`` into ``بھت`` would raise WER on correct output. Less
    dangerous than a merge but still a corruption.
    """
    clean = "بہت اچھا کام ہوا اور سب خوش تھے"
    out = normalize(clean, mode)
    assert out.count("ھ") == clean.count("ھ")
    assert out.count("ں") == clean.count("ں")


def test_do_chashmi_heh_is_not_reachable_as_a_mapping_target_or_source():
    """Guards against a future edit adding a rule involving ``ھ``.

    The import-time assertion covers sources. This covers targets too: nothing
    should ever be mapped INTO ``ھ`` either, because that would manufacture
    aspiration.
    """
    for table in (chars.CANONICAL_MAP, chars.ARABIC_ALEF_MAP):
        assert "ھ" not in table
        assert "ھ" not in table.values()
        assert "ں" not in table
        assert "ں" not in table.values()


def test_arabic_keyboard_heh_maps_to_heh_goal_and_the_known_cost_is_visible():
    """Documents the one place the package knowingly loses aspiration.

    Arabic keyboards have no ``ھ``, so ``ه`` stands for both letters. The
    package maps it to ``ہ``. ``بهت`` (intended ``بہت``) is repaired; ``بهائی``
    (intended ``بھائی``) is not. This test pins both outcomes so the cost stays
    measured rather than forgotten.
    """
    assert normalize("بهت") == "بہت"  # correct
    assert normalize("بهائی") == "بہائی"  # knowingly wrong, needs a lexicon
    assert normalize("بهائی") != normalize("بھائی")


def test_barree_yeh_and_farsi_yeh_stay_distinct_in_real_words():
    """Guards against ``ے`` being folded into ``ی``.

    ``کے`` (oblique possessive) and ``کی`` (feminine possessive) are different
    words. Folding barree yeh would merge a large fraction of Urdu grammar.
    """
    for mode in MODES:
        assert normalize("کے", mode) != normalize("کی", mode)
        assert normalize("لڑکے", mode) != normalize("لڑکی", mode)


def test_retroflex_consonants_survive_in_real_words():
    """Guards against retroflex letters being folded onto their dental twins.

    ``ٹماٹر`` "tomato" and ``ڈاکٹر`` "doctor" would both be destroyed, and
    ``پڑھنا`` "to read" would collide with ``پرھنا``.
    """
    for mode in MODES:
        assert normalize("ٹماٹر", mode) == "ٹماٹر"
        assert normalize("ڈاکٹر", mode) == "ڈاکٹر"
        assert normalize("لڑکا", mode) != normalize("لرکا", mode)


# ================================================================================
# 3. Idempotence and order
# ================================================================================


@pytest.mark.parametrize("protocol", ALL_PROTOCOLS, ids=lambda p: p.name)
def test_idempotent_under_protocol_overrides(protocol):
    """Guards against an ablation protocol behaving differently from a mode.

    ``with_`` exists so a paper can report ablations. An ablation that is not
    idempotent produces a number that depends on pipeline plumbing.
    """
    for text in SENTENCES + tuple(w for pair in ASPIRATION_PAIRS for w in pair):
        once = apply_protocol(text, protocol)
        assert apply_protocol(once, protocol) == once, repr(text)


@pytest.mark.parametrize("mode", MODES)
def test_idempotent_on_deterministic_unicode_noise(mode):
    """Guards against non-idempotence that only shows on messy input.

    Fixed seed, so a failure is always reproducible. Noise is drawn from the
    codepoints that actually turn up in scraped Urdu: presentation forms,
    zero-width controls, tatweel, combining hamza.
    """
    noise = [
        "ـ",
        "​",
        "‌",
        "‍",
        "‏",
        "﻿",
        "ٔ",
        "ٕ",
        "َ",
        "ّ",
        "ٰ",
        "ﮊ",
        "ﻭ",
        "ﮦ",
        "۳",
        "٣",
        "،",
        "۔",
        "?",
    ]
    rng = random.Random(20260809)
    for _ in range(400):
        base = rng.choice(SENTENCES)
        position = rng.randrange(len(base) + 1)
        text = base[:position] + rng.choice(noise) + base[position:]
        once = normalize(text, mode)
        assert normalize(once, mode) == once, (
            f"{mode}: {[f'{ord(c):04X}' for c in text]} -> {once!r}"
        )


def test_character_pipeline_order_is_locked_diacritics_after_unification():
    """Guards against someone reordering ``normalize_chars``.

    Stripping diacritics and unifying characters happen to commute on ordinary
    vocalized Urdu. This pins that, so a reorder that breaks it is caught rather
    than shipped on the assumption that order does not matter.
    """
    for text in ("مُحَمَّد صَاحِب", "لہٰذا ہمیں محتاط رہنا چاہیے", "اَلسَّلامُ عَلَیکُم"):
        via_pipeline = chars.normalize_chars(text, remove_diacritics=True)
        via_steps = chars.strip_diacritics(
            chars.normalize_chars(text, remove_diacritics=False)
        )
        assert via_pipeline == via_steps, repr(text)


def test_punctuation_runs_before_space_repair_so_a_rule_can_reach_the_token():
    """Guards against the documented step order silently changing.

    ``کیلئے۔`` at the end of a sentence must still be repaired. If space repair
    ran first it would see ``کیلئے۔`` as an unknown token and leave it, and the
    sentence-final occurrence of every lexicon entry would go unrepaired.
    """
    assert normalize("یہ کتاب بچوں کیلئے۔") == "یہ کتاب بچوں کے لیے"
    assert normalize("کیلئے، اور") == "کے لیے اور"


def test_a_spelled_out_numeral_is_not_then_rewritten_by_the_lexicon():
    """Guards against the number tables and the space lexicon disagreeing.

    Digits are spelled out before space repair runs, so every word the number
    tables emit is offered to the lexicon. The numeral rules fold ``چھے`` onto
    ``چھ``, so the tables must already use the canonical spelling or a digit
    would normalize differently from the same number written as a word.
    """
    numbers = EVAL.with_(numbers_to_words=True)
    assert apply_protocol("6", numbers) == apply_protocol("چھ", numbers) == "چھ"
    assert apply_protocol("چھے", numbers) == "چھ"
    assert apply_protocol("23", numbers) == apply_protocol("تیئیس", numbers) == "تئیس"


def test_grouping_commas_survive_long_enough_to_be_read_as_one_number():
    """Guards against punctuation removal splitting a number before it is read.

    ``1,500`` is fifteen hundred, not one and five hundred. The comma has to
    still be there when ``numbers_to_words`` runs, which pins digits ahead of
    punctuation in the step order.
    """
    numbers = EVAL.with_(numbers_to_words=True)
    assert apply_protocol("1,500 روپے", numbers) == "ایک ہزار پانچ سو روپے"
    assert apply_protocol("۱٬۵۰۰ روپے", numbers) == "ایک ہزار پانچ سو روپے"


def test_lowercasing_happens_after_tokenization_so_mixed_tokens_are_left_alone():
    """Guards against Latin lowercasing being applied to a mixed-script token.

    ``PTV`` inside an Urdu token is not a code-switch, and the rule is
    token-level. A character-level lowercase would change Urdu-adjacent Latin
    that the protocol says to leave alone.
    """
    assert segment.is_latin_token("Computer") is True
    assert segment.is_latin_token("PTVکا") is False
    assert normalize("میں نے Computer Science پڑھی") == "میں نے computer science پڑھی"
    assert "PTVکا" in normalize("PTVکا پروگرام")


@pytest.mark.parametrize("mode", MODES)
def test_no_mode_empties_a_real_urdu_sentence(mode):
    """Guards against an over-eager filter deleting a whole line.

    A reference that normalizes to the empty string silently removes an
    utterance from the denominator.
    """
    for sentence in SENTENCES:
        assert normalize(sentence, mode).strip()


def test_arabic_and_ascii_decimal_notation_normalize_to_the_same_tokens():
    """Guards against a number scoring differently depending on how it was typed.

    Urdu newspapers write ``۳٫۵`` and Urdu web text writes ``3.5``. Under a
    protocol that unifies digits and removes punctuation, both must produce the
    same tokens, or a model is charged for the reference's typography.
    """
    assert normalize("۳٫۵ فیصد") == normalize("3.5 فیصد")
    assert normalize("۳٬۵۰۰ روپے") == normalize("3,500 روپے")


@pytest.mark.parametrize("mode", ["eval", "lums-compat"])
def test_idempotent_on_the_arabic_decimal_separator(mode):
    """Guards against the punctuation-then-digits order breaking idempotence.

    The package's own property suite asserts idempotence for every mode. It does
    not cover U+066B, which is the character Urdu print actually uses for a
    decimal point.
    """
    once = normalize("شرح نمو ۳٫۵ فیصد رہی۔", mode)
    assert normalize(once, mode) == once


def test_final_nfc_cannot_outrun_the_unification_table():
    """Guards against a canonical-map entry being bypassed by recomposition.

    ``ۀ`` U+06C0 is in ``CANONICAL_MAP`` and must always become ``ۂ`` U+06C2.
    If the last NFC creates a U+06C0 after unification has already run, the
    mapping is skipped and the output is not canonical.
    """
    text = "ەٓٔ"  # AE + maddah above + hamza above
    assert "ۀ" not in normalize(text)
    assert normalize(normalize(text)) == normalize(text)


@pytest.mark.parametrize("hamza", ["ٔ", "ٕ"])
def test_presentation_form_plus_combining_hamza_is_fully_unified(hamza):
    """Guards against PDF-extracted text keeping an Arabic-only alef form.

    ``fold_presentation_forms`` runs after the first NFC, so it can hand the
    pipeline a base letter and a combining hamza that only recompose at the very
    end, after unification is finished.
    """
    text = "ﴽ" + hamza  # ALEF WITH FATHATAN ligature + combining hamza
    out = normalize(text, "display")
    assert "أ" not in out and "إ" not in out
    assert normalize(out, "display") == out


def test_character_normalization_always_reaches_a_fixed_point():
    """Guards against the bounded settle loop giving up on real input.

    ``normalize_chars`` now loops NFC, hamza composition and unification until
    nothing changes, and raises if it has not settled in four passes. That is
    the right failure for a rule cycle and the wrong one for a transcript, so
    the bound has to be comfortable on dense combining-mark stacks.
    """
    marks = "ٕٖٓٔٗ٘ٙٚ" + "ًٌٍَُِّْ" + "ٰ"
    bases = "اوىیےہهءآأإؤئۀۂۓە"
    presentation = "ﯭﴽﺁﺂﻩﮦﯼﻻ"
    rng = random.Random(4242)
    for _ in range(3_000):
        pool = bases + marks + presentation
        text = "".join(rng.choice(pool) for _ in range(rng.randrange(1, 12)))
        for remove_diacritics in (True, False):
            settled = chars.normalize_chars(text, remove_diacritics=remove_diacritics)
            assert (
                chars.normalize_chars(settled, remove_diacritics=remove_diacritics)
                == settled
            )


@pytest.mark.xfail(
    reason=(
        "DEFECT: numbers_to_words runs after normalize_chars has finished, so "
        "the words it substitutes are never re-composed. A digit followed by a "
        "combining hamza puts that hamza on the final و of the inserted word: "
        "EVAL.with_(numbers_to_words=True) turns '\\u0669\\u0654' into "
        "'\\u0646\\u0648\\u0654', which is not NFC and composes to 'نؤ' on a "
        "second pass. Reachable only from malformed input, and the feature is "
        "documented as experimental and off by default, so the severity is low "
        "and the invariant break is real."
    ),
    strict=False,
)
@pytest.mark.parametrize("digit", ["٩", "۹", "9"])
def test_numbers_to_words_keeps_the_output_nfc_and_idempotent(digit):
    """Guards against a post-character step breaking the NFC invariant.

    Every other protocol guarantees NFC output, because ``normalize_chars``
    ends with one. Any step that inserts text after that point inherits the
    obligation, and ``numbers_to_words`` does not currently meet it.
    """
    protocol = EVAL.with_(numbers_to_words=True)
    out = apply_protocol(digit + "ٔ", protocol)
    assert unicodedata.normalize("NFC", out) == out
    assert apply_protocol(out, protocol) == out


# ================================================================================
# 4. The space-repair lexicon
# ================================================================================


@pytest.mark.parametrize("word", LONGER_WORDS_CONTAINING_A_VARIANT)
def test_a_rule_never_fires_inside_a_longer_real_word(word):
    """Guards against substring matching, the obvious wrong implementation.

    ``اسکاٹ لینڈ`` must not become ``اس کاٹ لینڈ``, and ``خلیے`` "cells" must
    not absorb the ``لئے`` rule. These are real words, not constructed ones.
    """
    assert segment.repair_spaces(word) == word
    assert normalize(word) == word
    assert len(normalize(f"{word} کتاب").split()) == 2


def test_no_shipped_rule_can_fire_inside_any_longer_token():
    """Guards against substring matching, exhaustively over the whole lexicon.

    Every single-token variant is wrapped in every Urdu consonant on the left,
    the right, and both. None may be rewritten.
    """
    repairer = segment.default_repairer()
    letters = "ابتٹثجچحخدڈذرڑزژسشصضطظعغفقکگلمنںوہھءیے"
    for rule in load_merges():
        if " " in rule.variant:
            continue
        for letter in letters:
            for probe in (
                rule.variant + letter,
                letter + rule.variant,
                letter + rule.variant + letter,
            ):
                assert repairer.repair(probe) == probe, (
                    f"{rule.variant!r} fired inside {probe!r}"
                )


def test_no_multi_token_rule_can_fire_on_a_partially_extended_phrase():
    """Guards against a multi-token rule matching a longer word at either end.

    ``کیوں کہ`` must become ``کیونکہ``, but ``کیوںی کہ`` or ``کیوں کہی`` must
    not, because those are different tokens.
    """
    repairer = segment.default_repairer()
    for rule in load_merges():
        tokens = rule.variant.split()
        if len(tokens) < 2:
            continue
        for letter in "ابتسکگیے":
            head = " ".join([tokens[0] + letter, *tokens[1:]])
            tail = " ".join([*tokens[:-1], tokens[-1] + letter])
            assert repairer.repair(head) == head, f"{rule.variant!r} fired on {head!r}"
            assert repairer.repair(tail) == tail, f"{rule.variant!r} fired on {tail!r}"


def test_rules_fire_at_the_very_start_and_the_very_end_of_a_string():
    """Guards against an off-by-one in the sliding window.

    A window loop that stops one token early leaves the last token unrepaired,
    which is invisible on multi-clause test sentences and wrong on short
    utterances.
    """
    assert segment.repair_spaces("کیلئے") == "کے لیے"
    assert segment.repair_spaces("کیلئے کتاب") == "کے لیے کتاب"
    assert segment.repair_spaces("کتاب کیلئے") == "کتاب کے لیے"
    assert segment.repair_spaces("کیوں کہ") == "کیونکہ"
    assert segment.repair_spaces("اس نے کہا کیوں کہ") == "اس نے کہا کیونکہ"


def test_no_variant_suffix_is_another_variant_prefix():
    """Guards against a future entry making left-to-right matching ambiguous.

    If ``A B`` and ``B C`` were both rules, the result on ``A B C`` would depend
    on scan direction. The shipped lexicon has no such overlap and must not
    acquire one.
    """
    keys = [tuple(rule.variant.split()) for rule in load_merges()]
    multi = [k for k in keys if len(k) > 1]
    for a in multi:
        for b in multi:
            if a == b:
                continue
            for i in range(1, len(a)):
                assert a[i:] != b[: len(a) - i], f"{a} overlaps {b}"


def test_no_canonical_token_is_itself_a_variant():
    """Guards against a chain that only appears on the second pass.

    The loader's chain check compares whole strings. Matching is on tokens, so a
    canonical form like ``اس کا`` whose token ``کا`` was also a variant would
    make repair non-idempotent even though the loader saw nothing wrong.
    """
    rules = load_merges()
    variants = {rule.variant for rule in rules}
    canonical_tokens = {tok for rule in rules for tok in rule.canonical.split()}
    assert not (canonical_tokens & variants)


def test_repair_is_idempotent_and_stable_under_repeated_application():
    """Guards against a rule pair that ping-pongs.

    Applying the lexicon five times must equal applying it once, or the number
    depends on how many normalization passes the pipeline happened to make.
    """
    text = "یہ کتاب بچوں کیلئے ہے اسلئے اسکا نام یہی ہے کیوں کہ سب چاہئے"
    once = segment.repair_spaces(text)
    result = text
    for _ in range(5):
        result = segment.repair_spaces(result)
    assert result == once


def test_the_halves_of_a_multi_token_rule_are_untouched_on_their_own():
    """Guards against a two-token rule leaking into a one-token match.

    ``کیوں`` on its own is the question word "why" and ``کہ`` on its own is the
    complementizer "that". Neither may be rewritten alone.
    """
    assert segment.repair_spaces("کیوں") == "کیوں"
    assert segment.repair_spaces("کہ") == "کہ"
    assert segment.repair_spaces("جب") == "جب"
    assert segment.repair_spaces("آپ کیوں آئے") == "آپ کیوں آئے"


def test_an_empty_lexicon_is_the_identity():
    """Guards against the matcher crashing or inventing output with no rules.

    ``SpaceRepairer(())`` is the ablation used to report the lexicon's
    contribution, so it must be exactly the identity on tokens.
    """
    repairer = SpaceRepairer(())
    for sentence in SENTENCES:
        assert repairer.repair(sentence) == " ".join(sentence.split())
    assert repairer.explain("کیلئے") == []


def test_explain_and_repair_agree_on_which_rules_fired():
    """Guards against the reporting path drifting from the scoring path.

    ``explain`` feeds the comparison report that attributes WER delta to rule
    categories. If it counted different matches from ``repair``, the attribution
    table would be fiction.
    """
    repairer = segment.default_repairer()
    text = "یہ کتاب بچوں کیلئے ہے اسلئے اسکا نام کیوں کہ چاہئے"
    fired = repairer.explain(text)
    rebuilt = text
    for variant, canonical, _category in fired:
        assert variant in rebuilt
        rebuilt = rebuilt.replace(variant, canonical, 1)
    assert rebuilt == repairer.repair(text)


def test_repair_preserves_aspiration_and_total_nasal_count_for_every_rule():
    """Guards against a lexicon entry quietly changing a phonemic count.

    Joining ``کیوں کہ`` respells word-final ``ں`` as medial ``ن``: the nasal
    moves, it is never dropped. Aspiration must not move at all.
    """
    for rule in load_merges():
        assert rule.variant.count("ھ") == rule.canonical.count("ھ"), rule
        variant_nasals = rule.variant.count("ں") + rule.variant.count("ن")
        canonical_nasals = rule.canonical.count("ں") + rule.canonical.count("ن")
        assert variant_nasals == canonical_nasals, rule


def test_a_noon_ghunna_may_only_become_a_noon_when_the_tokens_are_joined():
    """Guards against a rule dropping nasalization while claiming to respell it.

    Urdu writes ``ں`` only word-finally, so joining ``کیوں کہ`` legitimately
    gives ``کیونکہ``. Any rule that changes a ``ں`` without joining tokens is
    destroying information.
    """
    for rule in load_merges():
        if rule.variant.count("ں") == rule.canonical.count("ں"):
            continue
        assert len(rule.variant.split()) > len(rule.canonical.split()), rule
        assert rule.variant.split()[0].endswith("ں"), rule


def test_two_variants_with_identical_tokens_are_not_silently_shadowed():
    """Guards against a lexicon rule vanishing without a message.

    ``_data.load_merges`` documents itself as loud by design because a silently
    skipped row is a silently wrong WER number. This is a row that is skipped by
    the matcher rather than the loader, so it is skipped silently.
    """
    rules = (
        MergeRule("کیوں کہ", "کیونکہ", "conjunction", ""),
        MergeRule("کیوں  کہ", "کیونکہ", "conjunction", ""),
    )
    with pytest.raises(ValueError, match="differ only in whitespace"):
        SpaceRepairer(rules)


def test_punctuation_between_two_tokens_lets_a_conjunction_rule_reach_across():
    """Documents a real consequence of punctuation stripping running first.

    ``کیوں، کہ`` becomes ``کیونکہ`` because the comma is a space by the time the
    lexicon runs. Both reference and hypothesis get the same treatment so it
    cancels in WER, but it is a behaviour a reviewer should see stated.
    """
    assert normalize("کیوں، کہ وقت کم تھا") == "کیونکہ وقت کم تھا"
    assert normalize("کیوں کہ وقت کم تھا") == "کیونکہ وقت کم تھا"


def test_lexicon_variants_and_canonicals_are_already_character_normalized():
    """Guards against a lexicon entry that no normalized token can ever match.

    Space repair runs after character normalization, so a variant containing
    ``ي`` or ``ك`` would be dead code: the token it wants has already become
    ``ی`` or ``ک``.
    """
    for rule in load_merges():
        assert chars.normalize_chars(rule.variant, remove_diacritics=True) == (
            rule.variant
        ), rule
        assert chars.normalize_chars(rule.canonical, remove_diacritics=True) == (
            rule.canonical
        ), rule


# ================================================================================
# 5. metrics
# ================================================================================


def test_hand_worked_substitution_on_a_real_sentence():
    """Guards against an off-by-one in the aligner on the commonest error type.

    Six reference tokens, one word wrong. WER is exactly 1/6, and the breakdown
    must be one substitution and nothing else.
    """
    result = score("میں کل لاہور جا رہا ہوں۔", "میں آج لاہور جا رہا ہوں۔")
    assert (result.substitutions, result.deletions, result.insertions) == (1, 0, 0)
    assert result.reference_length == 6
    assert result.rate == pytest.approx(1 / 6)


def test_hand_worked_deletion_on_a_real_sentence():
    """Guards against a deletion being counted as a substitution plus a deletion.

    ``اور`` dropped from a six-token reference is exactly one deletion, so WER
    is 1/6, not 2/6.
    """
    result = score("ماں نے دودھ اور پھول خریدے۔", "ماں نے دودھ پھول خریدے۔")
    assert (result.substitutions, result.deletions, result.insertions) == (0, 1, 0)
    assert result.rate == pytest.approx(1 / 6)


def test_hand_worked_insertion_on_a_real_sentence():
    """Guards against insertions being charged against the hypothesis length.

    WER divides by the REFERENCE length. One inserted word against four
    reference tokens is 1/4, not 1/5.
    """
    result = score("پاکستان ایک ملک ہے۔", "پاکستان ایک بڑا ملک ہے۔")
    assert (result.substitutions, result.deletions, result.insertions) == (0, 0, 1)
    assert result.reference_length == 4
    assert result.rate == pytest.approx(0.25)


def test_aspiration_error_costs_a_whole_word_and_a_fifth_of_the_characters():
    """Guards against WER and CER being computed over the wrong unit.

    ``بھائی`` against ``بہائی`` is one wrong word out of one, and one wrong
    character out of five. If CER agreed with WER, CER would be measuring words.
    """
    assert wer("بھائی", "بہائی") == pytest.approx(1.0)
    assert cer("بھائی", "بہائی") == pytest.approx(0.2)


def test_corpus_rate_is_pooled_not_macro_averaged():
    """Guards against the four-point aggregation error this project documents.

    One wrong word in a one-word utterance plus a perfect ten-word utterance is
    1/11 pooled and 0.50 macro-averaged. The package promises pooled.
    """
    short_ref, short_hyp = "ہاں", "نہیں"
    long_ref = "میں کل اپنے بھائی کے ساتھ لاہور جا رہا ہوں۔"
    pooled = wer([short_ref, long_ref], [short_hyp, long_ref])
    assert pooled == pytest.approx(1 / 11)
    macro = (wer(short_ref, short_hyp) + wer(long_ref, long_ref)) / 2
    assert macro == pytest.approx(0.5)
    assert pooled != pytest.approx(macro)


def test_operation_counts_sum_to_the_true_edit_distance_on_random_pairs():
    """Guards against a breakdown that does not add up to the reported rate.

    The aligner carries its counts alongside the distance instead of storing a
    backtrace. That is only safe if subs + dels + ins equals the Levenshtein
    distance for every input, checked here against an independent
    implementation.
    """
    rng = random.Random(11)
    vocab = ["میں", "نے", "کتاب", "پڑھی", "گھر", "ہے", "ماں", "پھر"]
    for _ in range(2_000):
        ref = [rng.choice(vocab) for _ in range(rng.randrange(0, 8))]
        hyp = [rng.choice(vocab) for _ in range(rng.randrange(0, 8))]
        result = score(" ".join(ref), " ".join(hyp), mode=None)
        assert result.errors == levenshtein(ref, hyp), (ref, hyp)


def test_the_breakdown_reconciles_the_two_lengths_on_random_pairs():
    """Guards against a breakdown that is internally inconsistent.

    Any valid alignment satisfies reference_length - deletions + insertions ==
    hypothesis_length. A split that violates it is not describing a real
    alignment, whatever its total.
    """
    rng = random.Random(12)
    vocab = ["ایک", "دو", "تین", "چار", "پانچ"]
    for _ in range(2_000):
        ref = [rng.choice(vocab) for _ in range(rng.randrange(0, 7))]
        hyp = [rng.choice(vocab) for _ in range(rng.randrange(0, 7))]
        result = score(" ".join(ref), " ".join(hyp), mode=None)
        assert len(ref) - result.deletions + result.insertions == len(hyp), (ref, hyp)


def test_identical_text_scores_exactly_zero_under_every_mode():
    """Guards against normalization introducing a difference on identical input.

    If normalization is not a function of the string alone, a transcript scored
    against itself would show errors.
    """
    for sentence in SENTENCES:
        for mode in MODES:
            assert wer(sentence, sentence, mode=mode) == 0.0
            assert cer(sentence, sentence, mode=mode) == 0.0


def test_mismatched_list_lengths_are_rejected_with_both_counts():
    """Guards against silently truncating to the shorter list.

    ``zip`` stops at the shorter sequence. If the guard were removed, a
    hypothesis file missing its last hundred lines would score better, not
    worse.
    """
    with pytest.raises(ValueError) as excinfo:
        score(["ایک", "دو", "تین"], ["ایک", "دو"])
    message = str(excinfo.value)
    assert "3" in message and "2" in message


def test_a_single_string_and_a_one_element_list_agree():
    """Guards against ``_as_list`` iterating a string into characters.

    ``list("ابc")`` gives three items. If the string branch were dropped, a
    single-utterance call would be scored character by character.
    """
    for mode in (None, "eval"):
        assert score("ماں نے کہا", "ماں نے کہا", mode=mode) == score(
            ["ماں نے کہا"], ["ماں نے کہا"], mode=mode
        )


def test_empty_reference_and_empty_hypothesis_cases():
    """Guards against a ZeroDivisionError and against silently scoring 0.

    An empty reference with output is a total failure, not a division by zero.
    An empty hypothesis against real text is a total deletion.
    """
    assert wer("", "") == 0.0
    assert wer("", "کچھ نہیں") == 1.0
    assert wer("کچھ نہیں", "") == 1.0
    assert score("کچھ نہیں", "").deletions == 2
    assert score("", "کچھ نہیں").insertions == 2
    assert wer([], []) == 0.0
    assert score([], []).utterances == 0


def test_an_all_empty_reference_corpus_reports_one_regardless_of_magnitude():
    """Documents a surprising cap that a reader of the rate should know about.

    When the pooled denominator is zero the rate falls back to 1.0. So twelve
    inserted words against three empty references reports the same 100 percent
    as one inserted word. The insertion count is the only place the magnitude
    survives, and this pins that.
    """
    result = score(["", "", ""], ["ایک دو تین چار"] * 3)
    assert result.rate == 1.0
    assert result.insertions == 12
    assert result.reference_length == 0


def test_word_error_rate_can_exceed_one():
    """Guards against a clamp being added to make the number look tidy.

    A model that hallucinates can genuinely exceed 100 percent WER, and hiding
    that hides the loop failure mode this project reports separately.
    """
    rate = wer("ہاں", "ہاں ہاں ہاں ہاں ہاں")
    assert rate == pytest.approx(4.0)


def test_mode_none_scores_the_raw_strings():
    """Guards against a default mode being applied when the caller said no.

    Callers who normalized upstream must get their exact strings scored, or the
    protocol is applied twice and the number is not the one they intended.
    """
    assert wer("کیلئے", "کے لیے", mode=None) == pytest.approx(2.0)
    assert wer("کیلئے", "کے لیے", mode="eval") == 0.0


def test_an_explicit_protocol_overrides_the_mode_argument():
    """Pins the precedence between the two ways of naming a protocol.

    Both arguments have defaults, so a caller passing only ``protocol`` still
    passes ``mode="eval"`` implicitly. The protocol must win, and the recorded
    name must be the protocol's.
    """
    ablation = EVAL.with_(repair_spaces=False)
    result = score("کیلئے", "کے لیے", mode="eval", protocol=ablation)
    assert result.mode == ablation.name
    assert result.rate == pytest.approx(2.0)


def test_the_same_pair_scores_differently_under_the_two_reported_protocols():
    """Guards against the two required columns collapsing into one.

    Every number in this project is reported under ``eval`` and under
    ``lums-compat``. If those two ever agreed on everything, the second column
    would carry no information.
    """
    reference, hypothesis = "یہ کتاب بچوں کیلئے ہے۔", "یہ کتاب بچوں کے لیے ہے۔"
    assert wer(reference, hypothesis, mode="eval") == 0.0
    assert wer(reference, hypothesis, mode="lums-compat") > 0.0


def test_cer_counts_the_space_as_a_character():
    """Guards against whitespace being stripped before CER.

    Whether a space belongs inside ``کے لیے`` is the contested data, so removing
    spaces before CER would erase what is being measured.
    """
    assert cer("کے لیے", "کےلیے", mode=None) == pytest.approx(1 / 6)
    assert cer("کے لیے", "کے لیے", mode=None) == 0.0


def test_error_rate_is_frozen_and_reports_its_protocol():
    """Guards against a result object being mutated after it is returned.

    A number that can be edited after scoring is not evidence.
    """
    result = score("ماں", "مان")
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.rate = 0.0  # type: ignore[misc]
    assert float(result) == result.rate
    assert "eval" in str(result)
    assert "WER" in str(result)
    assert "CER" in str(
        score("ماں", "مان").__class__(
            rate=0.0,
            substitutions=0,
            deletions=0,
            insertions=0,
            reference_length=1,
            utterances=1,
            mode="eval",
            unit="char",
        )
    )


def test_scoring_accepts_tuples_and_other_sequences():
    """Guards against a list-only assumption in the sequence handling.

    Manifest readers naturally produce tuples and generators. A tuple must score
    identically to a list.
    """
    refs = ("ماں نے کہا", "پھر وہ چلا گیا")
    hyps = ("ماں نے کہا", "پہر وہ چلا گیا")
    assert wer(refs, hyps) == wer(list(refs), list(hyps))
    assert wer(refs, hyps) == pytest.approx(1 / 7)


# ================================================================================
# 6. The data files
# ================================================================================


@pytest.fixture
def fake_data_file(monkeypatch):
    """Feed the loaders arbitrary text in place of a shipped file."""

    def install(text: str) -> None:
        _data.reset_caches()
        monkeypatch.setattr(_data, "_read_text", lambda _name: text)

    yield install
    _data.reset_caches()


def test_loader_rejects_a_row_with_too_many_fields(fake_data_file):
    """Guards against a stray tab silently shifting every column.

    A five-field row in a four-column file usually means a tab inside a note.
    Padding or truncating it would put the note text into the category column.
    """
    fake_data_file(
        "variant\tcanonical\tcategory\tnote\nکیلئے\tکے لیے\tcompound\tnote\textra\n"
    )
    with pytest.raises(DataFileError):
        load_merges()


def test_loader_rejects_a_variant_equal_to_its_canonical(fake_data_file):
    """Guards against a no-op rule inflating the apparent size of the lexicon.

    A rule that maps a token to itself does nothing but suggests the editor
    meant something else.
    """
    fake_data_file("variant\tcanonical\tcategory\tnote\nکیلئے\tکیلئے\tcompound\t\n")
    with pytest.raises(DataFileError):
        load_merges()


def test_loader_rejects_a_chain_where_one_canonical_is_another_variant(fake_data_file):
    """Guards against a lexicon whose result depends on rule order.

    If ``A -> B`` and ``B -> C`` both exist, the output depends on which fired
    first, which is not a property a reviewer can check by reading the file.
    """
    fake_data_file(
        "variant\tcanonical\tcategory\tnote\n"
        "چاہئے\tچاہیے\tyeh-hamza\t\n"
        "چاہیے\tچاہئیے\tyeh-hamza\t\n"
    )
    with pytest.raises(DataFileError):
        load_merges()


def test_loader_rejects_an_incomplete_number_table(fake_data_file):
    """Guards against a gap in 0..99 producing a KeyError mid-corpus.

    Urdu numerals are irregular and all hundred must be listed. A missing value
    would crash on the first transcript containing it.
    """
    fake_data_file("value\tword\n0\tصفر\n1\tایک\n")
    with pytest.raises(DataFileError):
        _data.load_number_units()


def test_loader_rejects_a_scales_table_missing_a_required_key(fake_data_file):
    """Guards against South Asian scale words being dropped.

    ``لاکھ`` is 10^5 and ``کروڑ`` is 10^7. Losing one silently would spell a
    number in the wrong scale system.
    """
    fake_data_file("key\tword\tnote\nhundred\tسو\t\n")
    with pytest.raises(DataFileError):
        _data.load_number_scales()


def test_a_data_file_with_no_header_is_rejected_rather_than_truncated(fake_data_file):
    """Guards against a hand edit losing the first rule without a message.

    These files are meant to be edited by a native speaker in a text editor.
    Deleting the header line by accident is the single most likely edit mistake.
    The parser takes the first non-comment line as the header whatever it holds,
    so without an explicit check that mistake costs exactly one rule and reports
    nothing.
    """
    fake_data_file("کیلئے\tکے لیے\tcompound\tfirst\nاسکا\tاس کا\tpostposition\t\n")
    with pytest.raises(DataFileError):
        load_merges()


def test_the_header_check_still_accepts_every_shipped_data_file():
    """Guards against the header check being so strict it rejects real files.

    A rule that rejects a data row masquerading as a header must not also reject
    the genuine header rows, or the package stops importing.
    """
    _data.reset_caches()
    assert len(load_merges()) > 50
    assert len(_data.load_number_units()) == 100
    assert _data.load_number_scales()["lakh"] == "لاکھ"


def test_loader_rejects_a_rule_with_an_empty_category(fake_data_file):
    """Guards against an unlabelled rule appearing in the WER attribution table.

    The category exists so the comparison report can say which class of repair
    accounts for how much of the delta. A blank one produces a nameless row.
    """
    fake_data_file("variant\tcanonical\tcategory\tnote\nکیلئے\tکے لیے\t\tnote\n")
    with pytest.raises(DataFileError):
        load_merges()


def test_every_shipped_rule_has_the_token_shape_its_category_claims():
    """Guards against a rule being filed under a category it does not match.

    The categories are how the report attributes WER delta. ``postposition``
    means one token splitting into two, ``conjunction`` means two joining into
    one, ``yeh-hamza`` and ``numeral`` are one-to-one respellings. A misfiled
    rule makes the attribution table wrong.
    """
    shapes = {
        "postposition": {(1, 2)},
        "conjunction": {(2, 1)},
        "yeh-hamza": {(1, 1)},
        "numeral": {(1, 1)},
        "compound": {(1, 2), (2, 1)},
    }
    for rule in load_merges():
        assert rule.category in shapes, f"undocumented category {rule.category!r}"
        shape = (len(rule.variant.split()), len(rule.canonical.split()))
        assert shape in shapes[rule.category], f"{rule} has shape {shape}"


def test_every_yeh_hamza_rule_really_only_moves_the_hamza():
    """Guards against an unrelated respelling hiding in the yeh-hamza bucket.

    A ``yeh-hamza`` rule must contain ``ئ`` on the variant side and none on the
    canonical side, and mapping ``ئ`` to ``ی`` (collapsing the doubled yeh that
    produces) must reconstruct the canonical form exactly.
    """
    for rule in load_merges():
        if rule.category != "yeh-hamza":
            continue
        assert "ئ" in rule.variant, rule
        assert "ئ" not in rule.canonical, rule
        rebuilt = rule.variant.replace("ئ", "ی").replace("یی", "ی")
        assert rebuilt == rule.canonical, rule


def test_every_numeral_rule_names_two_spellings_of_one_number():
    """Guards against a numeral rule folding two different numbers together.

    Both sides must spell a value that appears in the units table, or the rule
    is not a spelling variant. ``چھے`` and ``چھ`` are both six; the canonical
    side must be the one the units table uses.
    """
    units = set(_data.load_number_units().values())
    for rule in load_merges():
        if rule.category != "numeral":
            continue
        assert rule.canonical in units, f"{rule.canonical!r} is not a units-table word"
        assert rule.variant not in units, f"{rule.variant!r} is also a units-table word"


def test_the_number_tables_and_the_lexicon_agree_on_spelling():
    """Guards against numbers_to_words emitting a token the lexicon rewrites.

    Digits are spelled out after space repair, so a spelled-out numeral is never
    re-examined in the same pass. On a second pass it would be. Keeping the
    units table on the canonical side of every numeral rule makes both passes
    agree.
    """
    repairer = segment.default_repairer()
    for word in _data.load_number_units().values():
        assert repairer.repair(word) == word, word
    for word in _data.load_number_scales().values():
        assert repairer.repair(word) == word, word


def test_shipped_data_files_are_nfc_and_free_of_invisible_characters():
    """Guards against a lexicon entry that can never match because of a control.

    A ZWNJ or a tatweel pasted into a TSV cell is invisible in an editor and
    makes the rule dead: normalized tokens never contain those characters.
    """
    forbidden = "​‌‍‎‏﻿ـ"
    fields = []
    for rule in load_merges():
        fields += [rule.variant, rule.canonical]
    fields += list(_data.load_number_units().values())
    fields += list(_data.load_number_scales().values())
    for field in fields:
        assert unicodedata.normalize("NFC", field) == field, repr(field)
        assert not any(ch in forbidden for ch in field), repr(field)
        assert field == field.strip(), repr(field)


# ================================================================================
# 7. The CLI
# ================================================================================


def test_stdin_to_stdout_round_trip_preserves_line_count():
    """Guards against the documented contract losing or adding lines.

    ``urdunorm --mode eval < ref.txt > ref.norm.txt`` is used to normalize a
    reference file in place of the original. If the line count changed, the file
    would no longer line up with the manifest beside it.
    """
    stdin = "کیلئے\n\nاسکا\nماں نے کہا\n"
    result = run_cli(["--mode", "eval"], stdin)
    assert result.returncode == 0
    assert result.stdout.splitlines() == ["کے لیے", "", "اس کا", "ماں نے کہا"]


def test_crlf_input_does_not_leave_a_carriage_return_in_the_output():
    r"""Guards against Windows-authored transcripts carrying a stray CR.

    ``line.rstrip("\\n")`` leaves the CR. It happens to be swallowed by
    whitespace collapsing, and this pins that so a protocol with collapsing off
    does not start emitting it.
    """
    result = run_cli([], "کیلئے\r\nاسکا\r\n")
    assert result.returncode == 0
    assert "\r" not in result.stdout
    assert result.stdout.splitlines() == ["کے لیے", "اس کا"]


def test_file_input_and_output(tmp_path):
    """Guards against the file path branches diverging from the stream ones.

    ``-i`` and ``-o`` open with an explicit UTF-8 encoding. On a machine with a
    non-UTF-8 locale, forgetting that would write mojibake.
    """
    source = tmp_path / "ref.txt"
    target = tmp_path / "out.txt"
    source.write_text("کیلئے\nاسکا\n", encoding="utf-8")
    result = run_cli(["-i", str(source), "-o", str(target)])
    assert result.returncode == 0
    assert target.read_text(encoding="utf-8") == "کے لیے\nاس کا\n"


def test_output_is_utf8_even_under_a_c_locale():
    """Guards against a UnicodeEncodeError on a bare server.

    Batch jobs run under LC_ALL=C more often than anyone expects. Urdu on stdout
    must survive it, or the whole pipeline dies on the first line.
    """
    result = subprocess.run(
        [sys.executable, "-m", "urdunorm.cli"],
        input="کیلئے\n".encode(),
        capture_output=True,
        env={"LC_ALL": "C", "LANG": "C", "PATH": "/usr/bin:/bin"},
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert result.stdout.decode("utf-8") == "کے لیے\n"


def test_jsonl_mode_touches_only_the_named_field(tmp_path):
    """Guards against a manifest losing its audio path or duration.

    Manifests carry the fields the training pipeline needs. Normalizing one
    field must not reorder, retype, or drop the others.
    """
    record = {
        "audio": "kathbath/ur_0001234.flac",
        "text": "یہ کتاب بچوں کیلئے ہے۔",
        "duration": 4.2,
        "tier": 1,
        "extra": None,
    }
    result = run_cli(["--jsonl-field", "text"], json.dumps(record) + "\n")
    assert result.returncode == 0
    out = json.loads(result.stdout)
    assert out["text"] == "یہ کتاب بچوں کے لیے ہے"
    assert out["audio"] == record["audio"]
    assert out["duration"] == 4.2
    assert out["tier"] == 1
    assert out["extra"] is None
    assert list(out) == list(record), "field order changed"


def test_jsonl_output_keeps_urdu_unescaped():
    r"""Guards against ensure_ascii turning a manifest into \\uXXXX soup.

    An escaped manifest is still valid JSON but is unreadable in review, which
    defeats the point of checking the test manifests into git.
    """
    result = run_cli(["--jsonl-field", "text"], '{"text": "ماں"}\n')
    assert "\\u" not in result.stdout
    assert "ماں" in result.stdout


def test_jsonl_mode_drops_blank_lines_and_therefore_changes_the_line_count():
    """Documents a real difference between the two CLI modes.

    Plain-text mode maps lines one to one; JSONL mode silently skips blank
    lines. Anyone using line numbers to join the output back to another file
    needs to know which mode does which.
    """
    result = run_cli(["--jsonl-field", "text"], '{"text":"کیلئے"}\n\n{"text":"اسکا"}\n')
    assert result.returncode == 0
    assert len(result.stdout.splitlines()) == 2


@pytest.mark.parametrize(
    "stdin,needle",
    [
        ("not json\n", "line 1"),
        ('{"text":"ایک"}\nbroken\n', "line 2"),
        ("[1, 2]\n", "JSON object"),
        ('{"other":"ایک"}\n', "missing"),
        ('{"text": 5}\n', "int"),
        ('{"text": null}\n', "NoneType"),
    ],
)
def test_malformed_jsonl_fails_loudly_with_a_nonzero_exit(stdin, needle):
    """Guards against a bad manifest line being skipped instead of reported.

    A silently dropped line is a silently shorter corpus. The exit status must
    be nonzero so a shell pipeline stops.
    """
    result = run_cli(["--jsonl-field", "text"], stdin)
    assert result.returncode != 0
    assert needle in result.stderr


def test_a_missing_input_file_exits_nonzero():
    """Guards against a typo'd path producing an empty output and exit 0.

    An empty normalized reference file would score every model at 100 percent
    WER with no indication that anything went wrong.
    """
    result = run_cli(["-i", "/nonexistent/path/ref.txt"])
    assert result.returncode != 0


def test_an_invalid_mode_is_rejected_before_any_output():
    """Guards against a typo'd mode falling back to a default.

    A number reported under the wrong protocol is exactly the failure this
    package exists to prevent, so the CLI must refuse rather than guess.
    """
    result = run_cli(["--mode", "evel"], "کیلئے\n")
    assert result.returncode == 2
    assert result.stdout == ""


def test_show_protocol_reports_every_field_of_the_dataclass():
    """Guards against the machine-readable protocol dump drifting from the code.

    This JSON is what a paper's appendix quotes. A field added to ``Protocol``
    and missing here would make the appendix incomplete.
    """
    result = run_cli(["--show-protocol", "--mode", "eval"])
    assert result.returncode == 0
    dumped = json.loads(result.stdout)
    assert dumped == {
        field: getattr(EVAL, field) for field in Protocol.__dataclass_fields__
    }


def test_explain_writes_only_to_stderr_and_normalizes_nothing():
    """Guards against ``--explain`` contaminating a redirected output file.

    ``urdunorm --explain > out.txt`` must leave ``out.txt`` empty, because the
    flag is a diagnostic and its output is not normalized text.
    """
    result = run_cli(["--explain"], "یہ کتاب بچوں کیلئے ہے۔\n")
    assert result.returncode == 0
    assert result.stdout == ""
    assert "کیلئے" in result.stderr
    assert "کے لیے" in result.stderr
    assert "1 rules fired" in result.stderr


def test_no_space_repair_flag_changes_the_output_and_is_recorded():
    """Guards against an ablation flag that reports itself but does nothing.

    The reported protocol name is what a results table prints. It must describe
    a run that really happened.
    """
    with_repair = run_cli([], "کیلئے\n").stdout
    without = run_cli(["--no-space-repair"], "کیلئے\n").stdout
    assert with_repair.strip() == "کے لیے"
    assert without.strip() == "کیلئے"
    dumped = json.loads(run_cli(["--show-protocol", "--no-space-repair"]).stdout)
    assert dumped["repair_spaces"] is False
    assert "repair_spaces=False" in dumped["name"]


def test_version_flag_matches_the_package_version():
    """Guards against a stale version string in a published release.

    The version is how a reproduction pins the protocol.
    """
    import urdunorm

    result = run_cli(["--version"])
    assert result.returncode == 0
    assert result.stdout.strip() == f"urdunorm {urdunorm.__version__}"


def test_very_long_single_line_input_is_handled():
    """Guards against a per-line buffer limit on a long transcript.

    Conversational manifests occasionally carry a whole 30-second utterance on
    one line, and JSONL records can be much longer.
    """
    line = "یہ کتاب بچوں کیلئے ہے۔ " * 5_000
    result = run_cli([], line + "\n")
    assert result.returncode == 0
    assert result.stdout.count("کے لیے") == 5_000


# ================================================================================
# 8. The lums reproduction
# ================================================================================


def test_the_two_definitions_of_the_lums_punctuation_class_agree():
    """Guards against the class drifting between the two modules that define it.

    ``lums.PUNCTUATION`` and ``segment.LUMS_PUNCTUATION`` are written out twice.
    If they diverged, ``lums-compat`` mode and the reproduction would silently
    stop describing the same protocol.
    """
    assert lums.PUNCTUATION == segment.LUMS_PUNCTUATION
    assert len(lums.PUNCTUATION) == 5
    assert "۔" not in lums.PUNCTUATION  # the Urdu full stop survives


def test_the_asymmetry_charges_a_model_for_the_urdu_full_stop():
    """Guards against the reproduction quietly being made symmetric.

    Their reference filter does not remove ``۔`` and their hypothesis whitelist
    does. So a perfect transcription of a sentence that ends in a full stop is
    scored as an error. That manufactured error is the finding.
    """
    text = "یہ کتاب بہت اچھی ہے۔"
    reference = lums.normalize_reference(text)
    hypothesis = lums.normalize_hypothesis(text)
    assert reference.endswith("۔")
    assert not hypothesis.endswith("۔")
    assert reference != hypothesis
    assert wer(reference, hypothesis, mode=None) > 0


def test_the_hypothesis_whitelist_deletes_all_code_switched_english():
    """Guards against the reconstruction being widened to look reasonable.

    Their charset holds no Latin letters, so an English word in a hypothesis
    disappears entirely and is charged as a deletion. Most spoken Urdu is
    code-switched, so this is a large effect and must stay reproduced.
    """
    assert not any(ch.isascii() and ch.isalpha() for ch in lums.RECONSTRUCTED_CHARSET)
    hypothesis = lums.normalize_hypothesis("میں نے computer science پڑھی")
    assert hypothesis == "میں نے پڑھی"
    assert wer("میں نے computer science پڑھی", hypothesis, mode=None) > 0


def test_the_hypothesis_whitelist_damages_real_urdu_words():
    """Guards against forgetting that this reproduction is lossy on purpose.

    ``ژ`` and ``ء`` are absent from the reconstructed charset, so ``ژالہ``
    "hail" loses its first letter and ``اجزاء`` "components" loses its last.
    ``ژ`` is in this package's own PRESERVED set, which is why nothing may score
    with this module.
    """
    assert "ژ" in PRESERVED  # ژ
    assert "ژ" not in lums.RECONSTRUCTED_CHARSET
    assert lums.normalize_hypothesis("ژالہ باری") == "الہ باری"
    assert lums.normalize_hypothesis("اجزاء") == "اجزا"


def test_punctuation_removal_joins_two_words_on_both_sides():
    """Guards against a space being substituted for the deleted punctuation.

    Their scorer deletes rather than substitutes, so ``لاہور،کراچی`` becomes one
    token on both sides. That halves the token count of such lines and is part
    of what makes their numbers what they are.
    """
    text = "لاہور،کراچی"
    assert lums.normalize_reference(text) == "لاہورکراچی"
    assert lums.normalize_hypothesis(text) == "لاہورکراچی"
    assert len(lums.normalize_reference(text).split()) == 1


def test_the_charset_keeps_both_yehs_and_unifies_neither():
    """Guards against the reconstruction being tidied with a canonical map.

    Their reference text uses U+064A Arabic yeh and U+06CC Farsi yeh and folds
    neither, so identical-sounding words with different yehs score as errors.
    Adding unification here would silently improve their published numbers.
    """
    assert "ي" in lums.RECONSTRUCTED_CHARSET
    assert "ی" in lums.RECONSTRUCTED_CHARSET
    assert lums.normalize_hypothesis("علي") != lums.normalize_hypothesis("علی")


def test_the_charset_preserves_aspiration_and_nasalization():
    """Guards against the reproduction being blamed for a merge it does not make.

    Their protocol is wrong in several ways, but not this one. ``ھ`` and ``ں``
    are both in the charset, so the reproduction must keep the minimal pairs
    apart.
    """
    for aspirated, unaspirated in ASPIRATION_PAIRS:
        assert lums.normalize_hypothesis(aspirated) != lums.normalize_hypothesis(
            unaspirated
        )
    assert lums.normalize_hypothesis("ماں") != lums.normalize_hypothesis("مان")


def test_disfluency_removal_takes_the_whole_token_including_urdu():
    r"""Guards against the regex being narrowed to ASCII.

    Their rule is ``#\\S+``, which eats everything up to the next space. A bare
    ``#`` needs one following character to match and therefore survives.
    """
    assert lums.normalize_hypothesis("میں #um نے کہا") == "میں نے کہا"
    assert lums.normalize_hypothesis("میں #ہاں نے کہا") == "میں نے کہا"
    assert lums.normalize_hypothesis("میں # نے کہا") == "میں نے کہا"


def test_dataset_cleaning_turns_a_newline_into_a_word_boundary():
    r"""Guards against the step order in the released-dataset reproduction.

    ``ہم نے\\nجی جی`` must become four tokens, not three. The newline is mapped
    to a space before the whitelist runs, and getting that backwards would
    change the WER denominator of their conversational column.
    """
    cleaned = lums.clean_like_released_dataset("ہم نے\nجی جی")
    assert cleaned == "ہم نے جی جی"
    assert len(cleaned.split()) == 4
    assert lums.clean_like_released_dataset("ہم نے") == "ہم نے"


def test_dataset_cleaning_uses_the_narrower_recovered_set():
    """Guards against the two charsets being conflated.

    ``clean_like_released_dataset`` reproduces the dataset build, which removed
    harakat. ``normalize_hypothesis`` reproduces their scorer, whose
    reconstructed charset keeps them. Swapping the two would break the 471-row
    exact reproduction.
    """
    vocalized = "مُحَمَّد"
    assert lums.clean_like_released_dataset(vocalized) == "محمد"
    assert "َ" in lums.RECONSTRUCTED_CHARSET
    assert "َ" in lums.normalize_hypothesis(vocalized)


def test_dataset_cleaning_does_not_strip_at_the_end():
    """Guards against a tidy-up that would break the 471-of-471 reproduction.

    Five released transcriptions end in a space precisely because there is no
    final strip. Adding one would look like an improvement and would stop the
    reproduction matching.
    """
    assert lums.clean_like_released_dataset("ہاں۔") == "ہاں"
    assert lums.clean_like_released_dataset("ہاں ۔") == "ہاں "
    cleaned = lums.clean_like_released_dataset("ہاں ۔")
    assert lums.clean_like_released_dataset(cleaned) != cleaned


def test_an_explicit_charset_is_honoured_for_sensitivity_analysis():
    """Guards against the default charset being hardcoded past the argument.

    The reconstruction is a reconstruction. Being able to swap the set is how
    its sensitivity is measured, so the parameter must actually be used.
    """
    assert lums.normalize_hypothesis("ماں", charset=frozenset()) == ""
    assert lums.normalize_hypothesis("ماں", charset=frozenset("ما")) == "ما"
    assert lums.normalize_hypothesis("", charset=None) == ""


def test_lums_compat_mode_is_symmetric_and_does_more_than_the_reproduction():
    """Guards against the reported mode being confused with the reproduction.

    ``lums-compat`` is a symmetric protocol we report a column under; the
    ``lums`` module is an asymmetric reproduction that must never score
    anything new. They must not be equal.
    """
    text = "علي كي دكان۔"
    assert normalize(text, "lums-compat") == normalize(text, "lums-compat")
    assert normalize(text, "lums-compat") != lums.normalize_hypothesis(text)
    assert "ی" in normalize(text, "lums-compat")  # unified, unlike theirs
    # ۔ SURVIVES lums-compat on purpose. Their scorer's punctuation class
    # is five characters, r'[،.!\'"]', and U+06D4 is not one of them, so the
    # mark that actually ends an Urdu sentence rides into the token. That is a
    # finding about their protocol, not a bug in ours.
    assert "۔" in normalize(text, "lums-compat")
    assert "۔" not in normalize(text, "eval")


@pytest.mark.parametrize(
    "text", ["", " ", "\n", "#", "###", "۔۔۔", "‏", "ا", "ﷺ", "\ud800"]
)
def test_the_reproduction_never_crashes_on_degenerate_input(text):
    """Guards against a crash while reproducing a published table.

    The reproduction runs over someone else's released outputs, which contain
    whatever their models emitted.
    """
    lums.normalize_reference(text)
    lums.normalize_hypothesis(text)
    lums.clean_like_released_dataset(text)


# ================================================================================
# 9. Protocol plumbing
# ================================================================================


def test_protocols_are_frozen_and_with_returns_a_new_object():
    """Guards against an ablation mutating the shared EVAL singleton.

    ``EVAL`` is a module-level constant. If ``with_`` mutated it, every
    subsequent number in the process would be computed under the ablation.
    """
    before = EVAL.repair_spaces
    ablation = EVAL.with_(repair_spaces=False)
    assert ablation is not EVAL
    assert EVAL.repair_spaces == before is True
    with pytest.raises(dataclasses.FrozenInstanceError):
        EVAL.repair_spaces = False  # type: ignore[misc]


def test_with_rejects_an_unknown_field_name():
    """Guards against a typo'd ablation silently doing nothing.

    ``EVAL.with_(repair_space=False)`` must not produce a protocol identical to
    EVAL but named as if it were an ablation.
    """
    with pytest.raises(TypeError) as excinfo:
        EVAL.with_(repair_space=False)
    assert "repair_space" in str(excinfo.value)


def test_character_unification_has_no_off_switch():
    """Guards against a protocol name describing a run that did not happen.

    There used to be a ``unify_chars`` field. It was documented, it appeared in
    ``--show-protocol``, and ``EVAL.with_(unify_chars=False)`` renamed the
    protocol to ``eval[unify_chars=False]`` while producing byte-identical
    output, because ``normalize_chars`` always applied the canonical map. An
    ablation row printed under that name would have been a false claim.

    The field was removed rather than made to work: a configuration with Urdu
    letter unification off is not Urdu normalization. Setting it must now fail
    loudly instead of lying quietly.
    """
    with pytest.raises(TypeError, match="unknown protocol fields"):
        EVAL.with_(unify_chars=False)
    assert "unify_chars" not in EVAL.__dataclass_fields__
    assert apply_protocol("كتاب علي", EVAL) == "کتاب علی"


def test_whitespace_collapsing_has_no_off_switch():
    """Guards against the second field that could not be honoured.

    ``collapse_whitespace`` was a documented field that did nothing: the
    pipeline collapses before the token steps regardless, so by the time the
    flag was consulted the whitespace was already gone. Removed for the same
    reason as ``unify_chars``: the tokenizer cannot cope with empty tokens, so
    it was never the caller's to switch off.
    """
    with pytest.raises(TypeError, match="unknown protocol fields"):
        DISPLAY.with_(collapse_whitespace=False)
    assert "collapse_whitespace" not in DISPLAY.__dataclass_fields__
    assert apply_protocol("ایک   دو\tتین\nچار", DISPLAY) == "ایک دو تین چار"


def test_an_override_that_changes_nothing_does_not_rename_the_protocol():
    """Guards against a results table showing a phantom ablation row.

    The name is the protocol's identity in every report. Renaming a protocol
    whose settings did not change invents a distinction that does not exist.
    """
    unchanged = LUMS_COMPAT.with_(repair_spaces=False)
    assert unchanged.name == LUMS_COMPAT.name


def test_an_unknown_mode_names_the_valid_modes():
    """Guards against an unhelpful KeyError on a typo.

    The failure has to say what the legal values are, because the cost of
    guessing wrong is a number reported under the wrong protocol.
    """
    from urdunorm import get_protocol

    with pytest.raises(ValueError) as excinfo:
        get_protocol("Eval")
    message = str(excinfo.value)
    for mode in MODES:
        assert mode in message


def test_every_declared_mode_resolves_and_is_reachable_from_the_cli():
    """Guards against MODES drifting from the actual protocol registry.

    ``MODES`` is what the CLI offers as choices and what documentation lists.
    A mode named there but missing from the registry would fail only at run
    time.
    """
    from urdunorm import get_protocol

    for mode in MODES:
        assert get_protocol(mode).name == mode
        assert run_cli(["--mode", mode], "ماں\n").returncode == 0


def test_display_keeps_what_eval_removes():
    """Guards against the two modes converging.

    ``display`` is documented as conservative: diacritics and punctuation
    survive. If it ever matched ``eval`` the package would have two names for
    one protocol.
    """
    vocalized = "مُحَمَّد صَاحِب۔"
    assert normalize(vocalized, "display") == "مُحَمَّد صَاحِب۔"
    assert normalize(vocalized, "eval") == "محمد صاحب"
    assert normalize("کیلئے", "display") == "کیلئے"
    assert normalize("کیلئے", "eval") == "کے لیے"
