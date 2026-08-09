"""Character-level normalization for Urdu.

Everything here operates on codepoints. Every rule is a named constant with its
codepoint in the name or the comment, because the characters that must never be
merged look identical in most editor fonts: ``ھ`` do-chashmi heh against
``ہ`` heh goal, and ``ں`` noon ghunna against ``ن``. Naming
them means a wrong rule reads as ``DO_CHASHMI_HEH: HEH_GOAL`` in a diff rather
than as two glyphs nobody can tell apart.

The zero-width members of :data:`FORMAT_CONTROLS` and :data:`BOUNDARY_CONTROLS`
are built from integer ranges for the same reason: they are invisible, so they
must not be typed as literals.

Pipeline order matters and is fixed:

1. NFC, so precomposed hamza forms are composed before anything inspects marks.
2. Fold Arabic presentation forms, so ``ﻻ`` behaves like ``لا``.
3. Compose Urdu hamza sequences that NFC cannot reach.
4. Unify characters to canonical Urdu.
5. Strip formatting controls and tatweel.
6. Strip diacritics (eval mode only).

Steps 1 to 5 are safe for display output. Step 6 is lossy.
"""

from __future__ import annotations

import unicodedata
from typing import Final

# --------------------------------------------------------------------------------
# Named codepoints
# --------------------------------------------------------------------------------

ARABIC_YEH: Final = "ي"  # ي
ALEF_MAKSURA: Final = "ى"  # ى
FARSI_YEH: Final = "ی"  # ی
ARABIC_KAF: Final = "ك"  # ك
KEHEH: Final = "ک"  # ک
ARABIC_HEH: Final = "ه"  # ه
HEH_GOAL: Final = "ہ"  # ہ
TEH_MARBUTA: Final = "ة"  # ة
TEH_MARBUTA_GOAL: Final = "ۃ"  # ۃ
HEH_WITH_YEH_ABOVE: Final = "ۀ"  # ۀ
HEH_GOAL_WITH_HAMZA: Final = "ۂ"  # ۂ

DO_CHASHMI_HEH: Final = "ھ"  # ھ  aspiration. never merge.
NOON_GHUNNA: Final = "ں"  # ں  nasalization. never merge.
BARREE_YEH: Final = "ے"  # ے
BARREE_YEH_HAMZA: Final = "ۓ"  # ۓ
ALEF_MADDA: Final = "آ"  # آ
ALEF: Final = "ا"  # ا
WAW: Final = "و"  # و
YEH_HAMZA: Final = "ئ"  # ئ
WAW_HAMZA: Final = "ؤ"  # ؤ
ALEF_HAMZA_ABOVE: Final = "أ"  # أ
ALEF_HAMZA_BELOW: Final = "إ"  # إ
ALEF_WASLA: Final = "ٱ"  # ٱ

HAMZA_ABOVE: Final = "ٔ"  # combining hamza above
HAMZA_BELOW: Final = "ٕ"  # combining hamza below
TATWEEL: Final = "ـ"  # ـ kashida, decorative only
URDU_FULL_STOP: Final = "۔"  # ۔

ZWNJ: Final = "‌"
ZWJ: Final = "‍"

# --------------------------------------------------------------------------------
# Preserved set. Asserted in tests. Nothing in this module may map these away.
# --------------------------------------------------------------------------------

#: Characters that are phonemically distinctive in Urdu. Merging any of these into
#: a visually similar neighbour changes the word. This frozenset is the contract:
#: every mapping table in this module is checked against it at import time.
PRESERVED: Final[frozenset[str]] = frozenset(
    {
        DO_CHASHMI_HEH,  # ھ  بھ is not بہ
        NOON_GHUNNA,  # ں  ہاں is not ہان
        BARREE_YEH,  # ے
        BARREE_YEH_HAMZA,  # ۓ
        ALEF_MADDA,  # آ
        YEH_HAMZA,  # ئ
        WAW_HAMZA,  # ؤ
        HEH_GOAL_WITH_HAMZA,  # ۂ
        # Retroflex and Perso-Urdu consonants.
        "ٹ",  # ٹ
        "ڈ",  # ڈ
        "ڑ",  # ڑ
        "پ",  # پ
        "چ",  # چ
        "ژ",  # ژ
        "گ",  # گ
        "ۑ",  # ۑ  rare, but distinct
        "ہ",  # ہ  heh goal is the target of unification, never a source
        "ی",  # ی  farsi yeh is the target of unification, never a source
        "ک",  # ک  keheh is the target of unification, never a source
    }
)

# --------------------------------------------------------------------------------
# Unification tables
# --------------------------------------------------------------------------------

#: Core table from the project orthography reference. Applied in every mode,
#: including ``display``: these are spelling variants of the same Urdu letter, not
#: information.
CANONICAL_MAP: Final[dict[str, str]] = {
    ARABIC_YEH: FARSI_YEH,  # ي -> ی
    ALEF_MAKSURA: FARSI_YEH,  # ى -> ی
    ARABIC_KAF: KEHEH,  # ك -> ک
    ARABIC_HEH: HEH_GOAL,  # ه -> ہ   see AMBIGUITY note below
    TEH_MARBUTA: HEH_GOAL,  # ة -> ہ
    TEH_MARBUTA_GOAL: HEH_GOAL,  # ۃ -> ہ
    HEH_WITH_YEH_ABOVE: HEH_GOAL_WITH_HAMZA,  # ۀ -> ۂ
}

# AMBIGUITY, ARABIC_HEH -> HEH_GOAL.
#
# Arabic keyboards have no ھ do-chashmi heh, so text typed on them uses
# ه for two different Urdu letters:
#
#   بهت   intended بہت   (heh goal)      -> mapping to ہ is correct
#   بهائی intended بھائی (do-chashmi heh) -> mapping to ہ is WRONG
#
# Nothing at the character level can tell these apart; it needs a lexicon. We
# apply the mapping the project reference specifies, because heh goal is much the
# more common intent, and expose the lexicon hook below so the wrong cases can be
# repaired where we have evidence. Cases still wrong after that are counted in
# docs/normalizer-comparison.md rather than hidden.

#: Arabic-only alef forms that carry no Urdu phonemic contrast. Urdu writes all of
#: these as plain alef. Kept separate from CANONICAL_MAP so the extension is
#: visible and can be switched off.
ARABIC_ALEF_MAP: Final[dict[str, str]] = {
    ALEF_HAMZA_ABOVE: ALEF,  # أ -> ا
    ALEF_HAMZA_BELOW: ALEF,  # إ -> ا
    ALEF_WASLA: ALEF,  # ٱ -> ا
}

#: Sequences NFC will not compose, because the precomposed Urdu character
#: decomposes to the *Arabic* base letter, not the Urdu one. Text that already
#: uses Farsi yeh or heh goal therefore keeps a dangling combining hamza. Without
#: this table, ``یٔ`` never compares equal to ``ئ``.
HAMZA_COMPOSE_MAP: Final[dict[str, str]] = {
    FARSI_YEH + HAMZA_ABOVE: YEH_HAMZA,  # ی + ٔ  -> ئ
    ARABIC_YEH + HAMZA_ABOVE: YEH_HAMZA,  # ي + ٔ  -> ئ
    ALEF_MAKSURA + HAMZA_ABOVE: YEH_HAMZA,  # ى + ٔ  -> ئ
    WAW + HAMZA_ABOVE: WAW_HAMZA,  # و + ٔ  -> ؤ
    ALEF + HAMZA_ABOVE: ALEF_HAMZA_ABOVE,  # ا + ٔ  -> أ  (then -> ا)
    ALEF + HAMZA_BELOW: ALEF_HAMZA_BELOW,  # ا + ٕ  -> إ  (then -> ا)
    BARREE_YEH + HAMZA_ABOVE: BARREE_YEH_HAMZA,  # ے + ٔ -> ۓ
    HEH_GOAL + HAMZA_ABOVE: HEH_GOAL_WITH_HAMZA,  # ہ + ٔ -> ۂ
    ARABIC_HEH + HAMZA_ABOVE: HEH_GOAL_WITH_HAMZA,  # ه + ٔ -> ۂ
}

#: Characters a composition rule is allowed to consume, because a real Unicode
#: composition exists for them: each is a base letter that takes a hamza or a
#: maddah and becomes a different precomposed letter.
#:
#: Everything else in :data:`PRESERVED` has no composition at all. ``ھ``
#: and ``ں`` in particular are never the base of anything, so a rule that
#: consumes one is not composing, it is merging.
COMPOSABLE_BASES: Final[frozenset[str]] = frozenset(
    {
        FARSI_YEH,  # ی + ٔ -> ئ
        ARABIC_YEH,  # ي + ٔ -> ئ
        ALEF_MAKSURA,  # ى + ٔ -> ئ
        WAW,  # و + ٔ -> ؤ
        ALEF,  # ا + ٔ -> أ, ا + ٓ -> آ
        BARREE_YEH,  # ے + ٔ -> ۓ
        HEH_GOAL,  # ہ + ٔ -> ۂ
        ARABIC_HEH,  # ه + ٔ -> ۂ
    }
)

# --------------------------------------------------------------------------------
# Removal sets
# --------------------------------------------------------------------------------


def _range(start: int, end: int) -> str:
    """Return every codepoint from ``start`` to ``end`` inclusive as a string."""
    return "".join(chr(cp) for cp in range(start, end + 1))


#: Harakat, superscript alef, and Quranic annotation marks. Removed in ``eval``,
#: kept in ``display``.
#:
#: The range deliberately stops before ٔ hamza above and ٕ hamza below.
#: Those two are hamza carriers, not vowel marks, and removing them destroys ئ
#: and ؤ in any text where NFC left them decomposed.
DIACRITICS: Final[frozenset[str]] = frozenset(
    _range(0x064B, 0x0652)  # fathatan .. sukun
    + "ٰ"  # superscript alef
    + _range(0x06D6, 0x06ED)  # small high/low Quranic marks
    + "ٓ"  # maddah above
    + _range(0x08D3, 0x08FF)  # Arabic Extended-A marks, scraped-text noise
    + _range(0xFE00, 0xFE0F)  # variation selectors
)

#: Zero-width and bidirectional formatting controls that are pure noise: they
#: carry no phonemic content and mark no boundary. Deleted outright.
#:
#: ZWNJ and ZWSP are deliberately NOT in this set. See
#: :data:`BOUNDARY_CONTROLS`.
FORMAT_CONTROLS: Final[frozenset[str]] = frozenset(
    "‍"  # U+200D ZWJ, a joining hint with no boundary meaning
    + _range(0x200E, 0x200F)  # LRM, RLM
    + _range(0x202A, 0x202E)  # bidi embedding and override
    + _range(0x2066, 0x2069)  # bidi isolates
    + "﻿"  # BOM / zero width no-break space
    + "­"  # soft hyphen
    + "᠎"  # Mongolian vowel separator, historically zero-width
)

#: U+200C ZWNJ, the one zero-width control that carries meaning in Urdu. It sits
#: exactly where a compound boundary falls, so what happens to it changes the
#: token count and therefore the WER denominator. That makes it a protocol
#: decision rather than a fixed rule, so ``Protocol.zwnj`` chooses: turn it into
#: a space and let the reviewed lexicon decide, delete it and take the
#: run-together spelling, or keep it.
#:
#: Safe to turn into a space: the 149,466-entry CLE Urdu word list contains no
#: ZWNJ at all, so no dictionary headword depends on one and a space cannot split
#: a real word in two.
BOUNDARY_CONTROLS: Final[frozenset[str]] = frozenset("\u200c")

#: U+200B ZERO WIDTH SPACE is not a joiner and carries no lexical meaning. Its
#: name is not an accident: it is a line-break opportunity, so it is whitespace
#: and is treated as such in every mode. Grouping it with ZWNJ meant a line
#: containing only a ZWSP did not normalize to the empty string in ``display``.
ZERO_WIDTH_SPACE: Final[frozenset[str]] = frozenset("\u200b")

#: Removed in every mode, including ``display``. Tatweel is a justification glyph
#: with no reading; keeping it would make ``کــتاب`` a different word from
#: ``کتاب`` in every downstream comparison.
ALWAYS_REMOVE: Final[frozenset[str]] = frozenset(TATWEEL)

#: Codepoint ranges holding Arabic presentation forms. NFC leaves these alone
#: because they are compatibility characters; only NFKC folds them. We fold them
#: per-character so the rest of the string never sees NFKC, which would also
#: rewrite Latin full-width letters, fractions, and superscripts.
_PRESENTATION_RANGES: Final[tuple[tuple[int, int], ...]] = (
    (0xFB50, 0xFDFF),  # Arabic Presentation Forms-A, incl. ligatures
    (0xFE70, 0xFEFC),  # Arabic Presentation Forms-B
)


# --------------------------------------------------------------------------------
# Table consistency, checked at import time
# --------------------------------------------------------------------------------


def _assert_tables_consistent() -> None:
    """Fail at import if any table would destroy a preserved character.

    A normalizer that silently merges ``ھ`` into ``ہ`` produces WER
    numbers that look fine and are wrong. Better to refuse to import.
    """
    for table_name, table in (
        ("CANONICAL_MAP", CANONICAL_MAP),
        ("ARABIC_ALEF_MAP", ARABIC_ALEF_MAP),
    ):
        for src in table:
            if src in PRESERVED:
                raise AssertionError(
                    f"{table_name} maps preserved character U+{ord(src):04X} away"
                )

    # HAMZA_COMPOSE_MAP needs its own check, and a different one, because its
    # keys are sequences. A preserved character may legitimately be consumed
    # here: ے + ٔ -> ۓ is the entire point of the table. What may
    # never be consumed is a character that has no composition, and that is
    # exactly how the ھ -> ہ merge would be smuggled past a
    # naive check. Omitting this once let a rule turning بھٔائی into
    # بہائی pass the guard cleanly.
    for sequence, target in HAMZA_COMPOSE_MAP.items():
        for char in PRESERVED:
            consumed = sequence.count(char) - target.count(char)
            if consumed > 0 and char not in COMPOSABLE_BASES:
                raise AssertionError(
                    f"HAMZA_COMPOSE_MAP rule {sequence!r} -> {target!r} consumes "
                    f"U+{ord(char):04X}, which has no composition and must "
                    "therefore never be consumed"
                )
    for removal_name, removal in (
        ("DIACRITICS", DIACRITICS),
        ("FORMAT_CONTROLS", FORMAT_CONTROLS),
        ("BOUNDARY_CONTROLS", BOUNDARY_CONTROLS),
        ("ZERO_WIDTH_SPACE", ZERO_WIDTH_SPACE),
        ("ALWAYS_REMOVE", ALWAYS_REMOVE),
    ):
        overlap = removal & PRESERVED
        if overlap:
            joined = ", ".join(f"U+{ord(c):04X}" for c in sorted(overlap))
            raise AssertionError(f"{removal_name} removes preserved: {joined}")
    if HAMZA_ABOVE in DIACRITICS or HAMZA_BELOW in DIACRITICS:
        raise AssertionError("hamza carriers must not be in DIACRITICS")
    both = FORMAT_CONTROLS & BOUNDARY_CONTROLS
    if both:
        joined = ", ".join(f"U+{ord(c):04X}" for c in sorted(both))
        raise AssertionError(
            f"{joined} is both deleted and turned into a space; pick one"
        )


_assert_tables_consistent()


# --------------------------------------------------------------------------------
# Translation tables, built once
# --------------------------------------------------------------------------------

_CANONICAL_TABLE: Final = str.maketrans(CANONICAL_MAP)
_ARABIC_ALEF_TABLE: Final = str.maketrans(ARABIC_ALEF_MAP)
_DELETE_ALWAYS: Final = str.maketrans(dict.fromkeys(ALWAYS_REMOVE))
_DELETE_CONTROLS: Final = str.maketrans(dict.fromkeys(FORMAT_CONTROLS))
_BOUNDARY_TO_SPACE: Final = str.maketrans(dict.fromkeys(BOUNDARY_CONTROLS, " "))
_ZWSP_TO_SPACE: Final = str.maketrans(dict.fromkeys(ZERO_WIDTH_SPACE, " "))
_DELETE_DIACRITICS: Final = str.maketrans(dict.fromkeys(DIACRITICS))


# --------------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------------


def _needs_presentation_fold(text: str) -> bool:
    return any(lo <= ord(ch) <= hi for ch in text for lo, hi in _PRESENTATION_RANGES)


def fold_presentation_forms(text: str) -> str:
    """Expand Arabic presentation forms to their nominal characters.

    Scraped and PDF-extracted Urdu is full of these. ``ﻻ`` renders as لا but
    is a single codepoint, so it matches nothing.

    Ligatures that NFKC expands into whole phrases are expanded too, for example
    ``ﷺ`` becoming the full sallallahu-alayhi-wasallam phrase. That is the
    right call for ASR evaluation, where the reference transcript spells the
    phrase out.
    """
    if not _needs_presentation_fold(text):
        return text
    out: list[str] = []
    for ch in text:
        cp = ord(ch)
        if any(lo <= cp <= hi for lo, hi in _PRESENTATION_RANGES):
            out.append(unicodedata.normalize("NFKC", ch))
        else:
            out.append(ch)
    return "".join(out)


def compose_hamza(text: str) -> str:
    """Compose base-plus-hamza sequences that NFC leaves apart.

    Runs longest-key-first so two-character keys are matched before any
    single-character rule can consume the base letter.
    """
    if HAMZA_ABOVE not in text and HAMZA_BELOW not in text:
        return text
    for seq, target in sorted(HAMZA_COMPOSE_MAP.items(), key=lambda kv: -len(kv[0])):
        if seq in text:
            text = text.replace(seq, target)
    return text


def unify(text: str, *, fold_arabic_alef: bool = True) -> str:
    """Map spelling variants onto canonical Urdu characters.

    Args:
        text: Input, expected to be NFC already.
        fold_arabic_alef: Also map ``أ إ ٱ`` to plain ``ا``. On by default. Urdu
            makes no phonemic use of these forms, but ``display`` callers who want
            to keep the source spelling can switch it off.

    Returns:
        Text with only canonical Urdu letters.
    """
    text = text.translate(_CANONICAL_TABLE)
    if fold_arabic_alef:
        text = text.translate(_ARABIC_ALEF_TABLE)
    return text


_BOUNDARY_DELETE: Final = str.maketrans(dict.fromkeys(BOUNDARY_CONTROLS))

#: Valid values for ``Protocol.zwnj``.
ZWNJ_POLICIES: Final[frozenset[str]] = frozenset({"space", "delete", "keep"})


def strip_controls(text: str, *, zwnj: str = "space") -> str:
    """Handle zero-width, bidi, and always-removed characters.

    Noise controls and tatweel are always deleted. ZWNJ U+200C is a real choice,
    because it marks an Urdu compound boundary, so the caller makes it:

    ``space``
        Becomes a space, then the space-repair lexicon decides whether the
        compound is written joined or split. What ``eval`` uses.

    U+200B ZERO WIDTH SPACE is not covered by this policy. It is whitespace by
    name and by function, so it always becomes a space.
    ``delete``
        Vanishes, which picks the run-together spelling.
    ``keep``
        Left in place. What ``display`` uses, because a ZWNJ the author typed is
        part of how they wrote the word.

    Args:
        text: Input text.
        zwnj: One of :data:`ZWNJ_POLICIES`.

    Returns:
        Text with controls handled.

    Raises:
        ValueError: On an unknown policy.
    """
    out = text.translate(_DELETE_CONTROLS).translate(_ZWSP_TO_SPACE)
    if zwnj == "space":
        out = out.translate(_BOUNDARY_TO_SPACE)
    elif zwnj == "delete":
        out = out.translate(_BOUNDARY_DELETE)
    elif zwnj != "keep":
        raise ValueError(
            f"unknown zwnj policy {zwnj!r}, expected one of {sorted(ZWNJ_POLICIES)}"
        )
    return out.translate(_DELETE_ALWAYS)


def strip_diacritics(text: str) -> str:
    """Remove harakat, superscript alef, and Quranic marks.

    Hamza above and hamza below survive: they are carriers, not vowel marks.
    """
    return text.translate(_DELETE_DIACRITICS)


def normalize_chars(
    text: str,
    *,
    remove_diacritics: bool,
    fold_arabic_alef: bool = True,
    zwnj: str = "space",
) -> str:
    """Run the full character pipeline in the fixed order.

    Args:
        text: Raw input.
        remove_diacritics: True for ``eval``, False for ``display``.
        fold_arabic_alef: See :func:`unify`.
        zwnj: See :func:`strip_controls`.

    Returns:
        Character-normalized text. Whitespace and punctuation are untouched here.
    """
    text = unicodedata.normalize("NFC", text)
    text = fold_presentation_forms(text)
    text = compose_hamza(text)
    text = unify(text, fold_arabic_alef=fold_arabic_alef)
    text = strip_controls(text, zwnj=zwnj)
    if remove_diacritics:
        text = strip_diacritics(text)
    # Settle. Deleting a control or a vowel mark can leave a base letter adjacent
    # to a hamza that was previously separated, and NFC itself reorders combining
    # marks and can compose a pair that unify() would have folded. Doing one
    # extra pass is not enough: a final NFC after the last unify can still
    # manufacture أ or ۀ with nothing left to fold it, which
    # broke idempotence on presentation-form input. So run to a fixed point.
    #
    # Bounded, because a rule set with a cycle in it should fail loudly rather
    # than spin. Two passes suffice for every input found so far.
    for _ in range(4):
        settled = unicodedata.normalize("NFC", text)
        settled = compose_hamza(settled)
        settled = unify(settled, fold_arabic_alef=fold_arabic_alef)
        settled = unicodedata.normalize("NFC", settled)
        if settled == text:
            return settled
        text = settled
    raise AssertionError(
        f"character normalization did not settle on {text!r}; the rule tables "
        "probably contain a cycle"
    )
