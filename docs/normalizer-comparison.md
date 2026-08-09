# How urdunorm compares

Measured on 10,000 Urdu sentences from Urdu Wikipedia (`20231101.ur`), fetched
with `scripts/fetch_sample.py`. Real scraped text, so it carries the
Arabic-keyboard variants, presentation forms, and zero-width junk a normalizer
has to survive. Not an ASR evaluation set, so nothing here touches held-out data.

Reproduce with:

```bash
python scripts/fetch_sample.py --out sample-ur.txt --sentences 10000
python scripts/compare_normalizers.py \
    --sample sample-ur.txt \
    --out docs/comparison-data.json \
    --urduhack-python /path/to/urduhack-env/bin/python
```

Raw numbers in `comparison-data.json`.

## The number that matters

Take one Urdu sentence. Pass it through the reference-side normalizer and the
hypothesis-side normalizer of the same protocol. Compute WER between the two
results. Both strings started identical, so anything above zero is not a
transcription error. It is the floor a model cannot get below, no matter how
perfect its transcription.

| protocol | WER floor for a perfect model |
|---|---|
| `urdunorm --mode eval` | **0.000%** |
| WER We Stand, as their released code applies it | **5.671%** |

Their protocol charges a flawless transcriber 5.7 WER points. The cause is that
their code filters the reference and the hypothesis differently, documented in the
whisp_urdu repo at `.claude/lums-normalization-notes.md`. On 10,000 sentences the
two sides of their own pipeline produce different strings **41.9% of the time**.

To be fair to that work: their published numbers do reproduce. Their scripts are
all released and correct, one data file is missing from the repository, and
supplying a reconstruction of it recovers their conversational table to a mean
absolute error of 0.046 points. The 5.7 is a property of the protocol, not a
failure to replicate it.

Zero for `eval` is not an achievement, it is a design constraint: a symmetric
protocol has this property by construction. The point is that a protocol can fail
to have it, and one in current use does.

## What each normalizer destroys

Counted against the input, per 10,000 sentences. These are losses of characters
that are phonemic in Urdu.

| normalizer | `ھ` aspiration | `ں` nasal | `ئ ؤ` hamza | `ے` | `آ` | emptied |
|---|---|---|---|---|---|---|
| `urdunorm --mode eval` | 0 | 5 | 35 | 0 | 0 | 0 |
| `urdunorm --mode lums-compat` | 0 | 0 | 0 | 0 | 0 | 0 |
| `urduhack.normalization.normalize` | 0 | 0 | 0 | 0 | 0 | 0 |
| Whisper `BasicTextNormalizer()` | 152 | 153 | 128 | 363 | 117 | 14 |
| Whisper `BasicTextNormalizer(remove_diacritics=True)` | 152 | 153 | **7,126** | 363 | **3,726** | 14 |

The 40 losses under `eval` are the space-repair lexicon doing its job, not damage.
`کیوں کہ` to `کیونکہ` moves the nasal from `ں` to `ن`
because Urdu writes noon ghunna only word-finally, and `لئے` to
`لیے` replaces the hamza because standard orthography does. Both are
explicit, reviewed, whole-word rules, and the test suite requires that every such
loss be attributable to a specific lexicon entry.

Two things worth stating plainly.

**urduhack does not merge do-chashmi heh.** `ھ` U+06BE is its own key in
urduhack's mapping table and appears in no value list. `normalize('بھارت')`
returns `بھارت` unchanged. The most common accusation against Urdu
normalizers does not apply to it, and repeating it would be easy to rebut.

**Whisper's damage is severe and follows from a design choice, not a bug.**

## Whisper's BasicTextNormalizer on Urdu

The reimplementation in `scripts/compare_normalizers.py` is **byte-exact against
`transformers` 5.14.1 on all 10,000 sentences, in both branches, zero
mismatches**, so the numbers below are the real normalizer's behaviour rather than
an approximation of it.

### Default settings turn every harakat into a space

`remove_symbols` maps any character whose Unicode category starts with M, S, or P
to a space. Every Urdu harakat is category `Mn`.

```
مُحَمَّد صَلَّى   ->   م ح م د ص ل ى
```

Two tokens become seven. This is not an implementation accident: the Whisper paper
specifies exactly this for non-English text, in Appendix C, "when the Unicode
category of each character in the NFKC-normalized string starts with M, S, or P".

So on vocalized Urdu, the default normalizer makes WER **worse than doing
nothing**.

### `remove_diacritics=True` destroys hamza and madda

This branch routes through NFKD, which canonically decomposes the precomposed
letters, then deletes the exposed combining mark.

```
آج آئیں آپ      ->   اج ايیں اپ
مسئلہ کے لیے    ->   مسيلہ کے لیے
گئے ہوئے لئے    ->   گيے ہويے ليے
```

7,126 hamza and 3,726 madda destroyed across 10,000 sentences.

`ئ` is the worst case, and worse than a plain deletion. U+0626 decomposes to
**Arabic** yeh U+064A, not Farsi yeh U+06CC, and nothing later unifies them. The
normalizer introduces a character inconsistency inside its own output.

### It deletes parenthesized content

Every one of the 152 aspiration losses in both branches, and all 14 emptied
sentences, comes from this. `re.sub(r"\(([^)]+?)\)", "", s)` removes the span
entirely.

```
بھارت (ایک ملک) ہے   ->   بھارت ہے
```

For an English transcript with `(laughter)` annotations that is reasonable. For an
Urdu reference transcript where parentheses hold spoken words, it deletes them
from the reference.

### It unifies nothing

No letter unification: `ي` / `ی`, `ك` / `ک`, `ه` / `ہ` all stay
distinct. No digit unification: `۲۰۲۵`, `٢٠٢٥`, and `2025` are three
different tokens. No removal of U+200B through U+200F or U+FEFF, all category
`Cf` and unmatched by `\s`. No removal of tatweel U+0640, which is category
`Lm`. And no `.strip()`, so a sentence-final `۔` leaves a trailing space.

### The authors say so themselves

Appendix C:

> A different, language-specific set of transformations would be needed to
> equivalently normalize non-English text, but due to our lack of linguistic
> knowledge to build such normalizers for all languages, we resort to the
> following basic standardization for non-English text

and

> We note that the above is an imperfect solution, and it will sometimes produce
> unintended and unexpected outputs. We do not claim that the text format
> resulting from the above is more "correct" in any measure.

This is not a criticism of Whisper. It is a criticism of the field's habit of
using it for Urdu anyway. The HuggingFace Whisper Event evaluation script, the
source of most third-party non-English Whisper WER on the Hub, calls
`BasicTextNormalizer()` with default arguments for every language.

## urduhack

Version 1.1.1, the only release, 2020-07-06. Last substantive commit 2021-03-16.
The character tables in 1.1.1 and `master` are byte-identical, so nothing about
its normalization has changed in six years.

`urdunorm --mode eval` and urduhack disagree on **49.9%** of the 10,000
sentences.

### It cannot be imported on a current Python

Verified on Python 3.11.15. `pip install urduhack` succeeds. Then:

```
>>> from urduhack.normalization import normalize
ModuleNotFoundError: No module named 'keras.src.engine'
```

`urduhack/__init__.py` imports `.pipeline`, which reaches
`models/ner/predict.py`, which does `from tf2crf import CRF` at module scope,
which imports `tensorflow_addons`, which does
`from keras.src.engine import keras_tensor`. That module was removed in Keras 3.
Importing the normalization submodule directly fails identically, because the
package `__init__` runs first.

So a text normalizer drags in TensorFlow, and the dependency chain is broken. To
measure urduhack at all, `scripts/compare_normalizers.py` stubs `tf2crf` and
`tensorflow_addons` before importing. Those two were enough here; a different
environment may need more stubs, since what is being worked around is a
transitive import chain rather than one bad module. This is precisely why `urdunorm` has zero
runtime dependencies and a hard rule against importing `torch`, `transformers`,
or `datasets`.

### What it leaves behind

Concrete cases from the sample:

| input | urdunorm eval | urduhack |
|---|---|---|
| `سورۃ الحشر` | `سورہ الحشر` | `سورۃ الحشر` (their target, not an omission) |
| `دائرۃ المعارف` | `دائرہ المعارف` | `دائرۃ المعارف` (as above) |
| `جغرافیہ ‎(انگریزی: Geography)‎` | `جغرافیہ انگریزی geography` | unchanged |
| `1،8 ملین` | `1 8 ملین` | `1،8 ملین` |

Row one is a disagreement, not an omission, and it is worth being precise about
because it is a claim about someone else's package. `ۃ` U+06C3 **is** in
urduhack's table, as a target: the entry is `'ۃ': ['ة']`, so urduhack
normalizes the Arabic-loan feminine ending U+0629 *toward* `ۃ`. urdunorm
normalizes `ۃ` onward to `ہ`. Two defensible conventions pointing in
opposite directions, which is exactly the kind of unstated choice this project
exists to surface. It is not that they forgot a character.

The other rows are omissions. The U+200E LRM marks survive, along with the
parentheses and the colon, because `normalize()` does no punctuation or
whitespace work at all. Latin is not lowercased.

### Behavioural differences, itemized

| axis | urduhack | urdunorm |
|---|---|---|
| Diacritics | strips exactly six: U+064B, U+064D, U+064E, U+064F, U+0650, U+0670. Shadda U+0651, sukun U+0652, dammatan U+064C, and every Quranic mark U+06D6-U+06ED survive | strips U+064B-U+0652, U+0670, U+06D6-U+06ED by explicit range, `eval` only |
| Zero-width and bidi | nothing. U+200B, U+200C, U+200D, U+200E, U+200F, U+FEFF all survive. Category `Cf`, so `\s` never matches them | explicit pass. Noise controls deleted; ZWNJ and ZWSP become a space so the space lexicon can decide |
| Unicode normalization | never calls `unicodedata.normalize` | NFC first, always |
| Presentation forms | 142 hand-typed entries, two buckets wrong. See below | per-character NFKC, so there is no table to maintain |
| Punctuation and case | `normalize()` does neither | `eval` does both |
| Digits | folds Arabic-Indic into extended Arabic-Indic and leaves ASCII alone, so one string can carry two digit systems | folds all three onto one, `eval` only |
| Space repair | `WORDS_SPACE` has 3,349 pairs applied by bare `str.replace` with no boundary check, and is dead code: nothing outside the tests imports it and it is absent from `tokenization.__all__` | boundary-anchored, reviewable TSV, property-tested |
| Combining sequences | handles three by `str.replace`. Decomposed waw+hamza and yeh+hamza stay decomposed and never become `ؤ` or `ئ` | explicit compose table covering the Urdu cases NFC cannot reach |
| Dependencies | TensorFlow, transitively, and broken on Python 3.11 | none |

### Its presentation-form table has two wrong buckets

The table is hand-typed rather than derived from NFKC, and two entries are wrong:

* `'ھ': [..., 'ﻬ', 'ﻫ', ...]` includes U+FEEB and U+FEEC, which Unicode
  defines as the initial and medial presentation forms of U+0647 Arabic **heh**.
  `NFKC(U+FEEC) == U+0647`. So legacy text **gains false aspiration**:
  `مہمان` written in presentation forms comes out as `مھمان`.
* `'ے': [..., 'ﻳ', 'ﻴ']` includes U+FEF3 and U+FEF4, the initial and medial
  forms of U+064A yeh. Since barree yeh only occurs word-finally, every medial
  yeh in legacy text is corrupted: `میں` comes out as `مےں`.

Both are cases NFKC gets right for free. That is the argument for our design: run
NFC and one tested presentation-form pass rather than hand-maintaining 142
entries.

### Its dead space-repair list would fire mid-word

`WORDS_SPACE` has 230 keys of four characters or fewer, applied without boundary
checks, so `کارکردگی` becomes `کار کردگی`. 14 keys never produce
their declared expansion because an earlier key shadows them. Measured
independently: a naive substring count of `لیے` over the ITU segmentation
corpus returns 1,307 instead of 1,304, wrongly absorbing `خلیے` ("cell")
and `ڈالیے` ("put").

This is why `urdunorm` matches whole tokens and tests
`اسکاٹ لینڈ` explicitly.

### Live open issues

Issue #145 (2021-08-15, labelled bug, maintainer acknowledged, never fixed):
`سمیت29` is not normalized, and `چیئرمین` and `نوجوان` are
broken into multiple words. Issue #141: U+FDF2 Arabic ligature Allah is not
normalized.

## eval versus lums-compat: our own two columns

The two protocols we report every number under disagree on **29.2%** of
sentences, and 1,959 of those disagreements are a different token count, which
means a different WER denominator.

| | `eval` | `lums-compat` |
|---|---|---|
| tokens | 210,626 | 212,463 |
| types | 17,653 | 19,136 |

That gap is the result, not a bug. It is what "Urdu WER is not a well-defined
quantity" looks like when you hold the model, the audio, and the reference fixed
and change only the protocol.

Space repair fires 72 times across the 10,000 sentences: 39 conjunction, 30
yeh-hamza, 2 compound, 1 postposition. That is low, because the lexicon is
deliberately small and because Wikipedia is bot-cleaned and prescriptive-leaning,
so it understates joined and hamza variants. Measured elsewhere, the CRULP
19.3M-word news corpus has `لئے` 66,765 against `لیے` 19,820, the
opposite ratio to Wikipedia, plus 30,164 tokens of joined `کیلئے`. The
firing rate on real ASR transcripts will be higher, and the lexicon direction has
to be re-measured on our own data before release.

## Where this leaves the four options

`urdunorm --mode eval` is the only one of the four that is symmetric, unifies Urdu
letter variants, handles zero-width controls, folds presentation forms correctly,
repairs spaces with boundary-anchored rules, imports on a current Python, and has
no runtime dependencies.

Whisper's normalizer is the field's default for Urdu and its authors explicitly
disclaim it for this use. urduhack does not merge aspiration, which is to its
credit, but it does no punctuation, case, whitespace, or Unicode normalization,
has two wrong presentation-form buckets, and cannot be imported. The WER We Stand
protocol reproduces cleanly but charges a perfect model 5.7 points.

## Caveats

The sample is Urdu Wikipedia, which is copy-edited and prescriptive-leaning. It
under-represents the joined and hamza spellings that space repair exists to fix,
so the 72 firings are a lower bound on what will happen to real ASR transcripts.
Every number here should be re-measured on `data/train/manifests` and on the
held-out sets once they exist.

The urduhack measurement required stubbing two TensorFlow modules to get the
package to import. The stubs touch only the NER model, never the normalization
tables, but it is a modification and it is stated here rather than buried.

The space-repair lexicon and the Urdu number tables have not been reviewed by a
native speaker. See `docs/data-review.md`.
