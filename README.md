# urdunorm

Urdu text normalization for ASR evaluation, with explicit and reproducible
protocols.

```bash
pip install urdunorm
```

```python
from urdunorm import normalize

normalize("کیلئے", mode="eval")  # 'کے لیے'
normalize("بھائی", mode="eval")  # 'بھائی'   aspiration preserved
normalize("ہاں", mode="eval")  # 'ہاں'     nasalization preserved
```

```bash
urdunorm --mode eval < ref.txt > ref.norm.txt
urdunorm --mode lums-compat --jsonl-field text < hyp.jsonl
```

## Why this exists

Urdu word error rate is not currently a well-defined quantity. Published numbers
for the same model on the same benchmark differ by tens of points across studies.
Most of that spread is not modelling. It comes from two choices that papers rarely
state: which held-out set was used, and how the text was normalized before
scoring.

Urdu makes the normalization choice unusually consequential.

The script has near-duplicate characters that carry no phonemic contrast, so
`ي` U+064A and `ی` U+06CC are the same letter typed on different
keyboards. A normalizer that ignores this charges a model for a keyboard layout.

It also has near-duplicate characters that carry a real contrast, and merging them
is the standard bug. `ھ` U+06BE marks aspiration: `بھائی` is
"brother", `بہائی` is not the same word. `ں` U+06BA marks
nasalization: `ہاں` is "yes", `ہان` is not a word. A normalizer
that folds either of these into its lookalike reports a lower WER by destroying
information.

And the same phrase is routinely written with or without an internal space.
`کیلئے` and `کے لیے` are the same two words. WER counts
whitespace-separated tokens, so that spelling difference alone scores as two
errors. This is where most of the gap between published numbers lives.

## Modes

| Mode | Characters | Diacritics | Punctuation | Digits | Space repair | Latin |
|---|---|---|---|---|---|---|
| `eval` | unified | stripped | dropped | unified to ASCII | on | lowercased |
| `display` | unified | kept | kept | kept | off | kept |
| `lums-compat` | unified | stripped | dropped | unified to ASCII | off | lowercased |

`eval` is the protocol this project reports under.

`display` is for human-facing transcripts. It fixes keyboard variants and nothing
else.

`lums-compat` reproduces the preprocessing described in WER We Stand
(COLING 2025), the only published Urdu ASR benchmark, so numbers can be compared
against it. It is reimplemented from the paper's description. What the paper
leaves ambiguous, and what was assumed, is documented in
[docs/lums-compat.md](docs/lums-compat.md).

Every number this project reports appears twice, once under `eval` and once under
`lums-compat`. A single-protocol Urdu WER is not a comparable quantity.

## What is preserved

These are phonemic in Urdu. No mode merges them, and the package refuses to
import if a rule table would:

`ھ` do-chashmi heh, `ں` noon ghunna, `ے` barree yeh,
`ۓ`, `آ` alef madda, `ئ`, `ؤ`, `ۂ`, and the
retroflex and Perso-Urdu consonants `ٹ ڈ ڑ پ چ ژ گ`.

## Protocols are data

A mode is a frozen dataclass, not a code path. That makes ablations cheap and
makes the exact configuration reportable.

```python
from urdunorm import EVAL, apply_protocol

no_repair = EVAL.with_(repair_spaces=False)
apply_protocol(text, no_repair)
```

```bash
urdunorm --show-protocol --mode eval
```

## Rules live in reviewable data files

The space-repair lexicon and the Urdu number tables are tab-separated files under
`src/urdunorm/data/`, not Python literals, so a native Urdu speaker can review
them without reading code. See [docs/data-review.md](docs/data-review.md).

The number tables and the space-repair lexicon have **not yet been reviewed by a
native speaker**. `numbers_to_words` is off in every mode until they are.

## Dependencies

None at runtime, deliberately. `urdunorm` must stay installable by people who
only want the normalizer, so it never imports `torch`, `transformers`, or
`datasets`.

## Citing

Not yet published. A DOI will be minted at the first tagged release.

## License

Apache-2.0.
