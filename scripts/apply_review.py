#!/usr/bin/env python3
"""Read a returned review file and report what it says about the rule files.

Deliberately report-only. It tells you exactly which lines to change and why; it
does not edit the TSVs. Rewriting Urdu data files from a parsed text file, with
no human looking at the diff, is how a review that was meant to improve
correctness silently damages it instead.

    python scripts/apply_review.py urdu-review-answers.txt
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urdunorm._data import load_merges, load_number_scales, load_number_units

DATA_DIR = Path(__file__).resolve().parent.parent / "src" / "urdunorm" / "data"
CANDIDATES = (
    Path(__file__).resolve().parent.parent / "docs" / "space-merges-candidates.tsv"
)


def parse(path: Path) -> dict[str, dict[str, Any]]:
    """Pull the machine-readable block out of a returned answers file.

    Raises:
        SystemExit: If the block is missing or unparseable, with the likely cause.
    """
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("#DATA "):
            try:
                payload = json.loads(line[6:])
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"{path}: the answers block is corrupt: {exc}"
                ) from exc
            if not isinstance(payload, dict):
                raise SystemExit(f"{path}: the answers block is not an object")
            return payload
    raise SystemExit(
        f"{path}: no '#DATA' line. Either this is not a file saved from the "
        "review page, or the end of it was trimmed when it was pasted."
    )


#: Phrases that, in a rejection note, mean the reviewer was endorsing our
#: canonical rather than rejecting the rule.
_AGREEMENT_MARKERS = (
    "right",
    "correct",
    "should be spaced",
    "should be together",
    "space",
    "seperate",
    "separate",
)


def _endorses_canonical(note: str) -> bool:
    """True if a rejection note actually agrees with the rewrite.

    Whitespace is collapsed first. A real note read "SHOULD  BE TOGETHER" with a
    double space, and matching on the raw string missed three of thirteen.
    """
    lowered = " ".join(note.lower().split())
    return any(marker in lowered for marker in _AGREEMENT_MARKERS)


def main() -> int:
    """Summarize a review and list the edits it implies."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("answers", type=Path)
    parser.add_argument("--reviewer", default="", help="name, for the record")
    args = parser.parse_args()

    state = parse(args.answers)
    merges = {f"merge:{r.variant}": r for r in load_merges()}
    units = {f"unit:{v}": (v, w) for v, w in load_number_units().items()}
    scales = {f"scale:{k}": (k, w) for k, w in load_number_scales().items()}

    verdicts = Counter(
        entry.get("verdict") for entry in state.values() if entry.get("verdict")
    )
    total = len(merges) + len(units) + len(scales)
    print(f"reviewer: {args.reviewer or 'not given'}")
    print(f"answers:  {args.answers}")
    print(f"verdicts: {dict(verdicts)}")
    print()

    remove: list[str] = []
    check: list[str] = []
    suspect: list[str] = []
    fixes: list[str] = []
    promote: list[str] = []

    for key, entry in state.items():
        verdict = entry.get("verdict")
        note = (entry.get("note") or "").strip()
        reason = entry.get("reason") or ""
        tail = f"   [{note}]" if note else ""

        # A "No" whose note endorses our canonical almost certainly means the
        # reviewer judged the left-hand spelling, not the rule. One reviewer did
        # this on 13 of 13 rejections. Flag it rather than delete a good rule.
        if verdict == "wrong" and not reason and _endorses_canonical(note):
            suspect.append(
                f"  {key.split(':', 1)[1]}: 'No' but note reads as agreement{tail}"
            )
            continue
        correction = note or "NO CORRECTION GIVEN, ask"
        if key in merges:
            rule = merges[key]
            label = f"{rule.variant} -> {rule.canonical}"
            if verdict == "wrong":
                remove.append(f"  delete from space_merges.tsv:  {label}{tail}")
            elif verdict == "unsure":
                check.append(f"  move to the candidates file:  {label}{tail}")
        elif key in units:
            value, word = units[key]
            if verdict == "wrong":
                fixes.append(f"  numbers_units.tsv {value}: {word} -> {correction}")
            elif verdict == "unsure":
                check.append(f"  numbers_units.tsv {value} = {word} unsure{tail}")
        elif key in scales:
            name, word = scales[key]
            if verdict == "wrong":
                fixes.append(f"  numbers_scales.tsv {name}: {word} -> {correction}")
            elif verdict == "unsure":
                check.append(f"  numbers_scales.tsv {name} = {word} unsure{tail}")
        elif key.startswith("cand:"):
            variant = key.split(":", 1)[1]
            if verdict == "keep":
                promote.append(f"  promote to space_merges.tsv:  {variant}{tail}")
            elif verdict == "wrong":
                remove.append(f"  drop candidate entirely:  {variant}{tail}")

    for title, rows in (
        ("AMBIGUOUS, ASK AGAIN BEFORE ACTING", suspect),
        ("REMOVE", remove),
        ("CORRECT", fixes),
        ("PROMOTE", promote),
        ("NEEDS A SECOND OPINION", check),
    ):
        print(f"{title} ({len(rows)})")
        for row in rows or ["  none"]:
            print(row)
        print()

    reviewed = sum(1 for e in state.values() if e.get("verdict"))
    shipped_reviewed = sum(
        1
        for key, entry in state.items()
        if entry.get("verdict") and (key in merges or key in units or key in scales)
    )
    print(
        f"{reviewed} items answered, {shipped_reviewed} of {total} "
        "shipped rules covered"
    )
    if shipped_reviewed < total:
        print(
            f"{total - shipped_reviewed} shipped rules are still unreviewed. "
            "numbers_to_words stays off until the number tables are complete."
        )
    print()
    print(f"Nothing was edited. Apply these by hand in {DATA_DIR} and {CANDIDATES}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
