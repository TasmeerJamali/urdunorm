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
        fold_arabic_alef: Fold ``أ إ ٱ`` to plain ``ا``. The core
            character map is not optional and has no flag: a configuration with
            Urdu letter unification switched off is not Urdu normalization, and
            a boolean that silently meant something narrower was worse than no
            boolean at all.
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
        zwnj: What to do with ZWNJ U+200C and ZWSP U+200B. ``"space"``,
            ``"delete"`` or ``"keep"``. These sit exactly where an Urdu compound
            boundary falls, so the choice changes the token count and therefore
            the WER denominator. ``eval`` uses ``"space"``: deleting would pick
            the run-together spelling by fiat, whereas a space lets the reviewed
            space-repair lexicon decide, so ZWNJ-marked, space-marked and
            run-together text all converge on one form. Safe because the CLE
            Urdu word list contains no ZWNJ in 149,466 headwords, so a space
            cannot split a real word. ``display`` keeps it, since a ZWNJ the
            author typed is part of how they wrote the word.
    Note there is no whitespace-collapsing flag. Collapsing is unconditional:
    the tokenizer cannot cope with empty tokens, so it is not the caller's to
    switch off. A field that silently did nothing would be worse, since a
    protocol is serialised into every results file.
    """

    name: str
    fold_arabic_alef: bool = True
    remove_diacritics: bool = False
    remove_punctuation: bool = False
    punctuation_set: str = "full"
    unify_digits: bool = False
    digit_target: str = "ascii"
    numbers_to_words: bool = False
    repair_spaces: bool = False
    lowercase_latin: bool = False
    zwnj: str = "space"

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
        # An override that changes nothing must not rename the protocol.
        # `--mode lums-compat --no-space-repair` is already lums-compat, and
        # reporting it as lums-compat[repair_spaces=False] puts one protocol in a
        # results table under two names.
        overrides = {
            key: value
            for key, value in overrides.items()
            if key == "name" or getattr(self, key) != value
        }
        if not overrides:
            return self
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
    zwnj="keep",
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
    2. Digits, BEFORE punctuation. This one is load-bearing and was once the
       other way round. Folding the numeral systems rewrites the Arabic decimal
       separator U+066B and thousands separator U+066C into ASCII ``.`` and
       ``,``. If that happens after punctuation has already been removed, the
       ASCII punctuation it injects survives to the end, and the same number
       written in two numeral systems stops comparing equal:
       ``۳٫۵`` came out as ``3.5`` while ``3.5`` came out as ``3 5``,
       charging a perfect transcriber 66.67 percent on that token and breaking
       this package's own idempotence property on real text.
    3. Punctuation to spaces, so space repair sees real token boundaries.
    4. Space repair, on tokens.
    5. Latin lowercasing.
    6. Whitespace collapse last, since every earlier step can introduce spaces.

    Args:
        text: Raw input.
        protocol: The configuration to apply.

    Returns:
        Normalized text.
    """
    # None is a bug in the caller, not an empty transcript. Returning "" for it
    # made wer(refs, [None]) report a clean 1.0, which reads as "the model got
    # everything wrong" rather than "a row of your data is missing". An empty
    # string is still valid: a model legitimately emits nothing.
    if text is None:
        raise TypeError(
            'normalize() got None. An empty transcript is "", not None; None '
            "here usually means a missing field in a manifest or a hypothesis "
            "file, and silently scoring it as a total miss would hide that."
        )
    if not isinstance(text, str):
        raise TypeError(f"normalize() expects str, got {type(text).__name__}")
    if not text:
        return ""

    out = chars.normalize_chars(
        text,
        remove_diacritics=protocol.remove_diacritics,
        fold_arabic_alef=protocol.fold_arabic_alef,
        zwnj=protocol.zwnj,
    )

    # Digits before punctuation. See the step-order note above: unifying the
    # numeral systems injects ASCII "." and "," in place of U+066B and U+066C,
    # and anything injected after the punctuation pass never gets removed.
    if protocol.unify_digits:
        out = digits.unify_digits(out, target=protocol.digit_target)
    if protocol.numbers_to_words:
        # Spelling out numbers only makes sense on a single numeral system, and
        # it has to see the grouping commas and the decimal point while they are
        # still there, otherwise "1,500" has already become "1 500" and reads as
        # two numbers.
        out = digits.unify_digits(out, target="ascii")
        out = digits.numbers_to_words(out)
        # Spelling a number out inserts letters next to whatever surrounded the
        # digits, and that can create a base-plus-mark pair the character pass
        # never saw. "۹" followed by a combining hamza became "نو" plus that
        # hamza, which composes to "نؤ": not NFC, and not idempotent,
        # breaking two invariants every other protocol holds. Re-settle.
        out = chars.normalize_chars(
            out,
            remove_diacritics=protocol.remove_diacritics,
            fold_arabic_alef=protocol.fold_arabic_alef,
        )

    if protocol.remove_punctuation:
        out = segment.strip_punctuation(out, punctuation_set=protocol.punctuation_set)

    # Collapse before token work so that punctuation-to-space has not left the
    # tokenizer looking at empty strings. Unconditional: the tokenizer downstream
    # cannot cope with empty tokens, so this is not the caller's flag to set.
    out = segment.collapse_whitespace(out)

    if protocol.repair_spaces:
        out = segment.repair_spaces(out)

    if protocol.lowercase_latin:
        out = segment.lowercase_latin(out)

    return segment.collapse_whitespace(out)


def normalize(text: str, mode: str = "eval") -> str:
    """Normalize ``text`` under the named mode.

    Args:
        text: Raw input.
        mode: One of ``eval``, ``display``, ``lums-compat``.

    Returns:
        Normalized text.
    """
    return apply_protocol(text, get_protocol(mode))
