"""Space repair and tokenization for Urdu.

Word error rate counts whitespace-separated tokens, so a missing or extra space
inside a fixed phrase costs two errors even when the speaker and the model agree.
Urdu text has a lot of these. This module folds the known variants onto one
spelling using the reviewable lexicon in ``data/space_merges.tsv``.

Matching is on whole tokens, never on substrings. Substring replacement is the
obvious implementation and it is wrong: the rule ``اسکا`` to ``اس کا``
would rewrite ``اسکاٹ لینڈ`` into ``اس کاٹ لینڈ``.
"""

from __future__ import annotations

import re
from typing import Final, Optional

from ._data import MergeRule, load_merges

#: Urdu punctuation plus the ASCII punctuation that turns up in mixed text.
#: Replaced by a space, not deleted, so ``لاہور،کراچی`` becomes two tokens
#: instead of one.
PUNCTUATION: Final[frozenset[str]] = frozenset(
    "۔"  # Urdu full stop
    "،"  # Urdu comma
    "؛"  # Urdu semicolon
    "؟"  # Urdu question mark
    "٪"  # Arabic percent
    "؍"  # Arabic date separator
    "٭"  # Arabic five pointed star
    "۩۞"  # ornaments
    "؎؏"  # poetic and misra signs
    "«»‹›“”‘’„‟"  # quotation marks of every persuasion
    "()[]{}⟨⟩"  # brackets
    '!"#$%&*+,./:;<=>?@\\^_`|~'  # ASCII punctuation, minus the apostrophe
    "…‥"  # ellipses
    "–—―‐‑‒-"  # dashes and hyphens
    "•·‧∙"  # bullets
    "§¶†‡"
)

#: Apostrophe-like characters are deleted rather than turned into a space, so
#: ``don't`` becomes ``dont`` instead of ``don t``. Both reference and
#: hypothesis go through the same rule, so the choice cancels out; splitting the
#: token would not, because a model that writes ``dont`` would then be charged
#: for it.
APOSTROPHES: Final[frozenset[str]] = frozenset("'ʼʻ‘’`´")

_PUNCT_TO_SPACE: Final = str.maketrans(dict.fromkeys(PUNCTUATION - APOSTROPHES, " "))
_APOSTROPHE_DELETE: Final = str.maketrans(dict.fromkeys(APOSTROPHES))

#: The punctuation class from the WER We Stand scorer, literally ``r'[،.!\'"]'``.
#:
#: Five characters, and it does **not** include ``۔`` U+06D4. So the mark that
#: actually ends an Urdu sentence survives their "remove punctuation" step.
#: Reproduced rather than corrected, because their published numbers came from
#: this and not from a fixed version. Their code deletes these rather than
#: replacing them with a space.
LUMS_PUNCTUATION: Final[frozenset[str]] = frozenset("،.!'\"")

_LUMS_PUNCT_DELETE: Final = str.maketrans(dict.fromkeys(LUMS_PUNCTUATION))

#: Valid values for ``Protocol.punctuation_set``.
PUNCTUATION_SETS: Final[frozenset[str]] = frozenset({"full", "lums"})

_WHITESPACE_RE: Final = re.compile(r"\s+")

#: Latin letters, for deciding whether a token is code-switched English.
_LATIN_RE: Final = re.compile(r"[A-Za-zÀ-ɏ]")

#: Blocks that hold Arabic-script characters. Built from integer ranges rather
#: than written as a literal character class, so the definition is auditable in
#: any editor and cannot be corrupted by a copy-paste that eats a codepoint.
ARABIC_SCRIPT_RANGES: Final[tuple[tuple[int, int], ...]] = (
    (0x0600, 0x06FF),  # Arabic
    (0x0750, 0x077F),  # Arabic Supplement
    (0x0870, 0x089F),  # Arabic Extended-B
    (0x08A0, 0x08FF),  # Arabic Extended-A
    (0xFB50, 0xFDFF),  # Arabic Presentation Forms-A
    (0xFE70, 0xFEFF),  # Arabic Presentation Forms-B
)

_URDU_RE: Final = re.compile(
    "[" + "".join(f"{chr(lo)}-{chr(hi)}" for lo, hi in ARABIC_SCRIPT_RANGES) + "]"
)


def collapse_whitespace(text: str) -> str:
    r"""Collapse every whitespace run to a single space and strip the ends.

    Non-breaking spaces, ideographic spaces, and newlines all count as
    whitespace here, which is what ``\\s`` gives us under ``re.UNICODE``.
    """
    return _WHITESPACE_RE.sub(" ", text).strip()


def strip_punctuation(text: str, *, punctuation_set: str = "full") -> str:
    """Remove punctuation.

    Args:
        text: Input text.
        punctuation_set: ``"full"`` replaces the Urdu and ASCII punctuation in
            :data:`PUNCTUATION` with a space and deletes apostrophes.
            ``"lums"`` deletes the five characters in
            :data:`LUMS_PUNCTUATION` and nothing else, reproducing the
            WER We Stand scorer.

    Returns:
        Text with punctuation removed. Whitespace is not collapsed here; call
        :func:`collapse_whitespace` after.

    Raises:
        ValueError: On an unknown punctuation set.
    """
    if punctuation_set == "full":
        return text.translate(_APOSTROPHE_DELETE).translate(_PUNCT_TO_SPACE)
    if punctuation_set == "lums":
        return text.translate(_LUMS_PUNCT_DELETE)
    raise ValueError(
        f"unknown punctuation_set {punctuation_set!r}, expected one of "
        f"{sorted(PUNCTUATION_SETS)}"
    )


def tokenize(text: str) -> list[str]:
    """Split on whitespace. This is the tokenization WER is computed over."""
    return text.split()


def is_latin_token(token: str) -> bool:
    """Return True if the token is written in Latin script.

    Used for the code-switching rules: Latin tokens are lowercased and kept in
    Latin, never transliterated.
    """
    return bool(_LATIN_RE.search(token)) and not _URDU_RE.search(token)


def lowercase_latin(text: str) -> str:
    """Lowercase only the Latin-script characters, leaving Urdu untouched.

    ``str.lower`` is already a no-op on Urdu, but doing this per token keeps the
    intent explicit and survives someone adding a script that does have case.
    """
    return " ".join(
        token.lower() if is_latin_token(token) else token for token in text.split()
    )


class SpaceRepairer:
    """Applies the merge lexicon to token sequences.

    Built once from ``data/space_merges.tsv`` and then reused. Construction
    validates the lexicon, so a malformed file fails at load rather than
    silently mid-corpus.

    Attributes:
        rules: The loaded lexicon, longest variant first.
    """

    def __init__(self, rules: Optional[tuple[MergeRule, ...]] = None) -> None:
        """Build the matcher.

        Args:
            rules: Override the shipped lexicon. Intended for tests and for
                callers with a domain-specific list.
        """
        self.rules: Final = rules if rules is not None else load_merges()
        self._by_ngram: dict[tuple[str, ...], tuple[str, ...]] = {}
        self._categories: dict[tuple[str, ...], str] = {}
        source: dict[tuple[str, ...], str] = {}
        for rule in self.rules:
            key = tuple(rule.variant.split())
            if not key:
                continue
            # Rules are keyed by their token tuple, so two variants that differ
            # only in internal whitespace collapse to the same key and the later
            # one silently replaces the earlier. The loader's duplicate check
            # compares raw strings and cannot see it. A lexicon that loses a rule
            # without saying so is exactly the silent-wrong-number failure this
            # package exists to prevent, so refuse to build.
            if key in source and source[key] != rule.variant:
                raise ValueError(
                    f"lexicon rules {rule.variant!r} and {source[key]!r} differ "
                    "only in whitespace, so one would silently shadow the other "
                    "once tokenized"
                )
            source[key] = rule.variant
            self._by_ngram[key] = tuple(rule.canonical.split())
            self._categories[key] = rule.category
        self._max_len: Final = max((len(k) for k in self._by_ngram), default=0)
        #: Single-token variants, checked first because they are the common case.
        self._unigrams: Final = {
            k[0]: v for k, v in self._by_ngram.items() if len(k) == 1
        }

    def repair_tokens(self, tokens: list[str]) -> list[str]:
        """Fold every lexicon match in ``tokens`` onto its canonical spelling.

        Longest match wins, and matching restarts after the replacement rather
        than inside it, so a canonical form is never re-examined and rules cannot
        chain into each other.

        Args:
            tokens: Whitespace tokens.

        Returns:
            A new token list.
        """
        if not self._by_ngram:
            return list(tokens)
        out: list[str] = []
        i = 0
        n = len(tokens)
        while i < n:
            matched = False
            # Try the longest window that could match, shrinking to 2. Windows of
            # length 1 are handled by the unigram dict below.
            upper = min(self._max_len, n - i)
            for width in range(upper, 1, -1):
                window = tuple(tokens[i : i + width])
                replacement = self._by_ngram.get(window)
                if replacement is not None:
                    out.extend(replacement)
                    i += width
                    matched = True
                    break
            if matched:
                continue
            replacement = self._unigrams.get(tokens[i])
            if replacement is not None:
                out.extend(replacement)
            else:
                out.append(tokens[i])
            i += 1
        return out

    def repair(self, text: str) -> str:
        """Apply :meth:`repair_tokens` to whitespace-tokenized ``text``."""
        return " ".join(self.repair_tokens(text.split()))

    def explain(self, text: str) -> list[tuple[str, str, str]]:
        """Return the rules that fire on ``text``.

        Args:
            text: Input text.

        Returns:
            A list of ``(variant, canonical, category)`` for each match, in the
            order they occur. Used by the comparison report to count which
            category of repair accounts for how much of the WER delta.
        """
        fired: list[tuple[str, str, str]] = []
        tokens = text.split()
        i = 0
        n = len(tokens)
        while i < n:
            hit: tuple[str, ...] | None = None
            upper = min(self._max_len, n - i)
            for width in range(upper, 0, -1):
                window = tuple(tokens[i : i + width])
                if window in self._by_ngram:
                    hit = window
                    break
            if hit is None:
                i += 1
                continue
            fired.append(
                (
                    " ".join(hit),
                    " ".join(self._by_ngram[hit]),
                    self._categories[hit],
                )
            )
            i += len(hit)
        return fired


_DEFAULT_REPAIRER: SpaceRepairer | None = None


def default_repairer() -> SpaceRepairer:
    """Return the process-wide repairer built from the shipped lexicon."""
    global _DEFAULT_REPAIRER
    if _DEFAULT_REPAIRER is None:
        _DEFAULT_REPAIRER = SpaceRepairer()
    return _DEFAULT_REPAIRER


def repair_spaces(text: str) -> str:
    """Apply the shipped space-repair lexicon to ``text``."""
    return default_repairer().repair(text)
