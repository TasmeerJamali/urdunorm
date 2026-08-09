"""Error rates that carry the protocol with them.

Why this is in the normalizer package rather than left to the caller.

The premise of this project is that Urdu WER is ill-defined because papers do not
state how they normalize. Shipping only ``normalize()`` fixes half of that: every
user still picks their own tokenizer and their own edit-distance library, and two
people using urdunorm can still report different numbers for the same
transcripts. Tokenization is part of the protocol, so it belongs with the
protocol.

So ``wer(reference, hypothesis)`` normalizes both sides under a named mode and
scores them, in one call, with the mode recorded in the result.

Why not jiwer. Three reasons, none of them about jiwer's quality:

* It would be the only runtime dependency of a package whose zero-dependency
  promise is a feature. Thirty lines of Levenshtein is not worth that.
* Its default transform is ``Compose([RemoveMultipleSpaces(), Strip(),
  ReduceToListOfListOfWords()])``, which is itself an unstated normalization
  choice. Inheriting someone else's default is the exact habit this package
  exists to end.
* Those defaults have changed across versions, so a number would depend on a
  version nobody pins.

``tests/test_metrics.py`` asserts this module agrees with jiwer, and is skipped
when jiwer is not installed. The agreement is exact on every rate: WER, CER, and
total edit distance. It is checked at corpus scale too, by reproducing the
WER We Stand table with this code and with jiwer and getting identical numbers to
every printed decimal.

The substitution, deletion, and insertion split is not expected to match jiwer,
and does not. Edit distance admits several equally optimal alignments, so the
split is a tie-breaking choice rather than a fact; the totals are identical
either way. Ours is fixed and documented in :func:`_align`, which makes it
reproducible, which is all a breakdown can honestly claim.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Optional, Union

from .modes import Protocol, apply_protocol, get_protocol

TextOrTexts = Union[str, Sequence[str]]


@dataclass(frozen=True)
class ErrorRate:
    """A scored comparison, with the protocol that produced it.

    Attributes:
        rate: Errors divided by reference length. This is the number.
        substitutions: Reference token replaced by a different one.
        deletions: Reference token missing from the hypothesis.
        insertions: Hypothesis token absent from the reference.
        reference_length: The denominator, in tokens or characters.
        utterances: How many pairs were scored.
        mode: The normalization mode applied, or ``None`` if the caller
            normalized beforehand.
        unit: ``"word"`` or ``"char"``.
    """

    rate: float
    substitutions: int
    deletions: int
    insertions: int
    reference_length: int
    utterances: int
    mode: Optional[str]
    unit: str

    @property
    def errors(self) -> int:
        """Total edit operations."""
        return self.substitutions + self.deletions + self.insertions

    def __float__(self) -> float:
        """Allow the result to be used directly as a number."""
        return self.rate

    def __str__(self) -> str:
        """Format as a percentage naming its protocol, for a report line."""
        unit_name = "WER" if self.unit == "word" else "CER"
        return f"{unit_name} {self.rate * 100:.2f}% [{self.mode or 'pre-normalized'}]"


def _align(reference: Sequence[str], hypothesis: Sequence[str]) -> tuple[int, int, int]:
    """Levenshtein with unit costs, returning (substitutions, deletions, insertions).

    Two rows rather than a full matrix, so memory is linear in the hypothesis.
    The three operation counts ride along beside the distance, which is what
    lets us report the breakdown without storing a backtrace.
    """
    ref_len, hyp_len = len(reference), len(hypothesis)
    if ref_len == 0:
        return (0, 0, hyp_len)
    if hyp_len == 0:
        return (0, ref_len, 0)

    previous: list[tuple[int, int, int, int]] = [
        (j, 0, 0, j) for j in range(hyp_len + 1)
    ]
    for i in range(1, ref_len + 1):
        current: list[tuple[int, int, int, int]] = [(i, 0, i, 0)]
        for j in range(1, hyp_len + 1):
            if reference[i - 1] == hypothesis[j - 1]:
                current.append(previous[j - 1])
                continue
            sub_d, sub_s, sub_del, sub_ins = previous[j - 1]
            del_d, del_s, del_del, del_ins = previous[j]
            ins_d, ins_s, ins_del, ins_ins = current[j - 1]
            best = min(sub_d, del_d, ins_d) + 1
            # Fixed tie-break order: substitution, deletion, insertion. Any order
            # gives the same total; fixing one keeps the breakdown reproducible.
            if sub_d <= del_d and sub_d <= ins_d:
                current.append((best, sub_s + 1, sub_del, sub_ins))
            elif del_d <= ins_d:
                current.append((best, del_s, del_del + 1, del_ins))
            else:
                current.append((best, ins_s, ins_del, ins_ins + 1))
        previous = current

    _, subs, dels, ins = previous[hyp_len]
    return (subs, dels, ins)


def _as_list(value: TextOrTexts) -> list[str]:
    return [value] if isinstance(value, str) else list(value)


def _score(
    reference: TextOrTexts,
    hypothesis: TextOrTexts,
    *,
    mode: Optional[str],
    unit: str,
    protocol: Optional[Protocol] = None,
) -> ErrorRate:
    references = _as_list(reference)
    hypotheses = _as_list(hypothesis)
    if len(references) != len(hypotheses):
        raise ValueError(
            f"{len(references)} references but {len(hypotheses)} hypotheses. "
            "They must line up one to one."
        )

    resolved = protocol
    if resolved is None and mode:
        resolved = get_protocol(mode)
    name = resolved.name if resolved is not None else None

    for label, values in (("reference", references), ("hypothesis", hypotheses)):
        for index, value in enumerate(values):
            if not isinstance(value, str):
                raise TypeError(
                    f"{label} at index {index} is {type(value).__name__}, not str. "
                    "A missing row scored as a total miss looks like a bad model "
                    "rather than bad data."
                )

    subs = dels = ins = length = 0
    for raw_ref, raw_hyp in zip(references, hypotheses):
        ref_text = apply_protocol(raw_ref, resolved) if resolved else raw_ref
        hyp_text = apply_protocol(raw_hyp, resolved) if resolved else raw_hyp
        ref_units = ref_text.split() if unit == "word" else list(ref_text)
        hyp_units = hyp_text.split() if unit == "word" else list(hyp_text)
        s, d, i = _align(ref_units, hyp_units)
        subs += s
        dels += d
        ins += i
        length += len(ref_units)

    errors = subs + dels + ins
    # An empty reference set with output is total error, not a division by zero.
    # An empty reference against an empty hypothesis is no error.
    rate = errors / length if length else float(bool(errors))
    return ErrorRate(
        rate=rate,
        substitutions=subs,
        deletions=dels,
        insertions=ins,
        reference_length=length,
        utterances=len(references),
        mode=name,
        unit=unit,
    )


def score(
    reference: TextOrTexts,
    hypothesis: TextOrTexts,
    *,
    mode: Optional[str] = "eval",
    protocol: Optional[Protocol] = None,
) -> ErrorRate:
    """Normalize both sides and return the full word-level breakdown.

    Args:
        reference: One reference string, or a sequence of them.
        hypothesis: One hypothesis string, or a sequence, same length.
        mode: Normalization mode applied to both sides. Pass ``None`` if the
            text is already normalized.
        protocol: A :class:`~urdunorm.modes.Protocol` to use instead of ``mode``,
            for ablations.

    Returns:
        An :class:`ErrorRate` carrying the rate, the operation breakdown, and the
        protocol name.

    Raises:
        ValueError: If the two sides are different lengths.
    """
    return _score(reference, hypothesis, mode=mode, unit="word", protocol=protocol)


def wer(
    reference: TextOrTexts,
    hypothesis: TextOrTexts,
    *,
    mode: Optional[str] = "eval",
    protocol: Optional[Protocol] = None,
) -> float:
    """Word error rate, with normalization applied.

    The rate is pooled over the corpus: total errors divided by total reference
    tokens. It is deliberately not the mean of per-utterance rates, which weights
    a three-word utterance the same as a thirty-word one.

    Args:
        reference: One reference string, or a sequence of them.
        hypothesis: One hypothesis string, or a sequence, same length.
        mode: Normalization mode applied to both sides. ``None`` to skip.
        protocol: A protocol to use instead of ``mode``.

    Returns:
        Errors over reference tokens. 0.05 means 5 percent.
    """
    return score(reference, hypothesis, mode=mode, protocol=protocol).rate


def cer(
    reference: TextOrTexts,
    hypothesis: TextOrTexts,
    *,
    mode: Optional[str] = "eval",
    protocol: Optional[Protocol] = None,
) -> float:
    """Character error rate, with normalization applied.

    Whitespace is kept. In Urdu, whether a space belongs inside
    ``کے لیے`` is contested data rather than formatting, so removing
    spaces before CER would erase the thing being measured.

    Args:
        reference: One reference string, or a sequence of them.
        hypothesis: One hypothesis string, or a sequence, same length.
        mode: Normalization mode applied to both sides. ``None`` to skip.
        protocol: A protocol to use instead of ``mode``.

    Returns:
        Errors over reference characters.
    """
    return _score(reference, hypothesis, mode=mode, unit="char", protocol=protocol).rate
