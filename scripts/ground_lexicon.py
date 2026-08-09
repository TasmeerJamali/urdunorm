#!/usr/bin/env python3
"""Measure every lexicon rule and candidate against a real Urdu corpus.

Answers two questions per rule, on whole tokens only:

1. Is the variant actually written? A rule for a spelling nobody uses is dead
   weight, and dead weight in this file is not free: it is one more thing a
   reviewer has to read.
2. Does the corpus agree with our choice of canonical? If the form we rewrite
   *to* is rarer than the form we rewrite *from*, the direction deserves a
   second look.

Counting is on tokens after character normalization but **before** space repair,
otherwise the rules under test would have already fired. Multi-token variants are
counted as n-grams.

    python scripts/ground_lexicon.py --corpus docs/news-ur.txt

Direction is a protocol decision, not a popularity contest, so a minority
canonical is reported and not auto-corrected. Prescriptive sources beat frequency
where they disagree; the املا نامہ settled the کہ conjunctions
against usage, and Rekhta settles dictionary headwords.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urdunorm import EVAL, apply_protocol
from urdunorm._data import load_merges

CANDIDATES = (
    Path(__file__).resolve().parent.parent / "docs" / "space-merges-candidates.tsv"
)

#: Character normalization without space repair, so a rule cannot count itself.
PROBE = EVAL.with_(repair_spaces=False, name="probe")


def load_corpus(path: Path) -> list[list[str]]:
    """Return the corpus as normalized token lists, one per line."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [apply_protocol(line, PROBE).split() for line in lines if line.strip()]


def ngram_counts(corpus: list[list[str]], widths: set[int]) -> dict[int, Counter[str]]:
    """Count token n-grams for each requested width, in one pass."""
    counts: dict[int, Counter[str]] = {w: Counter() for w in widths}
    for tokens in corpus:
        for width in widths:
            for i in range(len(tokens) - width + 1):
                counts[width][" ".join(tokens[i : i + width])] += 1
    return counts


def read_candidates() -> list[tuple[str, str, str, str]]:
    """Parse the parked candidates file."""
    rows: list[tuple[str, str, str, str]] = []
    if not CANDIDATES.is_file():
        return rows
    header = False
    for raw in CANDIDATES.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if not header:
            header = True
            continue
        fields = line.split("\t") + [""] * 5
        rows.append((fields[0], fields[1], fields[2], fields[3]))
    return rows


def measure(
    pairs: list[tuple[str, str, str, str]], counts: dict[int, Counter[str]]
) -> list[dict[str, Any]]:
    """Count both sides of each pair and classify the result."""
    out: list[dict[str, Any]] = []
    for variant, canonical, category, extra in pairs:
        v_width, c_width = len(variant.split()), len(canonical.split())
        variant_n = counts.get(v_width, Counter()).get(variant, 0)
        canonical_n = counts.get(c_width, Counter()).get(canonical, 0)
        if variant_n == 0 and canonical_n == 0:
            status = "neither attested"
        elif variant_n == 0:
            status = "variant unattested"
        elif canonical_n == 0:
            status = "CANONICAL UNATTESTED"
        elif canonical_n >= variant_n:
            status = "ok"
        else:
            status = "MINORITY CANONICAL"
        out.append(
            {
                "variant": variant,
                "canonical": canonical,
                "category": category,
                "extra": extra,
                "variant_count": variant_n,
                "canonical_count": canonical_n,
                "status": status,
            }
        )
    return out


def report(title: str, rows: list[dict[str, Any]]) -> None:
    """Print one measured table."""
    print(f"\n{'=' * 78}\n{title}\n{'=' * 78}")
    print(f"{'variant':<16}{'n':>7}  {'canonical':<18}{'n':>7}   status")
    print("-" * 78)
    for row in sorted(rows, key=lambda r: (r["status"] == "ok", -r["variant_count"])):
        print(
            f"{row['variant']:<16}{row['variant_count']:>7}  "
            f"{row['canonical']:<18}{row['canonical_count']:>7}   {row['status']}"
        )


def main() -> int:
    """Measure the shipped lexicon and the parked candidates."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    corpus = load_corpus(args.corpus)
    tokens = sum(len(line) for line in corpus)
    print(f"corpus: {args.corpus}  {len(corpus):,} lines  {tokens:,} tokens")

    shipped = [(r.variant, r.canonical, r.category, r.note) for r in load_merges()]
    candidates = read_candidates()
    widths = {len(t.split()) for pair in shipped + candidates for t in pair[:2]}
    counts = ngram_counts(corpus, widths)

    shipped_rows = measure(shipped, counts)
    candidate_rows = measure(candidates, counts)
    report("SHIPPED RULES", shipped_rows)
    report("PARKED CANDIDATES", candidate_rows)

    print(f"\n{'=' * 78}\nSUMMARY\n{'=' * 78}")
    for name, rows in (("shipped", shipped_rows), ("candidates", candidate_rows)):
        tally = Counter(r["status"] for r in rows)
        print(f"  {name}: {dict(tally)}")

    if args.out:
        args.out.write_text(
            json.dumps(
                {
                    "corpus": str(args.corpus),
                    "lines": len(corpus),
                    "tokens": tokens,
                    "shipped": shipped_rows,
                    "candidates": candidate_rows,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
