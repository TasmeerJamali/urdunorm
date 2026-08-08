#!/usr/bin/env python3
"""Generate the native-speaker review page from the shipped data files.

The page is a single self-contained HTML file. A reviewer opens it, rules on each
item, and copies out a TSV of their verdicts. No server, no install, no account.

Generated rather than hand-written so it cannot drift from the TSVs it reviews:

    python scripts/build_review_page.py --out docs/review.html
"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urdunorm._data import (
    load_merges,
    load_number_scales,
    load_number_units,
)

CANDIDATES_TSV = (
    Path(__file__).resolve().parent.parent / "docs" / "space-merges-candidates.tsv"
)


def codepoints(text: str) -> str:
    """Render a string as codepoints with Unicode names.

    Urdu has several character pairs that look identical in most fonts and are
    phonemically distinct, so the reviewer needs a way to see which one is which.
    """
    parts = []
    for char in text:
        if char == " ":
            parts.append("U+0020 SPACE")
            continue
        try:
            name = unicodedata.name(char)
        except ValueError:
            name = "?"
        parts.append(f"U+{ord(char):04X} {name}")
    return " · ".join(parts)


def read_candidates() -> list[dict[str, str]]:
    """Parse the parked-candidates TSV, which no library code reads."""
    rows: list[dict[str, str]] = []
    if not CANDIDATES_TSV.is_file():
        return rows
    header_seen = False
    for line in CANDIDATES_TSV.read_text(encoding="utf-8").splitlines():
        stripped = line.rstrip()
        if not stripped or stripped.lstrip().startswith("#"):
            continue
        if not header_seen:
            header_seen = True
            continue
        fields = stripped.split("\t")
        fields += [""] * (5 - len(fields))
        rows.append(
            {
                "variant": fields[0],
                "canonical": fields[1],
                "category": fields[2],
                "confidence": fields[3],
                "why": fields[4],
            }
        )
    return rows


def build_payload() -> dict[str, Any]:
    """Collect every item a reviewer has to rule on."""
    merges = [
        {
            "id": f"merge:{rule.variant}",
            "variant": rule.variant,
            "canonical": rule.canonical,
            "category": rule.category,
            "note": rule.note,
            "variant_cp": codepoints(rule.variant),
            "canonical_cp": codepoints(rule.canonical),
        }
        for rule in load_merges()
    ]
    units = [
        {"id": f"unit:{value}", "value": value, "word": word, "cp": codepoints(word)}
        for value, word in sorted(load_number_units().items())
    ]
    scales = [
        {"id": f"scale:{key}", "key": key, "word": word, "cp": codepoints(word)}
        for key, word in load_number_scales().items()
    ]
    candidates = [
        {
            "id": f"cand:{row['variant']}",
            "variant": row["variant"],
            "canonical": row["canonical"],
            "category": row["category"],
            "confidence": row["confidence"],
            "why": row["why"],
            "variant_cp": codepoints(row["variant"]),
            "canonical_cp": codepoints(row["canonical"]),
        }
        for row in read_candidates()
    ]
    return {
        "merges": merges,
        "units": units,
        "scales": scales,
        "candidates": candidates,
    }


def main() -> int:
    """Write the review page."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--template",
        type=Path,
        default=Path(__file__).resolve().parent / "review_template.html",
    )
    args = parser.parse_args()

    payload = build_payload()
    template = args.template.read_text(encoding="utf-8")
    html = template.replace(
        "/*__DATA__*/null",
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    total = sum(len(v) for v in payload.values())
    print(
        f"wrote {args.out} with {total} items "
        f"({len(payload['merges'])} rules, {len(payload['units'])} numbers, "
        f"{len(payload['scales'])} scales, {len(payload['candidates'])} candidates)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
