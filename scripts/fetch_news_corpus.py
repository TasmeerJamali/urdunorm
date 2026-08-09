#!/usr/bin/env python3
"""Build a corpus of genuine Pakistani Urdu news prose.

Why not an off-the-shelf corpus. The obvious candidate,
``El-chapoo/Urdu-1M-news-text`` on HuggingFace, has 1.03 M rows and is unusable
for this project: a character census over 771 k characters of it finds **zero**
``آ``, zero ``ؤ``, zero ``ۂ``, and no punctuation at all. It has
been through an aggressive cleaner that deleted alef madda outright, so
``اسلام آباد`` appears as ``اسلام باد``. Any orthographic frequency
measured on it would be measuring the cleaner, not Urdu.

So this fetches from the publishers directly and keeps the bytes as served.
Sources are Pakistani newsrooms, which is the register our ASR targets:

    BBC Urdu, Jang, Express, Independent Urdu

Article bodies, not just headlines. Headlines are written in a compressed
register that drops exactly the postpositions and conjunctions we are trying to
count.

    python scripts/fetch_news_corpus.py --out docs/news-ur.txt --max-articles 900

Politeness: one request at a time, with a delay, and a descriptive user agent.
This fetches a few hundred pages once, not a crawl.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Final

FEEDS: Final[dict[str, list[str]]] = {
    "bbcurdu": ["https://feeds.bbci.co.uk/urdu/rss.xml"],
    "jang": [
        "https://jang.com.pk/rss/1/1",
        "https://jang.com.pk/rss/1/6",
        "https://jang.com.pk/rss/1/12",
    ],
    "express": [
        "https://www.express.pk/feed/",
        "https://www.express.pk/business/feed/",
        "https://www.express.pk/sports/feed/",
    ],
    "independenturdu": ["https://www.independenturdu.com/rss.xml"],
}

USER_AGENT: Final = (
    "urdunorm-corpus/0.1 (Urdu ASR normalization research; contact via "
    "github.com/hunzalah/urdunorm)"
)

_LINK_RE: Final = re.compile(
    r"<link>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</link>", re.S
)
_TAG_RE: Final = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.S | re.I)
_STRIP_RE: Final = re.compile(r"<[^>]+>")
_PARA_RE: Final = re.compile(r"<p[^>]*>(.*?)</p>", re.S | re.I)

#: A line must be this Urdu to count as article prose rather than site chrome.
_MIN_CHARS: Final = 40
_MIN_URDU_RATIO: Final = 0.55


def fetch(url: str, *, timeout: int = 30) -> str:
    """GET a URL and decode it, returning an empty string on any failure."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            charset = response.headers.get_content_charset() or "utf-8"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        print(f"  skip {url}: {exc}", file=sys.stderr)
        return ""
    text: str = raw.decode(charset, errors="replace")
    return text


def article_links(feed_xml: str) -> list[str]:
    """Pull article URLs out of an RSS feed."""
    links = [m.strip() for m in _LINK_RE.findall(feed_xml)]
    return [
        link
        for link in links
        if link.startswith("http") and not link.rstrip("/").endswith((".xml", "/feed"))
    ]


def is_urdu_line(text: str) -> bool:
    """True if a line looks like Urdu article prose."""
    if len(text) < _MIN_CHARS:
        return False
    urdu = sum(1 for ch in text if 0x0600 <= ord(ch) <= 0x06FF)
    return urdu / len(text) >= _MIN_URDU_RATIO


def extract(page_html: str) -> list[str]:
    """Return the Urdu paragraphs of an article page.

    Paragraph tags only. Taking the whole body would sweep in navigation and
    related-story lists, which repeat across hundreds of pages and would give
    whatever words they contain a wildly inflated count.
    """
    body = _TAG_RE.sub(" ", page_html)
    out: list[str] = []
    for chunk in _PARA_RE.findall(body):
        text = html.unescape(_STRIP_RE.sub(" ", chunk))
        text = " ".join(text.split())
        if is_urdu_line(text):
            out.append(text)
    return out


def main() -> int:
    """Fetch articles and write one paragraph per line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-articles", type=int, default=900)
    parser.add_argument("--delay", type=float, default=0.6)
    args = parser.parse_args()

    seen_urls: set[str] = set()
    seen_lines: set[str] = set()
    lines: list[str] = []
    per_source: dict[str, int] = {}

    for source, feeds in FEEDS.items():
        links: list[str] = []
        for feed in feeds:
            links.extend(article_links(fetch(feed)))
            time.sleep(args.delay)
        budget = args.max_articles // len(FEEDS)
        taken = 0
        for link in links:
            if taken >= budget or link in seen_urls:
                continue
            seen_urls.add(link)
            page = fetch(link)
            time.sleep(args.delay)
            if not page:
                continue
            fresh = [ln for ln in extract(page) if ln not in seen_lines]
            if not fresh:
                continue
            seen_lines.update(fresh)
            lines.extend(fresh)
            taken += 1
        per_source[source] = taken
        print(f"  {source}: {taken} articles", file=sys.stderr)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    words = sum(len(ln.split()) for ln in lines)
    print(
        f"wrote {args.out}: {len(lines)} paragraphs, {words:,} words, "
        f"sources {per_source}",
        file=sys.stderr,
    )
    return 0 if lines else 1


if __name__ == "__main__":
    raise SystemExit(main())
