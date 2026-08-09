"""Protocol and mode tests."""

import dataclasses

import pytest

from urdunorm import (
    DISPLAY,
    EVAL,
    LUMS_COMPAT,
    MODES,
    apply_protocol,
    get_protocol,
    normalize,
)


def test_three_modes_exist_and_resolve():
    assert set(MODES) == {"eval", "display", "lums-compat"}
    for mode in MODES:
        assert get_protocol(mode).name == mode


def test_protocols_are_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        EVAL.remove_diacritics = False  # type: ignore[misc]


def test_eval_settings_match_the_documented_table():
    assert EVAL.remove_diacritics
    assert EVAL.remove_punctuation
    assert EVAL.unify_digits
    assert EVAL.repair_spaces
    assert EVAL.lowercase_latin
    assert not EVAL.numbers_to_words, (
        "numbers_to_words must stay off until the number tables are reviewed"
    )


def test_display_is_conservative():
    assert not DISPLAY.remove_diacritics
    assert not DISPLAY.remove_punctuation
    assert not DISPLAY.repair_spaces
    assert not DISPLAY.lowercase_latin
    # Character unification is not optional and has no flag; display still
    # fixes keyboard variants.
    from urdunorm import normalize

    assert normalize("كتاب", "display") == "کتاب"


def test_lums_compat_differs_from_eval_in_a_stated_way():
    """The gap between the two protocols is a reported result, not a bug.

    If someone quietly aligns lums-compat with eval to make the columns agree,
    this test says why that is wrong.
    """
    differences = {
        field.name
        for field in dataclasses.fields(EVAL)
        if getattr(EVAL, field.name) != getattr(LUMS_COMPAT, field.name)
    }
    assert differences == {"name", "repair_spaces", "punctuation_set"}, (
        "lums-compat drifted from its documented definition; update "
        ".claude/lums-normalization-notes.md deliberately or revert"
    )
    # Both differences are findings about their released scorer, not defaults.
    assert LUMS_COMPAT.punctuation_set == "lums"
    assert not LUMS_COMPAT.repair_spaces


def test_lums_compat_keeps_the_urdu_full_stop():
    """Their punctuation class is five characters and ۔ is not one of them.

    So the mark that actually ends an Urdu sentence survives their "remove
    punctuation" step, and every sentence-final word carries it into the token.
    """
    assert normalize("یہ ایک جملہ ہے۔", "lums-compat").endswith("ہے۔")
    assert normalize("یہ ایک جملہ ہے۔", "eval").endswith("ہے")


def test_lums_compat_removes_the_five_characters_it_does_remove():
    for mark in ["،", ".", "!", "'", '"']:
        assert mark not in normalize(f"لاہور{mark} کراچی", "lums-compat")


def test_lums_compat_keeps_the_question_mark_too():
    """؟ U+061F is also outside their class."""
    assert "؟" in normalize("کیا؟", "lums-compat")
    assert "؟" not in normalize("کیا؟", "eval")


def test_with_rejects_unknown_fields():
    with pytest.raises(TypeError, match="unknown protocol fields"):
        EVAL.with_(remove_diacritcs=False)  # deliberate typo


def test_with_records_the_deviation_in_the_name():
    ablation = EVAL.with_(repair_spaces=False)
    assert ablation.name != "eval"
    assert "repair_spaces=False" in ablation.name
    assert not ablation.repair_spaces
    assert EVAL.repair_spaces, "the original must not be mutated"


def test_with_accepts_an_explicit_name():
    named = EVAL.with_(repair_spaces=False, name="eval-no-repair")
    assert named.name == "eval-no-repair"


def test_ablation_shows_the_space_repair_contribution():
    text = "یہ کتاب بچوں کیلئے ہے۔"
    with_repair = apply_protocol(text, EVAL)
    without = apply_protocol(text, EVAL.with_(repair_spaces=False))
    assert with_repair != without
    assert with_repair == "یہ کتاب بچوں کے لیے ہے"
    assert without == "یہ کتاب بچوں کیلئے ہے"


def test_lums_compat_leaves_the_joined_spelling_alone():
    """This is the whole point of the second column."""
    assert normalize("کیلئے", "lums-compat") == "کیلئے"
    assert normalize("کیلئے", "eval") == "کے لیے"


def test_step_order_punctuation_before_space_repair():
    """کیلئے، should still be repaired once the comma is gone."""
    assert normalize("کیلئے،", "eval") == "کے لیے"


def test_step_order_digits_after_space_repair():
    assert normalize("۲۵ فیصد کیلئے", "eval") == "25 فیصد کے لیے"


def test_empty_input_returns_empty():
    for mode in MODES:
        assert normalize("", mode) == ""


def test_unknown_mode_message_names_the_valid_modes():
    with pytest.raises(ValueError) as excinfo:
        get_protocol("Eval")
    message = str(excinfo.value)
    assert "unknown mode" in message
    for mode in MODES:
        assert mode in message


def test_numbers_to_words_is_opt_in_only():
    protocol = EVAL.with_(numbers_to_words=True)
    assert normalize("25 فیصد", "eval") == "25 فیصد"
    assert apply_protocol("25 فیصد", protocol) != "25 فیصد"


def test_protocol_is_json_serializable():
    """The resolved protocol is written into every results file."""
    import json

    payload = json.dumps(dataclasses.asdict(EVAL), ensure_ascii=False)
    assert json.loads(payload)["name"] == "eval"


# --------------------------------------------------------------------------------
# 0.1.1: None is an error, and ZWNJ is a stated protocol choice
# --------------------------------------------------------------------------------


def test_none_raises_rather_than_scoring_as_a_total_miss():
    """Guards against a missing manifest field looking like a bad model.

    normalize(None) used to return "", so wer(refs, [None]) reported a clean 1.0.
    That reads as "the model got this utterance entirely wrong" when the truth is
    "a row of your data is missing", and the two call for opposite responses.
    """
    from urdunorm import wer

    with pytest.raises(TypeError, match="got None"):
        normalize(None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="not str"):
        wer(["ہاں"], [None])  # type: ignore[list-item]
    with pytest.raises(TypeError, match="expects str"):
        normalize(42)  # type: ignore[arg-type]


def test_empty_string_stays_valid():
    """A model legitimately emits nothing; that is data, not an error."""
    for mode in MODES:
        assert normalize("", mode) == ""
    from urdunorm import wer

    assert wer(["ہاں"], [""]) == 1.0


def test_zwnj_is_a_protocol_field_not_a_hidden_rule():
    """Guards against the ZWNJ choice being invisible in a reported protocol.

    U+200C sits where an Urdu compound boundary falls, so what happens to it
    changes the token count and therefore the WER denominator. A choice that
    moves the denominator has to appear in --show-protocol.
    """
    import dataclasses

    assert "zwnj" in dataclasses.asdict(EVAL)
    assert EVAL.zwnj == "space"
    assert DISPLAY.zwnj == "keep"


def test_each_zwnj_policy_does_what_it_says():
    joined = "خوش‌حال"
    assert apply_protocol(joined, EVAL) == "خوش حال"
    assert apply_protocol(joined, EVAL.with_(zwnj="delete")) == "خوشحال"
    assert apply_protocol(joined, DISPLAY) == joined


def test_an_unknown_zwnj_policy_is_rejected():
    with pytest.raises(ValueError, match="unknown zwnj policy"):
        apply_protocol("ہاں", EVAL.with_(zwnj="ignore"))


def test_zero_width_space_is_whitespace_in_every_mode():
    """ZWSP is not ZWNJ. Its name is not an accident.

    Grouping the two meant display kept a ZWSP, so a line containing only one did
    not normalize to the empty string.
    """
    for mode in MODES:
        assert normalize("​", mode) == ""
        assert normalize("خوش​حال", mode) == "خوش حال"
