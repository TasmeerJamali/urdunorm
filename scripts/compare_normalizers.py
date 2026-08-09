#!/usr/bin/env python3
r"""Compare urdunorm against other Urdu normalization approaches.

Produces the numbers behind ``docs/normalizer-comparison.md``. The claim the
comparison has to support is specific: there are concrete Urdu cases urdunorm
handles that the alternatives do not, and the differences change WER.

Compared:

* ``urdunorm --mode eval``
* ``urdunorm --mode lums-compat``
* ``urduhack``, if installed. It is not a dependency of this package; run it from
  a separate environment and pass ``--urduhack-python``.
* Whisper's ``BasicTextNormalizer``, reimplemented here from its published source
  so the comparison needs no ML install. The reimplementation is checked against
  the real one when ``transformers`` is importable.

Usage:

    python scripts/compare_normalizers.py \\
        --sample docs/sample-ur.txt \\
        --out docs/comparison-data.json \\
        --urduhack-python /path/to/other/venv/bin/python
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urdunorm import lums, normalize
from urdunorm.chars import PRESERVED
from urdunorm.segment import default_repairer

# --------------------------------------------------------------------------------
# Whisper BasicTextNormalizer, reimplemented
# --------------------------------------------------------------------------------

_BRACKETS = re.compile(r"[<\[][^>\]]*[>\]]")
_PARENS = re.compile(r"\(([^)]+?)\)")
_SPACES = re.compile(r"\s+")


def _remove_symbols_and_diacritics(text: str) -> str:
    """Whisper's ``remove_symbols_and_diacritics``, the ``remove_diacritics=True`` path.

    Routes through NFKD, deletes category Mn, and maps a small hand-written set of
    letters to ASCII.

    For Urdu this is destructive in a specific way. NFKD canonically decomposes
    the precomposed hamza and madda letters, and deleting the exposed Mn then
    removes the hamza itself:

        آ U+0622 -> ا      ؤ U+0624 -> و      ئ U+0626 -> ي
        ۂ U+06C2 -> ہ      ۓ U+06D3 -> ے

    ``ئ`` is the worst case. It decomposes to **Arabic** yeh U+064A, not
    Farsi yeh U+06CC, and nothing later unifies them, so the normalizer
    introduces a character inconsistency inside its own output.
    """
    out: list[str] = []
    for char in unicodedata.normalize("NFKD", text):
        category = unicodedata.category(char)
        if category == "Mn":
            continue
        out.append(" " if category[0] in "MSP" else char)
    return "".join(out)


def _remove_symbols(text: str) -> str:
    """Whisper's ``remove_symbols``, the default ``remove_diacritics=False`` path.

    NFKC, then every character whose Unicode category starts with M, S, or P
    becomes a space. This is the procedure the Whisper paper specifies for
    non-English text, verbatim in Appendix C.

    For Urdu it turns **every harakat into a space**, which splits a vocalized
    word into one token per letter. Measured on a real pair, this makes WER worse
    than doing nothing at all: raw 20.0, default normalizer 50.0,
    ``remove_diacritics=True`` 0.0.
    """
    return "".join(
        " " if unicodedata.category(char)[0] in "MSP" else char
        for char in unicodedata.normalize("NFKC", text)
    )


def whisper_basic_normalize(text: str, *, remove_diacritics: bool = False) -> str:
    """Reimplementation of Whisper's ``BasicTextNormalizer``.

    Faithful to ``whisper/normalizers/basic.py`` and to HuggingFace's copy in
    ``transformers/models/whisper/english_normalizer.py``, which are logically
    identical.

    Args:
        text: Input text.
        remove_diacritics: Whisper's own flag. False is the default and is what
            the paper specifies for non-English text. True is what most
            third-party Urdu evaluations actually use.

    Returns:
        Normalized text.
    """
    text = text.lower()
    text = _BRACKETS.sub("", text)
    text = _PARENS.sub("", text)
    text = (
        _remove_symbols_and_diacritics(text)
        if remove_diacritics
        else _remove_symbols(text)
    ).lower()
    # No strip. The real implementation does not strip, so a sentence-final
    # ۔ leaves a trailing space and a leading dash leaves a leading one.
    # Harmless for whitespace-token WER, wrong for CER. Verified against
    # transformers 5.14.1 on all 10,000 sample sentences: 0 mismatches once the
    # strip is removed, 1,073 with it.
    return _SPACES.sub(" ", text)


def try_real_whisper_normalizer(*, remove_diacritics: bool) -> object | None:
    """Return the real BasicTextNormalizer if transformers is importable."""
    try:
        from transformers.models.whisper.english_normalizer import (
            BasicTextNormalizer,
        )
    except ImportError:
        return None
    normalizer: object = BasicTextNormalizer(remove_diacritics=remove_diacritics)
    return normalizer


# --------------------------------------------------------------------------------
# urduhack, out of process
# --------------------------------------------------------------------------------

URDUHACK_DRIVER = r"""
import sys, json, types

# urduhack/__init__.py imports .pipeline, which reaches models/ner/predict.py,
# which does `from tf2crf import CRF` at module scope, which imports
# tensorflow_addons, which does `from keras.src.engine import keras_tensor`.
# That module was removed in Keras 3, so `import urduhack` fails outright on any
# modern environment. Verified on Python 3.11.15 with tensorflow 2.21 and
# keras 3.15.
#
# The NER model has nothing to do with normalization, so we stub the chain rather
# than pretend urduhack is unmeasurable. The character tables loaded below are
# the real ones from the installed package.
for name in ("tf2crf", "tensorflow_addons"):
    if name not in sys.modules:
        stub = types.ModuleType(name)
        stub.CRF = object
        sys.modules[name] = stub

from urduhack.normalization import normalize as uh_normalize

out = []
for line in sys.stdin:
    line = line.rstrip("\n")
    try:
        out.append(uh_normalize(line))
    except Exception as exc:
        out.append("__URDUHACK_ERROR__ " + type(exc).__name__)
sys.stdout.write(json.dumps(out, ensure_ascii=False))
"""


def run_urduhack(python: str, sentences: list[str]) -> list[str] | None:
    """Normalize with urduhack in a separate interpreter.

    urduhack is not a dependency of urdunorm and must never become one, so it is
    invoked as a subprocess against whatever environment has it installed.
    """
    try:
        result = subprocess.run(
            [python, "-c", URDUHACK_DRIVER],
            input="\n".join(sentences),
            capture_output=True,
            text=True,
            timeout=900,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"urduhack unavailable: {exc}", file=sys.stderr)
        return None
    if result.returncode != 0:
        print(
            f"urduhack failed (exit {result.returncode}): {result.stderr[-2000:]}",
            file=sys.stderr,
        )
        return None
    try:
        return list(json.loads(result.stdout))
    except json.JSONDecodeError as exc:
        print(f"urduhack output unparseable: {exc}", file=sys.stderr)
        return None


# --------------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------------


@dataclass
class Damage:
    """Counts of phonemic damage a normalizer does to a corpus.

    Attributes:
        aspiration_lost: Occurrences of U+06BE do-chashmi heh removed.
        nasal_lost: Occurrences of U+06BA noon ghunna removed.
        hamza_lost: Occurrences of U+0626 or U+0624 removed.
        barree_yeh_lost: Occurrences of U+06D2 removed.
        madda_lost: Occurrences of U+0622 removed.
        sentences_emptied: Non-empty inputs that became empty.
        sentences_damaged: Inputs where any preserved character count fell.
    """

    aspiration_lost: int = 0
    nasal_lost: int = 0
    hamza_lost: int = 0
    barree_yeh_lost: int = 0
    madda_lost: int = 0
    sentences_emptied: int = 0
    sentences_damaged: int = 0


TRACKED = {
    "aspiration_lost": "ھ",
    "nasal_lost": "ں",
    "barree_yeh_lost": "ے",
    "madda_lost": "آ",
}


def measure_damage(originals: list[str], outputs: list[str]) -> Damage:
    """Count phonemic characters a normalizer destroyed."""
    damage = Damage()
    for original, output in zip(originals, outputs):
        source = unicodedata.normalize("NFC", original)
        if source.strip() and not output.strip():
            damage.sentences_emptied += 1
        damaged = False
        for field, char in TRACKED.items():
            lost = max(0, source.count(char) - output.count(char))
            if lost:
                setattr(damage, field, getattr(damage, field) + lost)
                damaged = True
        hamza_lost = max(
            0,
            (source.count("ئ") + source.count("ؤ"))
            - (output.count("ئ") + output.count("ؤ")),
        )
        if hamza_lost:
            damage.hamza_lost += hamza_lost
            damaged = True
        if damaged:
            damage.sentences_damaged += 1
    return damage


def token_stats(outputs: list[str]) -> dict[str, float]:
    """Token counts, which drive the WER denominator."""
    tokens = sum(len(o.split()) for o in outputs)
    types = len({t for o in outputs for t in o.split()})
    return {
        "tokens": tokens,
        "types": types,
        "chars": sum(len(o) for o in outputs),
    }


def disagreements(
    a_name: str,
    a_out: list[str],
    b_name: str,
    b_out: list[str],
    originals: list[str],
    limit: int = 25,
) -> dict[str, object]:
    """Categorize where two normalizers produce different output."""
    differing = [(orig, a, b) for orig, a, b in zip(originals, a_out, b_out) if a != b]
    categories: Counter[str] = Counter()
    examples: dict[str, list[dict[str, str]]] = {}

    for orig, a, b in differing:
        # Careful with the labels here. This is a pairwise comparison of two
        # outputs, so "b lacks a character a has" is a statement about the pair,
        # not a claim that b destroyed it: b might simply have failed to unify
        # where a did. Damage relative to the input is measured separately, by
        # measure_damage.
        if len(a.split()) != len(b.split()):
            category = "token count differs"
        elif set(a) - set(b) or set(b) - set(a):
            only_in_a = (set(a) - set(b)) & PRESERVED
            only_in_b = (set(b) - set(a)) & PRESERVED
            if only_in_a:
                category = (
                    f"preserved character present in {a_name}, absent in {b_name}"
                )
            elif only_in_b:
                category = (
                    f"preserved character present in {b_name}, absent in {a_name}"
                )
            else:
                category = "different character set"
        else:
            category = "same characters, different order or spacing"
        categories[category] += 1
        bucket = examples.setdefault(category, [])
        if len(bucket) < 4:
            bucket.append({"input": orig, a_name: a, b_name: b})

    return {
        "pair": f"{a_name} vs {b_name}",
        "sentences": len(originals),
        "disagreements": len(differing),
        "disagreement_rate": round(len(differing) / len(originals), 4)
        if originals
        else 0.0,
        "by_category": dict(categories.most_common()),
        "examples": dict(list(examples.items())[:limit]),
    }


def _edit_distance(reference: list[str], hypothesis: list[str]) -> int:
    """Levenshtein distance over tokens. Small local copy, no dependency."""
    if not reference:
        return len(hypothesis)
    previous = list(range(len(hypothesis) + 1))
    for i, ref_token in enumerate(reference, start=1):
        current = [i]
        for j, hyp_token in enumerate(hypothesis, start=1):
            if ref_token == hyp_token:
                current.append(previous[j - 1])
            else:
                current.append(1 + min(previous[j - 1], previous[j], current[j - 1]))
        previous = current
    return previous[len(hypothesis)]


def protocol_mismatch_wer(a_out: list[str], b_out: list[str]) -> float:
    """WER a perfect model is charged purely by a normalization mismatch.

    Take one text, pass it through normalizer ``a`` as the reference and
    normalizer ``b`` as the hypothesis. Any error that comes out is not a
    transcription error, because the two strings started identical. It is the
    floor a model cannot get below under that pair of protocols.

    For a symmetric protocol applied to both sides this is zero by construction.
    It is not zero for an asymmetric one, which is the point of measuring it.

    Args:
        a_out: Reference-side normalized text.
        b_out: Hypothesis-side normalized text.

    Returns:
        Corpus WER, pooled over utterances.
    """
    errors = 0
    length = 0
    for a, b in zip(a_out, b_out):
        ref, hyp = a.split(), b.split()
        errors += _edit_distance(ref, hyp)
        length += len(ref)
    return errors / length if length else 0.0


def repair_categories(sentences: list[str]) -> dict[str, int]:
    """Count which space-repair categories fire, and how often."""
    repairer = default_repairer()
    counts: Counter[str] = Counter()
    for sentence in sentences:
        for _variant, _canonical, category in repairer.explain(
            normalize(sentence, "lums-compat")
        ):
            counts[category] += 1
    return dict(counts.most_common())


def main() -> int:
    """Run the comparison and write JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, default=Path("docs/sample-ur.txt"))
    parser.add_argument("--out", type=Path, default=Path("docs/comparison-data.json"))
    parser.add_argument("--urduhack-python", default=None)
    parser.add_argument("--limit", type=int, default=0, help="0 means all")
    parser.add_argument("--lughaat-python", default=None)
    parser.add_argument(
        "--emit-table",
        action="store_true",
        help="generate the README comparison table and exit",
    )
    args = parser.parse_args()

    if args.emit_table:
        table = emit_comparison_table(args.urduhack_python, args.lughaat_python)
        print(table)
        changed = update_readme(table, Path("README.md"))
        print(
            f"\nREADME.md {'updated' if changed else 'already current'}",
            file=sys.stderr,
        )
        Path("docs/comparison-table.md").write_text(
            "# How urdunorm compares, measured\n\n"
            "Generated by `scripts/compare_normalizers.py --emit-table`. Do not "
            "edit by hand.\n\n" + table + "\n",
            encoding="utf-8",
        )
        return 0

    sentences = [
        line
        for line in args.sample.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if args.limit:
        sentences = sentences[: args.limit]
    print(f"{len(sentences)} sentences", file=sys.stderr)

    outputs: dict[str, list[str]] = {
        "urdunorm-eval": [normalize(s, "eval") for s in sentences],
        "urdunorm-lums-compat": [normalize(s, "lums-compat") for s in sentences],
        # Both Whisper branches. The default is what the Whisper paper specifies
        # for non-English text; remove_diacritics=True is what most third-party
        # Urdu evaluations actually run. They fail differently, so both are here.
        "whisper-basic-default": [
            whisper_basic_normalize(s, remove_diacritics=False) for s in sentences
        ],
        "whisper-basic-nodiacritics": [
            whisper_basic_normalize(s, remove_diacritics=True) for s in sentences
        ],
        "lums-faithful-reference": [lums.normalize_reference(s) for s in sentences],
        "lums-faithful-hypothesis": [lums.normalize_hypothesis(s) for s in sentences],
    }

    reimplementation_matches: dict[str, bool] = {}
    for flag, name in (
        (False, "whisper-basic-default"),
        (True, "whisper-basic-nodiacritics"),
    ):
        real = try_real_whisper_normalizer(remove_diacritics=flag)
        if real is None:
            continue
        real_out = [real(s) for s in sentences[:500]]  # type: ignore[operator]
        mine = outputs[name][:500]
        reimplementation_matches[name] = real_out == mine
        if real_out != mine:
            index = next(
                (i for i, (x, y) in enumerate(zip(real_out, mine)) if x != y), None
            )
            print(
                f"WARNING: {name} reimplementation differs at sentence {index}",
                file=sys.stderr,
            )

    if args.urduhack_python:
        uh = run_urduhack(args.urduhack_python, sentences)
        if uh is not None and len(uh) == len(sentences):
            errors = sum(1 for o in uh if o.startswith("__URDUHACK_ERROR__"))
            if errors:
                print(f"urduhack raised on {errors} sentences", file=sys.stderr)
            outputs["urduhack"] = uh

    report: dict[str, object] = {
        "sample": str(args.sample),
        "sentences": len(sentences),
        "whisper_reimplementation_verified": reimplementation_matches or None,
        "normalizers": sorted(outputs),
        "damage": {
            name: vars(measure_damage(sentences, out)) for name, out in outputs.items()
        },
        "tokens": {name: token_stats(out) for name, out in outputs.items()},
        "space_repair_categories": repair_categories(sentences),
        # The floor a perfect model cannot get below, per protocol pair. Zero for
        # any symmetric protocol; the LUMS pair is the one that is not.
        "protocol_mismatch_wer": {
            "lums-faithful reference vs hypothesis": round(
                protocol_mismatch_wer(
                    outputs["lums-faithful-reference"],
                    outputs["lums-faithful-hypothesis"],
                ),
                5,
            ),
            "urdunorm-eval both sides": round(
                protocol_mismatch_wer(
                    outputs["urdunorm-eval"], outputs["urdunorm-eval"]
                ),
                5,
            ),
            "urdunorm-eval ref vs lums-compat hyp": round(
                protocol_mismatch_wer(
                    outputs["urdunorm-eval"], outputs["urdunorm-lums-compat"]
                ),
                5,
            ),
        },
        "pairs": [],
    }

    pairs = [
        ("urdunorm-eval", "urdunorm-lums-compat"),
        ("urdunorm-eval", "whisper-basic-default"),
        ("urdunorm-eval", "whisper-basic-nodiacritics"),
        ("lums-faithful-reference", "lums-faithful-hypothesis"),
    ]
    if "urduhack" in outputs:
        pairs.append(("urdunorm-eval", "urduhack"))
    report["pairs"] = [
        disagreements(a, outputs[a], b, outputs[b], sentences) for a, b in pairs
    ]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {args.out}", file=sys.stderr)

    for name, out in outputs.items():
        damage = measure_damage(sentences, out)
        print(
            f"{name:24s} aspiration_lost={damage.aspiration_lost:6d} "
            f"nasal_lost={damage.nasal_lost:6d} hamza_lost={damage.hamza_lost:6d} "
            f"emptied={damage.sentences_emptied:5d}",
            file=sys.stderr,
        )
    return 0


# --------------------------------------------------------------------------------
# The README comparison table, generated rather than hand-written
# --------------------------------------------------------------------------------
#
# Every claim this project makes about another package is produced by running
# that package, at a pinned version, on a fixed probe set. Nothing about a third
# party is typed by hand into the README, because a wrong sentence about someone
# else's work is worse than a wrong sentence about our own.

#: Fixed probes. Each is a real Urdu string chosen to isolate one behaviour.
PROBES: list[tuple[str, str, str]] = [
    ("Arabic-keyboard yeh and kaf", "علي كي دكان", "unify to Urdu letters"),
    ("presentation forms", "ﻤﻴﮟ", "fold to nominal letters"),
    ("vowel diacritics", "مُحَمَّد", "strip for scoring"),
    ("Urdu-Indic digits", "۲۰۲۶", "unify numeral systems"),
    ("joined compound", "کیلئے", "repair the space"),
    ("aspiration, must not change", "بھائی", "preserve, it is phonemic"),
    ("alef madda, must not change", "آج", "preserve, it is phonemic"),
]

URDUHACK_PROBE_DRIVER = r"""
import sys, json, types
for name in ("tf2crf", "tensorflow_addons"):
    stub = types.ModuleType(name); stub.CRF = object; sys.modules.setdefault(name, stub)
import importlib.metadata as md
from urduhack.normalization import normalize
probes = json.loads(sys.stdin.read())
print(json.dumps({"version": md.version("urduhack"),
                  "out": [normalize(p) for p in probes]}, ensure_ascii=False))
"""

LUGHAAT_PROBE_DRIVER = r"""
import sys, json
import importlib.metadata as md
from LughaatNLP import LughaatNLP
u = LughaatNLP()
probes = json.loads(sys.stdin.read())
print(json.dumps({"version": md.version("LughaatNLP"),
                  "out": [u.normalize(p) for p in probes]}, ensure_ascii=False))
"""


def probe_external(
    python: str, driver: str, probes: list[str]
) -> dict[str, Any] | None:
    """Run a third-party normalizer over the probes, in its own interpreter."""
    try:
        result = subprocess.run(
            [python, "-c", driver],
            input=json.dumps(probes),
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"error": str(exc)}
    if result.returncode != 0:
        tail = [ln for ln in result.stderr.strip().splitlines() if ln.strip()]
        return {"error": tail[-1] if tail else f"exit {result.returncode}"}
    try:
        payload: dict[str, Any] = json.loads(result.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError) as exc:
        return {"error": f"unparseable output: {exc}"}
    return payload


def emit_comparison_table(
    urduhack_python: str | None, lughaat_python: str | None
) -> str:
    """Return the markdown table, generated from observed behaviour."""
    inputs = [text for _, text, _ in PROBES]
    ours = [normalize(text, "eval") for text in inputs]

    others: dict[str, dict[str, Any]] = {}
    if urduhack_python:
        others["urduhack"] = probe_external(
            urduhack_python, URDUHACK_PROBE_DRIVER, inputs
        ) or {"error": "no result"}
    if lughaat_python:
        others["LughaatNLP"] = probe_external(
            lughaat_python, LUGHAAT_PROBE_DRIVER, inputs
        ) or {"error": "no result"}

    names = ["urdunorm", *others]
    versions = {"urdunorm": __import__("urdunorm").__version__}
    for name, payload in others.items():
        versions[name] = payload.get("version", "could not import")

    header = "| what it is | input | " + " | ".join(f"`{n}`" for n in names) + " |"
    rule = "|---|---|" + "---|" * len(names)
    lines = [header, rule]
    for i, (label, text, _) in enumerate(PROBES):
        cells = [f"`{ours[i]}`"]
        for name in others:
            payload = others[name]
            out = payload.get("out")
            cells.append(f"`{out[i]}`" if out else "could not run")
        lines.append(f"| {label} | `{text}` | " + " | ".join(cells) + " |")

    version_line = ", ".join(f"{n} {versions[n]}" for n in names)
    lines += ["", f"Measured on {version_line}."]
    for name, payload in others.items():
        if payload.get("error"):
            lines.append(f"`{name}` could not be imported here: {payload['error']}")
    return "\n".join(lines)


def update_readme(table: str, readme: Path) -> bool:
    """Replace the generated block in README.md. Returns True if it changed."""
    begin, end = (
        "<!-- BEGIN generated comparison -->",
        "<!-- END generated comparison -->",
    )
    text = readme.read_text(encoding="utf-8")
    if begin not in text or end not in text:
        raise SystemExit(f"{readme}: missing the {begin} / {end} markers")
    head, rest = text.split(begin, 1)
    _, tail = rest.split(end, 1)
    updated = f"{head}{begin}\n{table}\n{end}{tail}"
    if updated == text:
        return False
    readme.write_text(updated, encoding="utf-8")
    return True


if __name__ == "__main__":
    raise SystemExit(main())
