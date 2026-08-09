---
title: 'urdunorm: reproducible text normalization for Urdu speech recognition'
tags:
  - Python
  - Urdu
  - text normalization
  - speech recognition
  - word error rate
  - Unicode
authors:
  - name: Hunzalah Hassan Bhatti
    orcid: 0009-0006-0388-4712
    affiliation: 1
affiliations:
  - name: Qatar Computing Research Institute, Hamad Bin Khalifa University, Qatar
    index: 1
date: 9 August 2026
bibliography: paper.bib
---

# Summary

Word error rate is the standard measure of automatic speech recognition quality.
It compares a reference transcript against a system's output, counting the edits
needed to turn one into the other. The comparison only means something if both
sides have been put into the same written form first, and for Urdu that step is
neither standardised nor usually reported.

`urdunorm` is a Python package that makes the step explicit. It provides three
named normalization protocols, computes word and character error rates under a
protocol chosen by name, and keeps every orthographic rule in tab-separated files
that a native speaker can review without reading code. It has no runtime
dependencies, so it remains installable by anyone who wants only the normalizer.

# Statement of need

Published Urdu ASR results are not comparable to each other. The same model
evaluated on Urdu appears in the literature with error rates that differ by tens
of points, and most of that spread comes from two choices that papers rarely
state: which held-out set was used, and how the text was normalized before
scoring.

Urdu makes the normalization choice unusually consequential, for three reasons.

First, the script contains near-duplicate characters that carry no phonemic
contrast. Arabic yeh (U+064A) and Farsi yeh (U+06CC) are the same Urdu letter
typed on different keyboards, as are Arabic kaf (U+0643) and keheh (U+06A9). A
scorer that treats them as distinct charges a system for a keyboard layout.

Second, it contains near-duplicate characters that carry a real contrast, and
merging them is the common failure. Do-chashmi heh (U+06BE) marks aspiration, so
`بھائی` ("brother") is a different word from `بہائی`. Noon ghunna (U+06BA) marks
nasalization, so `ہاں` ("yes") is not `ہان`. A normalizer that folds either into
its lookalike reports a lower error rate by destroying information, which is the
most dangerous kind of bug because it resembles an improvement.

Third, the same phrase is routinely written with or without an internal space.
`کیلئے` and `کے لیے` are the same two words. Word error rate counts
whitespace-separated tokens, so that spelling difference alone scores as two
errors.

Existing tools do not close this gap. `urduhack` [@urduhack], the most commonly
cited Urdu NLP package, performs no punctuation, case, whitespace, or Unicode
normalization in its `normalize()` entry point, and cannot be imported alongside
a current Keras, because it loads TensorFlow at package import and reaches a
module that Keras 3 removed. The normalizer
shipped with Whisper [@radford2023whisper] is the de facto default for
non-English evaluation, and its authors explicitly disclaim it: its documented
procedure replaces every character in Unicode categories M, S and P with a space,
which converts each Urdu vowel diacritic into a token boundary.

`urdunorm` addresses this by treating the protocol as data rather than as code. A
protocol is a frozen record of boolean and enumerated settings, so an ablation is
a field override and the exact configuration used for a published number can be
serialised alongside it.

# Design

Three protocols ship with the package. `eval` is the aggressive protocol intended
for scoring: it unifies character variants, strips vowel diacritics, removes
punctuation, unifies the three numeral systems Urdu uses, repairs spaces from a
reviewed lexicon, and lowercases Latin-script tokens. `display` unifies character
variants and nothing else, for human-facing transcripts. `lums-compat` reproduces
the preprocessing of the only published Urdu ASR benchmark [@arif2025wer] so that
numbers can be compared against it.

Two design decisions are worth stating.

The set of characters that must never be merged is an explicit frozenset, and the
package refuses to import if any mapping table would map one of them away.
Preventing a silent phonemic merge is worth an import-time failure.

Space repair matches whole tokens, never substrings. This is not an optimisation.
A rule rewriting `اسکا` as `اس کا`, applied as a substring replacement, also
rewrites `اسکاٹ لینڈ` ("Scotland") into nonsense.

Error rates are computed in the package rather than delegated to a WER library.
Tokenization is part of a normalization protocol, and a package that fixes the
protocol but leaves tokenization to the caller has fixed only half of it. The
implementation agrees exactly with `jiwer` [@jiwer] on word error rate, character
error rate, and total edit distance, which the test suite verifies wherever
`jiwer` is installed.

# Validation

The orthographic rules are grounded in the CLE Urdu Word List, a 149,466-entry
lexicon derived largely from *Urdu Lughat* and published by the Center for
Language Engineering at UET Lahore; in 127,000 words of Pakistani news text
collected from four publishers; and in the Rekhta Dictionary. Every entry of the
numeral table is a CLE headword, and across all shipped rules no rule has a
canonical form that is in the minority in Pakistani news.

The `lums-compat` protocol is validated by reproducing the published table it
targets. Supplying a reconstructed character whitelist to the original authors'
own unmodified scoring code recovers their conversational results to a mean
absolute error of 0.046 points, with 7 of 17 values exact to two decimal places.

# Acknowledgements

We thank the Center for Language Engineering at UET Lahore for publishing the
Urdu Word List, and the Rekhta Foundation for the Rekhta Dictionary.

# References
