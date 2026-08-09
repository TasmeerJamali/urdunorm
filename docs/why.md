# Why this exists

Urdu word error rate is not currently a well-defined quantity. Published numbers
for the same model on the same benchmark differ by tens of points across
studies. Most of that spread is not modelling. It comes from two choices that
papers rarely state: which held-out set was used, and how the text was
normalized before scoring.

Urdu makes the normalization choice unusually consequential, for three reasons.

## Characters that look different and mean the same

The script has near-duplicate characters that carry no phonemic contrast.
`ي` U+064A and `ی` U+06CC are the same letter typed on different
keyboards, as are `ك` U+0643 and `ک` U+06A9. Text scraped from the web,
extracted from PDFs, or typed on an Arabic layout is full of the wrong one.

A scorer that treats them as distinct charges a model for a keyboard layout.

## Characters that look the same and mean different things

The script also has near-duplicate characters that carry a real contrast, and
merging them is the standard bug.

`ھ` U+06BE do-chashmi heh marks aspiration. `بھائی` is "brother";
`بہائی` is not the same word. `ں` U+06BA noon ghunna marks
nasalization. `ہاں` is "yes"; `ہان` is not a word.

A normalizer that folds either into its lookalike reports a **lower** WER by
destroying the information that would have exposed the error. That is the
dangerous direction: it looks like an improvement, and nothing crashes.

This is why the preserved set in `urdunorm` is an explicit frozenset checked at
import time, and why the package refuses to import if a rule table would map one
of those characters away. An import-time failure is a cheap price for never
shipping that bug.

## Spaces that are not settled

The same phrase is routinely written with or without an internal space.
`کیلئے` and `کے لیے` are the same two words. WER counts
whitespace-separated tokens, so that spelling difference alone scores as two
errors.

This is not a rare edge case. The authors of the only published Urdu ASR
benchmark identify orthographic variation of exactly this kind as a leading
error source in their own error analysis, and their protocol does nothing about
it.

## What the field currently does

The de facto default for non-English ASR evaluation is Whisper's
`BasicTextNormalizer`. Its documented procedure replaces every character whose
Unicode category starts with M, S or P with a space. Every Urdu vowel diacritic
is category `Mn`, so on vocalized Urdu the default normalizer turns one word into
one token per letter, and makes WER **worse than doing nothing**.

Its `remove_diacritics=True` branch is worse in a different way: it routes
through NFKD, which decomposes the precomposed hamza and madda letters, then
deletes the exposed mark. `آج آئیں آپ` becomes `اج ايیں اپ`. Measured on 10,000
sentences of Urdu Wikipedia, that branch destroys 7,126 hamza and 3,726 madda.

Whisper's authors explicitly disclaim this for non-English text. The problem is
not Whisper. It is that the field uses it for Urdu anyway, and rarely says so.

The measured details are in
[normalizer-comparison.md](normalizer-comparison.md).

## The design that follows

**Protocols are data, not code paths.** A mode is a frozen dataclass, so the
exact configuration behind a published number can be serialised next to it, and
an ablation is a field override rather than a fork.

**Rules live in files a native speaker can read.** The space-repair lexicon and
the Urdu number tables are tab-separated files with one rule per line. The person
best placed to catch an error in them should not have to read Python to do it.
See [data-review.md](data-review.md).

**Scoring ships with normalization.** Tokenization is part of a protocol. A
package that fixes the normalization and leaves tokenization to the caller has
fixed half the problem, and two people using it can still publish different
numbers for the same transcripts.

**No runtime dependencies.** The normalizer has to stay installable by people who
only want a normalizer, which means it can never import `torch`,
`transformers`, or `datasets`.

## What this package does not claim

It does not claim its Urdu rules are correct. They are grounded in the CLE Urdu
Word List, 127,000 words of Pakistani news, and the Rekhta Dictionary, and that
grounding is written down in [grounding.md](grounding.md). But most of them have
not been signed off by a native speaker, which is why `numbers_to_words` ships
switched off in every mode.

It does not claim `lums-compat` is a good protocol. It reproduces one, including
the parts we think are mistakes, so that our numbers can be compared against the
only published Urdu benchmark. The gap between `eval` and `lums-compat` is the
result being reported, not a bug to be closed.
