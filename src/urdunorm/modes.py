"""The three normalization protocols.

A mode is a frozen configuration, not a function. Making it data means a paper
can state the exact settings used, and a reviewer can diff two protocols instead
of reading two code paths.

``eval``
    The protocol this project reports under. Aggressive: unify characters, strip
    diacritics, drop punctuation, unify digits, repair spaces, lowercase Latin.

``display``
    Conservative. Unify characters only. Diacritics and punctuation survive.
    For human-facing transcripts.

``lums-compat``
    Reproduces the preprocessing described in WER We Stand (COLING 2025), the
    only published Urdu ASR benchmark, so our numbers can be compared to theirs.
    Reimplemented from the paper's description. What the paper leaves ambiguous,
    and what we assumed, is documented in the whisp_urdu repo under
    ``.claude/lums-normalization-notes.md``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final, Literal

from . import chars, digits, segment

Mode = Literal["eval", "display", "lums-compat"]

MODES: Final[tuple[str, ...]] = ("eval", "display", "lums-compat")


@dataclass(frozen=True)
class Protocol:
    """A complete, inspectable normalization configuration.

    Attributes:
        name: Identifier reported alongside every metric.
        unify_chars: Apply the canonical character map. Always on; a mode with
            this off is not Urdu normalization.
        fold_arabic_alef: Fold ``أ إ ٱ`` to plain ``ا``.
        remove_diacritics: Strip harakat, superscript alef, and Quranic marks.
        remove_punctuation: Replace punctuation with a space, delete apostrophes.
        punctuation_set: Which characters count as punctuation. ``"full"`` is the
            Urdu and ASCII set in :data:`urdunorm.segment.PUNCTUATION`.
            ``"lums"`` is the five-character class from the WER We Stand scorer,
            which notably keeps the Urdu full stop ``۔``.
        unify_digits: Fold the three numeral systems onto one.
        digit_target: ``"ascii"`` or ``"urdu"``.
        numbers_to_words: Rewrite digit runs as Urdu words. Off until the number
            tables are reviewed.
        repair_spaces: Apply the space-repair lexicon.
        lowercase_latin: Lowercase Latin-script tokens.
        collapse_whitespace: Collapse whitespace runs and strip the ends.
    """

    name: str
    unify_chars: bool = True
    fold_arabic_alef: bool = True
    remove_diacritics: bool = False
    remove_punctuation: bool = False
    punctuation_set: str = "full"
    unify_digits: bool = False
    digit_target: str = "ascii"
    numbers_to_words: bool = False
    repair_spaces: bool = False
    lowercase_latin: bool = False
    collapse_whitespace: bool = True

    def with_(self, **overrides: object) -> Protocol:
        """Return a copy with fields overridden.

        Ablations are the point of this method. Reporting ``eval`` with space
        repair switched off is how we show how much of the WER delta the lexicon
        accounts for.

        Args:
            **overrides: Any field of :class:`Protocol`.

        Returns:
            A new frozen protocol whose ``name`` records the deviation.

        Raises:
            TypeError: On an unknown field name.
        """
        known = set(self.__dataclass_fields__)
        unknown = sorted(set(overrides) - known)
        if unknown:
            raise TypeError(f"unknown protocol fields: {unknown}")
        if "name" not in overrides:
            suffix = "+".join(f"{k}={v}" for k, v in sorted(overrides.items()))
            overrides = {**overrides, "name": f"{self.name}[{suffix}]"}
        return replace(self, **overrides)  # type: ignore[arg-type]


EVAL: Final = Protocol(
    name="eval",
    remove_diacritics=True,
    remove_punctuation=True,
    unify_digits=True,
    digit_target="ascii",
    numbers_to_words=False,
    repair_spaces=True,
    lowercase_latin=True,
)

DISPLAY: Final = Protocol(
    name="display",
    remove_diacritics=False,
    remove_punctuation=False,
    unify_digits=False,
    repair_spaces=False,
    lowercase_latin=False,
)

# LUMS-COMPAT
#
# The symmetric protocol we report our second column under, built to match
# WER We Stand (COLING 2025) as closely as a symmetric transform can. Every field
# is justified in the whisp_urdu repo at .claude/lums-normalization-notes.md.
#
# Two deliberate differences from EVAL, each a finding rather than a default:
#
#   punctuation_set="lums"  Their scorer's punctuation class is five characters,
#                           r'[،.!\'"]', and does NOT include ۔ U+06D4, the
#                           Urdu full stop. The mark that actually ends an Urdu
#                           sentence survives their "remove punctuation".
#   repair_spaces=False     They do no space repair, while their own error
#                           analysis names orthographic variation as a top error
#                           source.
#
# We keep character unification here, which they do not do, because without it
# the mode cannot process Arabic-keyboard text at all. That divergence is
# recorded in the notes rather than hidden.
#
# Do not quietly align this with EVAL to make the two columns agree. The gap
# between them is the result we are reporting.
#
# Two parts of their protocol are NOT here, because they cannot be:
#   - It is asymmetric, reference filtered differently from hypothesis. See
#     urdunorm.lums for the faithful reproduction.
#   - Their WER is a macro-average of per-utterance rates rather than a corpus
#     rate, worth about four points. That is aggregation, not text, so it lives
#     in whisp.metrics.
LUMS_COMPAT: Final = Protocol(
    name="lums-compat",
    remove_diacritics=True,
    remove_punctuation=True,
    punctuation_set="lums",
    unify_digits=True,
    digit_target="ascii",
    numbers_to_words=False,
    repair_spaces=False,
    lowercase_latin=True,
)

_BY_NAME: Final[dict[str, Protocol]] = {
    "eval": EVAL,
    "display": DISPLAY,
    "lums-compat": LUMS_COMPAT,
}


def get_protocol(mode: str) -> Protocol:
    """Look up a protocol by mode name.

    Args:
        mode: One of ``eval``, ``display``, ``lums-compat``.

    Returns:
        The frozen protocol.

    Raises:
        ValueError: On an unknown mode. Listing the valid modes in the message
            matters: a typo that silently fell back to a default would produce a
            number reported under the wrong protocol.
    """
    try:
        return _BY_NAME[mode]
    except KeyError:
        valid = ", ".join(sorted(_BY_NAME))
        raise ValueError(f"unknown mode {mode!r}, expected one of: {valid}") from None


def apply_protocol(text: str, protocol: Protocol) -> str:
    """Normalize ``text`` under ``protocol``.

    The step order is fixed and deliberate:

    1. Characters first, so later steps see canonical codepoints.
    2. Punctuation to spaces, so space repair sees real token boundaries.
    3. Space repair, on tokens.
    4. Digits, after space repair so a lexicon entry cannot straddle a number.
    5. Latin lowercasing.
    6. Whitespace collapse last, since every earlier step can introduce spaces.

    Args:
        text: Raw input.
        protocol: The configuration to apply.

    Returns:
        Normalized text.
    """
    if not text:
        return ""

    out = chars.normalize_chars(
        text,
        remove_diacritics=protocol.remove_diacritics,
        fold_arabic_alef=protocol.fold_arabic_alef if protocol.unify_chars else False,
    )

    if protocol.remove_punctuation:
        out = segment.strip_punctuation(out, punctuation_set=protocol.punctuation_set)

    # Collapse before token work so that punctuation-to-space has not left the
    # tokenizer looking at empty strings.
    out = segment.collapse_whitespace(out)

    if protocol.repair_spaces:
        out = segment.repair_spaces(out)

    if protocol.unify_digits:
        out = digits.unify_digits(out, target=protocol.digit_target)
    if protocol.numbers_to_words:
        # Spelling out numbers only makes sense on a single numeral system.
        out = digits.unify_digits(out, target="ascii")
        out = digits.numbers_to_words(out)

    if protocol.lowercase_latin:
        out = segment.lowercase_latin(out)

    if protocol.collapse_whitespace:
        out = segment.collapse_whitespace(out)
    return out


def normalize(text: str, mode: str = "eval") -> str:
    """Normalize ``text`` under the named mode.

    Args:
        text: Raw input.
        mode: One of ``eval``, ``display``, ``lums-compat``.

    Returns:
        Normalized text.
    """
    return apply_protocol(text, get_protocol(mode))
