"""Faithful reproduction of the WER We Stand (COLING 2025) preprocessing.

This module exists for exactly one purpose: to check our evaluation harness
against the only published Urdu ASR benchmark. **Do not use it to score anything
new.** It reproduces behaviour we believe is wrong, on purpose, because
reproducing it is how we validate the rest of the harness.

Three things separate this from :mod:`urdunorm.modes`:

1. It is **asymmetric**. Their code applies a punctuation filter to the reference
   and a character whitelist to the hypothesis, never both to both, even though
   the paper says "both the ground truth and the model predictions".
2. Its punctuation class is **five characters and does not include the Urdu full
   stop** ``۔`` U+06D4.
3. The character whitelist their code applies to hypotheses is **not shipped**.
   Their scripts are all published and correct; one data file, ``src/chars.json``,
   is missing, so ``src/wer.py`` raises ``FileNotFoundError`` as cloned. Issue #1
   asking for it has been open since May 2025.

   The set here is a reconstruction, but a validated one: supplied to their own
   unmodified scorer it reproduces their published conversational column to a
   mean absolute error of 0.046 points, 7 of 17 exact. So their results ARE
   reproducible, just not out of the box.

Their WER is also a macro-average of per-utterance rates rather than a corpus
rate, which is worth about four points. That is an aggregation choice, not a text
transform, so it does not live here. See ``whisp.metrics.macro_average_rate``.

The full record of what the paper says, what their code does, and what we assumed
is in the whisp_urdu repo at ``.claude/lums-normalization-notes.md``.
"""

from __future__ import annotations

import re
from typing import Final, Optional

#: The literal punctuation class from ``src/wer.py``: ``pattern = r'[،.!\\'"]'``.
#:
#: Five characters. Note what is missing: U+06D4 ``۔``, the Urdu full stop,
#: which is what actually ends an Urdu sentence. Also missing are U+061F ``؟``,
#: U+061B ``؛``, and U+066A ``٪``. Reproduced exactly rather than corrected,
#: because their numbers came from this and not from a fixed version.
PUNCTUATION: Final[frozenset[str]] = frozenset(
    {
        "،",  # U+060C Arabic comma
        ".",  # U+002E
        "!",  # U+0021
        "'",  # U+0027
        '"',  # U+0022
    }
)

_PUNCTUATION_RE: Final = re.compile("[" + re.escape("".join(sorted(PUNCTUATION))) + "]")

#: Disfluency markers, from their stated rule for Seamless output: ``#um`` and
#: friends. Their regex is ``r'#\\S+'``, which needs at least one character after
#: the ``#`` to match, so a bare ``#`` survives.
_DISFLUENCY_RE: Final = re.compile(r"#\S+")

#: Characters recovered by diffing all 471 rows of ``raw_transcription`` against
#: ``transcription`` in the released ``urdu-asr/csalt-voice`` dataset. 44 survive
#: that cleaning, 18 are removed.
#:
#: Note ``ي`` here is U+064A **Arabic** yeh, not U+06CC Farsi yeh. Their
#: reference text uses both and unifies neither.
_RECOVERED_FROM_DATASET: Final[frozenset[str]] = frozenset(
    " 14"
    "آؤئابتثجحخدذرزسشصضطظعغفقلمنو"
    "ي"  # U+064A Arabic yeh, present in their references
    "ٹپچڈڑکگںھہی"
    "ے"
)

#: The five harakat their own ``Data Analysis.ipynb`` subtracts explicitly, which
#: is evidence that ``chars.json`` contains them.
_HARAKAT: Final[frozenset[str]] = frozenset("ًَُِّ")

#: ASCII digits. Only ``1`` and ``4`` occur in the 471 references, so the dataset
#: diff cannot see the rest. Adding them is what closes most of the residual
#: against the published table.
_ASCII_DIGITS: Final[frozenset[str]] = frozenset("0123456789")

#: Reconstruction of their ``src/chars.json``, which is missing from their
#: repository. This is **not** their file, but it is validated against their
#: published numbers rather than merely guessed.
#:
#: Validation: supplying this set to their own unmodified ``src/wer.py``, against
#: their own released ``outputs/`` and the released dataset, reproduces the
#: conversational column of Table 3 to a mean absolute error of **0.046 points**,
#: maximum **0.14**, with **7 of 17 numbers exact to two decimals**. See
#: ``bin/eval/reproduce_lums.py`` in the whisp_urdu repo.
#:
#: Still undetermined, because none of these occur in the 471 references and
#: adding them does not improve the fit: Latin script, U+0629, U+06C3, U+0649,
#: U+0643, U+0647, U+06C0, U+06C2, U+06D3, U+0698, U+0640, U+200C, U+200D, and
#: the Arabic-Indic digit ranges.
RECONSTRUCTED_CHARSET: Final[frozenset[str]] = (
    _RECOVERED_FROM_DATASET | _HARAKAT | _ASCII_DIGITS
)

#: Characters the released dataset's cleaning removed. Kept for the record and
#: asserted against :data:`RECONSTRUCTED_CHARSET` in tests.
REMOVED_BY_DATASET_CLEANING: Final[frozenset[str]] = frozenset(
    "\n"
    "!,-./"
    " "  # NBSP
    "،"  # ،
    "؟"  # ؟
    "ء"  # ء
    "ًَُِّ"  # harakat
    "ٰ"  # superscript alef
    "۔"  # ۔
    "‏"  # RLM
)

_WHITESPACE_RE: Final = re.compile(r"\s+")


def _assert_charsets_disjoint() -> None:
    """Fail at import if the recovered sets overlap.

    The recovered set and the removed set come from the same diff, so an overlap
    means one of the two transcriptions was misread. Only the recovered set is
    checked: the harakat and digits added on top are deliberately drawn from
    characters the dataset cleaning removed or never contained.
    """
    overlap = _RECOVERED_FROM_DATASET & REMOVED_BY_DATASET_CLEANING
    if overlap:
        joined = ", ".join(f"U+{ord(c):04X}" for c in sorted(overlap))
        raise AssertionError(f"charsets overlap: {joined}")


_assert_charsets_disjoint()


def normalize_reference(text: str) -> str:
    """Reproduce their reference-side preprocessing.

    From ``compute_wer_arl``: strip the five-character punctuation class, then
    collapse whitespace.

    Note that ``compute_wer_csalt``, the path that produced their conversational
    numbers, does not even do this. It uses the dataset's ``transcription`` field
    verbatim, which had already been cleaned by whatever built the dataset. Use
    :func:`clean_like_released_dataset` for that path.

    Args:
        text: A raw reference transcript.

    Returns:
        The reference as their scorer would see it.
    """
    return _WHITESPACE_RE.sub(" ", _PUNCTUATION_RE.sub("", text)).strip()


def normalize_hypothesis(text: str, *, charset: Optional[frozenset[str]] = None) -> str:
    """Reproduce their hypothesis-side preprocessing.

    From ``src/wer.py``: remove ``#``-marked disfluencies, then delete every
    character not in ``chars.json``.

    Args:
        text: A raw model hypothesis.
        charset: Whitelist to apply. Defaults to
            :data:`RECONSTRUCTED_CHARSET`, which is a reconstruction and a lower
            bound, not their file. Pass an explicit set to run a sensitivity
            analysis.

    Returns:
        The hypothesis as their scorer would see it.
    """
    allowed = RECONSTRUCTED_CHARSET if charset is None else charset
    without_disfluencies = _DISFLUENCY_RE.sub("", text)
    kept = "".join(ch for ch in without_disfluencies if ch in allowed)
    return _WHITESPACE_RE.sub(" ", kept).strip()


def clean_like_released_dataset(text: str) -> str:
    r"""Reproduce the cleaning baked into the released ``csalt-voice`` dataset.

    This is the transform that turns ``raw_transcription`` into
    ``transcription``, the field their conversational scoring uses verbatim as the
    reference. Reconstructed to reproduce **471 of 471** released rows exactly,
    agreed by two independent reconstructions.

    The step order is unusual and it matters:

    1. map newline and NBSP to a space
    2. collapse whitespace runs
    3. strip
    4. delete every character outside the whitelist

    with no second collapse and no final strip. That is why five released
    transcriptions end in a space and five contain a double space. It is also why
    ``ہم نے\\nجی جی`` becomes ``ہم نے جی جی`` and not ``ہم نےجی جی``: newlines
    become word boundaries, which changes the token count and therefore the WER
    denominator.

    Their repository's own ``clean()`` function does **not** do this. With the
    same character set it reproduces only 366 of 471 rows, because it strips at
    the end.

    Args:
        text: A ``raw_transcription`` value.

    Returns:
        The ``transcription`` value.
    """
    mapped = text.replace("\n", " ").replace(" ", " ")
    collapsed = _WHITESPACE_RE.sub(" ", mapped).strip()
    return "".join(ch for ch in collapsed if ch in _RECOVERED_FROM_DATASET)
