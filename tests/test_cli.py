"""CLI tests. The plan's contract is stdin to stdout under --mode."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from urdunorm.cli import main


def run_cli(args: list[str], stdin: str = "") -> subprocess.CompletedProcess[str]:
    """Invoke the CLI in a subprocess, the way a user would."""
    return subprocess.run(
        [sys.executable, "-m", "urdunorm.cli", *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


def test_stdin_to_stdout_is_the_documented_contract():
    result = run_cli(["--mode", "eval"], stdin="کیلئے\n")
    assert result.returncode == 0
    assert result.stdout == "کے لیے\n"


def test_mode_is_honoured():
    assert run_cli(["--mode", "lums-compat"], stdin="کیلئے\n").stdout == "کیلئے\n"
    assert run_cli(["--mode", "display"], stdin="مُحَمَّد\n").stdout == "مُحَمَّد\n"


def test_multiple_lines_map_one_to_one():
    result = run_cli(["--mode", "eval"], stdin="کیلئے\nاسکا\nبھائی\n")
    assert result.stdout.splitlines() == ["کے لیے", "اس کا", "بھائی"]


def test_blank_lines_are_preserved_in_plain_text_mode():
    """Line count must be stable: a manifest is paired with an audio list."""
    result = run_cli(["--mode", "eval"], stdin="ا\n\nب\n")
    assert result.stdout.splitlines() == ["ا", "", "ب"]


def test_invalid_mode_is_rejected_by_argparse():
    result = run_cli(["--mode", "evla"], stdin="ا\n")
    assert result.returncode != 0
    assert "invalid choice" in result.stderr


def test_files_instead_of_streams(tmp_path):
    src = tmp_path / "in.txt"
    dst = tmp_path / "out.txt"
    src.write_text("کیلئے\nاسکا\n", encoding="utf-8")
    assert main(["--input", str(src), "--output", str(dst)]) == 0
    assert dst.read_text(encoding="utf-8").splitlines() == ["کے لیے", "اس کا"]


def test_jsonl_field_normalizes_only_that_field(tmp_path):
    record = {"audio": "kathbath/ur_1.flac", "text": "کیلئے", "duration": 4.2}
    src = tmp_path / "in.jsonl"
    src.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
    dst = tmp_path / "out.jsonl"
    assert (
        main(["--input", str(src), "--output", str(dst), "--jsonl-field", "text"]) == 0
    )
    out = json.loads(dst.read_text(encoding="utf-8"))
    assert out["text"] == "کے لیے"
    assert out["audio"] == "kathbath/ur_1.flac"
    assert out["duration"] == 4.2


def test_jsonl_output_is_not_ascii_escaped(tmp_path):
    src = tmp_path / "in.jsonl"
    src.write_text('{"text": "کیلئے"}\n', encoding="utf-8")
    dst = tmp_path / "out.jsonl"
    main(["--input", str(src), "--output", str(dst), "--jsonl-field", "text"])
    raw = dst.read_text(encoding="utf-8")
    assert "\\u" not in raw


def test_jsonl_missing_field_fails_loudly(tmp_path):
    src = tmp_path / "in.jsonl"
    src.write_text('{"transcript": "کیلئے"}\n', encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        main(["--input", str(src), "--jsonl-field", "text"])
    assert "missing" in str(excinfo.value)
    assert "transcript" in str(excinfo.value)


def test_jsonl_malformed_line_reports_the_line_number(tmp_path):
    src = tmp_path / "in.jsonl"
    src.write_text('{"text": "ا"}\nnot json\n', encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        main(["--input", str(src), "--jsonl-field", "text"])
    assert "line 2" in str(excinfo.value)


def test_jsonl_non_string_field_fails_loudly(tmp_path):
    src = tmp_path / "in.jsonl"
    src.write_text('{"text": 42}\n', encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        main(["--input", str(src), "--jsonl-field", "text"])
    assert "expected a string" in str(excinfo.value)


def test_show_protocol_emits_json():
    result = run_cli(["--show-protocol", "--mode", "eval"])
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["name"] == "eval"
    assert payload["repair_spaces"] is True


def test_no_space_repair_flag_is_reflected_in_the_reported_protocol():
    result = run_cli(["--show-protocol", "--mode", "eval", "--no-space-repair"])
    payload = json.loads(result.stdout)
    assert payload["repair_spaces"] is False
    assert payload["name"] != "eval", "an ablation must not report itself as eval"


def test_no_space_repair_changes_output():
    assert run_cli(["--no-space-repair"], stdin="کیلئے\n").stdout == "کیلئے\n"


def test_numbers_to_words_flag():
    result = run_cli(["--numbers-to-words"], stdin="25\n")
    assert result.returncode == 0
    assert result.stdout.strip() != "25"


def test_explain_writes_rules_to_stderr():
    result = run_cli(["--explain"], stdin="اسکا گھر کیلئے\n")
    assert result.returncode == 0
    assert "اسکا" in result.stderr
    assert "کیلئے" in result.stderr
    assert "rules fired" in result.stderr


def test_version_flag():
    result = run_cli(["--version"])
    assert result.returncode == 0
    assert "urdunorm" in result.stdout
