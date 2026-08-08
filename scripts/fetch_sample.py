#!/usr/bin/env python3
"""Fetch a sample of real Urdu sentences for the normalizer comparison.

Uses the HuggingFace datasets-server rows API rather than the ``datasets``
library, so ``urdunorm`` keeps its zero-dependency promise and this script needs
nothing but the standard library.

Urdu Wikipedia is the right source for this comparison. It is real scraped text,
so it carries the Arabic-keyboard variants, presentation forms, and zero-width
junk that a normalizer has to handle, and it is not an ASR evaluation set, so
nothing here risks touching held-out data.

    python scripts/fetch_sample.py --out docs/sample-ur.txt --sentences 10000
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROWS_URL = "https://datasets-server.huggingface.co/rows"
DATASET = "wikimedia/wikipedia"
CONFIG = "20231101.ur"
SPLIT = "train"
PAGE = 100

#: Split on Urdu full stop, question mark, and newline. Keeping the sentence
#: boundary crude is deliberate: this is a sample for measuring normalizer
#: disagreement, not a linguistic resource.
SENTENCE_SPLIT = re.compile(r"[۔؟!\n]+")

#: A line must contain at least this many Urdu-script characters to count.
MIN_URDU_CHARS = 12
MAX_CHARS = 400


def is_urdu_sentence(text: str) -> bool:
    """Return True if the line is a usable Urdu sentence."""
    if not MIN_URDU_CHARS <= len(text) <= MAX_CHARS:
        return False
    urdu = sum(1 for ch in text if 0x0600 <= ord(ch) <= 0x06FF)
    return urdu >= MIN_URDU_CHARS and urdu / len(text) > 0.5


def fetch_page(
    offset: int, length: int, *, retries: int = 4
) -> list[dict[str, object]]:
    """Fetch one page of rows, retrying on transient failure."""
    params = urllib.parse.urlencode(
        {
            "dataset": DATASET,
            "config": CONFIG,
            "split": SPLIT,
            "offset": offset,
            "length": length,
        }
    )
    url = f"{ROWS_URL}?{params}"
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                payload = json.load(response)
            rows = payload.get("rows", [])
            return [row.get("row", {}) for row in rows]
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            time.sleep(2 * (attempt + 1))
    print(f"giving up on offset {offset}: {last_error}", file=sys.stderr)
    return []


def main() -> int:
    """Fetch sentences and write one per line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sentences", type=int, default=10000)
    parser.add_argument("--start-offset", type=int, default=0)
    args = parser.parse_args()

    sentences: list[str] = []
    seen: set[str] = set()
    offset = args.start_offset
    empty_pages = 0

    while len(sentences) < args.sentences and empty_pages < 5:
        rows = fetch_page(offset, PAGE)
        offset += PAGE
        if not rows:
            empty_pages += 1
            continue
        empty_pages = 0
        for row in rows:
            body = row.get("text")
            if not isinstance(body, str):
                continue
            for raw in SENTENCE_SPLIT.split(body):
                candidate = raw.strip()
                if not is_urdu_sentence(candidate) or candidate in seen:
                    continue
                seen.add(candidate)
                sentences.append(candidate)
                if len(sentences) >= args.sentences:
                    break
            if len(sentences) >= args.sentences:
                break
        print(f"  {len(sentences)}/{args.sentences}", file=sys.stderr)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(sentences) + "\n", encoding="utf-8")
    print(f"wrote {len(sentences)} sentences to {args.out}", file=sys.stderr)
    return 0 if sentences else 1


if __name__ == "__main__":
    raise SystemExit(main())
