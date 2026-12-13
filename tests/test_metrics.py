"""Error rate tests, including agreement with jiwer.

The parity test is the point of this file. We do not depend on jiwer, so we owe
the reader evidence that not depending on it costs nothing.
"""

import pytest

from urdunorm import cer, score, wer
from urdunorm.metrics import ErrorRate, _align

from . import corpus

# --------------------------------------------------------------------------------
# The headline: the protocol travels with the number
# --------------------------------------------------------------------------------


def test_the_same_pair_scores_differently_under_each_protocol():
    """One call, and the reason Urdu WER is not a well-defined quantity.

    The speaker said one thing. The model wrote the same thing with the
    ke-liye compound joined, which is how most Urdu text writes it.
    """
    reference = "یہ کتاب بچوں کے لیے ہے"
    hypothesis = "یہ کتاب بچوں کیلئے ہے"
    assert wer(reference, hypothesis, mode="eval") == 0.0
    assert wer(reference, hypothesis, mode="lums-compat") == pytest.approx(1 / 3)
    assert wer(reference, hypothesis, mode=None) == pytest.approx(1 / 3)


def test_result_records_which_protocol_produced_it():
    result = score("ہاں", "ہاں", mode="lums-compat")
    assert result.mode == "lums-compat"
    assert "lums-compat" in str(result)


def test_result_is_usable_as_a_number():
    assert float(score("ا ب", "ا ج")) == pytest.approx(0.5)


def test_mode_none_leaves_text_alone():
    assert score("کیلئے", "کیلئے", mode=None).mode is None
    assert wer("مُحَمَّد", "محمد", mode=None) == 1.0
    assert wer("مُحَمَّد", "محمد", mode="eval") == 0.0


def test_protocol_override_for_ablations():
    from urdunorm import EVAL

    no_repair = EVAL.with_(repair_spaces=False)
    assert wer("کے لیے", "کیلئے", protocol=no_repair) > 0
    assert wer("کے لیے", "کیلئے", mode="eval") == 0.0


def test_spelling_out_72_can_hide_a_word_error():
    """بہتر can mean 'better' (behtar) or 'seventy-two' (bahattar)."""
    from urdunorm import EVAL

    reference = "یہاں بہتر اساتذہ ہیں"
    hypothesis = "یہاں 72 اساتذہ ہیں"
    assert wer(reference, hypothesis) == 0.25
    assert wer(reference, hypothesis, protocol=EVAL.with_(numbers_to_words=True)) == 0.0


# --------------------------------------------------------------------------------
# Counting
# --------------------------------------------------------------------------------


def test_hand_worked_operations():
    result = score("یہ ایک جملہ ہے", "یہ ایک بات ہے", mode=None)
    assert (result.substitutions, result.deletions, result.insertions) == (1, 0, 0)
    assert result.reference_length == 4
    assert result.rate == pytest.approx(0.25)


def test_deletion_and_insertion():
    assert score("ا ب ج", "ا ج", mode=None).deletions == 1
    assert score("ا ج", "ا ب ج", mode=None).insertions == 1


def test_breakdown_sums_to_errors():
    result = score("ا ب ج د ہ", "ا ج ج و ہ ز", mode=None)
    assert result.errors == (
        result.substitutions + result.deletions + result.insertions
    )


def test_known_levenshtein_case():
    assert _align(list("kitten"), list("sitting")) == (2, 0, 1)


def test_corpus_rate_is_pooled_not_averaged():
    """A one-word utterance must not outweigh a long one."""
    references = ["ا", " ".join(["ب"] * 99)]
    hypotheses = ["ز", " ".join(["ب"] * 99)]
    assert wer(references, hypotheses, mode=None) == pytest.approx(1 / 100)


def test_mismatched_lengths_are_rejected():
    with pytest.raises(ValueError, match="must line up"):
        wer(["ا", "ب"], ["ا"], mode=None)


def test_empty_reference_with_output_is_total_error():
    assert wer("", "ا ب", mode=None) == 1.0


def test_both_empty_is_no_error():
    assert wer("", "", mode=None) == 0.0


def test_wer_can_exceed_one():
    assert wer("ا", "ا ا ا ا ا", mode=None) > 1.0


def test_cer_keeps_whitespace():
    """Whether a space belongs inside کے لیے is the measurement."""
    assert cer("اب ج", "ابج", mode=None) > 0


def test_cer_is_lower_than_wer_on_a_near_miss():
    reference = "پاکستان ایک ملک ہے"
    hypothesis = "پاکستان ایک ملک ہیں"
    assert cer(reference, hypothesis, mode=None) < wer(reference, hypothesis, mode=None)


def test_single_string_and_list_agree():
    assert wer("ا ب", "ا ج", mode=None) == wer(["ا ب"], ["ا ج"], mode=None)


def test_utterance_count():
    assert score(["ا", "ب", "ج"], ["ا", "ب", "ج"], mode=None).utterances == 3


def test_error_rate_is_frozen():
    import dataclasses

    with pytest.raises(dataclasses.FrozenInstanceError):
        ErrorRate(0, 0, 0, 0, 0, 0, None, "word").rate = 1  # type: ignore[misc]


# --------------------------------------------------------------------------------
# Parity with jiwer, which we deliberately do not depend on
# --------------------------------------------------------------------------------

# Not importorskip at module scope: that would skip this whole file, including
# the tests that have nothing to do with jiwer.
try:
    import jiwer
except ImportError:  # pragma: no cover - jiwer is deliberately not a dependency
    jiwer = None

requires_jiwer = pytest.mark.skipif(
    jiwer is None, reason="jiwer is not a dependency of urdunorm; parity check only"
)


@requires_jiwer
def test_matches_jiwer_on_the_corpus():
    """Every sentence pair in the corpus, scored both ways."""
    texts = list(corpus.ALL_URDU)
    for reference, hypothesis in zip(texts, texts[1:] + texts[:1]):
        ours = wer(reference, hypothesis, mode=None)
        theirs = jiwer.wer(reference, hypothesis)
        assert ours == pytest.approx(theirs), f"{reference!r} vs {hypothesis!r}"


@requires_jiwer
def test_matches_jiwer_on_normalized_text():
    from urdunorm import normalize

    texts = [normalize(t, "eval") for t in corpus.ALL_URDU]
    for reference, hypothesis in zip(texts, texts[1:] + texts[:1]):
        assert wer(reference, hypothesis, mode=None) == pytest.approx(
            jiwer.wer(reference, hypothesis)
        )


@requires_jiwer
def test_matches_jiwer_on_a_corpus_call():
    texts = list(corpus.ALL_URDU)
    references, hypotheses = texts, texts[1:] + texts[:1]
    assert wer(references, hypotheses, mode=None) == pytest.approx(
        jiwer.wer(references, hypotheses)
    )


@requires_jiwer
def test_total_errors_match_jiwer_exactly():
    """The total is the quantity anyone reports, and it agrees exactly."""
    texts = list(corpus.ALL_URDU)
    references, hypotheses = texts, texts[1:] + texts[:1]
    ours = score(references, hypotheses, mode=None)
    theirs = jiwer.process_words(references, hypotheses)
    assert ours.errors == (theirs.substitutions + theirs.deletions + theirs.insertions)


@requires_jiwer
def test_the_operation_split_may_differ_from_jiwer_and_that_is_expected():
    """Edit distance has more than one optimal alignment; the split is a choice.

    Measured on this corpus, we report 197 substitutions with 25 deletions and 25
    insertions where jiwer reports 193 with 27 and 27. Both total 247, so WER and
    CER agree to the last decimal. The two alignments are equally optimal and
    neither is more correct.

    This is recorded rather than fixed because a breakdown is descriptive, and
    because reporting one that silently depends on a library's traversal order is
    the sort of thing this package exists to avoid. Our tie-break is fixed and
    documented in metrics._align, so ours is at least reproducible.
    """
    texts = list(corpus.ALL_URDU)
    references, hypotheses = texts, texts[1:] + texts[:1]
    ours = score(references, hypotheses, mode=None)
    theirs = jiwer.process_words(references, hypotheses)
    assert ours.errors == (theirs.substitutions + theirs.deletions + theirs.insertions)
    assert ours.deletions == ours.insertions == 25
    assert theirs.deletions == theirs.insertions == 27


@requires_jiwer
def test_cer_matches_jiwer():
    texts = list(corpus.ALL_URDU)
    for reference, hypothesis in zip(texts, texts[1:] + texts[:1]):
        assert cer(reference, hypothesis, mode=None) == pytest.approx(
            jiwer.cer(reference, hypothesis)
        )
