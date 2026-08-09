# Data review checklist

For a native Urdu speaker reviewing the rule files. You do not need to read any
Python.

**The easiest way to do this is the review page**, which lists all 171 items with
a Correct / Wrong / Not sure button on each and copies your answers out as text
at the end:

    https://claude.ai/code/artifact/bb660f9a-bf8b-47a9-97ad-835da5f70d01

It is also a plain file at `docs/review.html`. **No hosting needed**: email the
file, the reviewer double-clicks it, it opens in their browser and works with the
network off. When they press *Save my answers* they get
`urdu-review-answers.txt` in their Downloads folder, and they email that back.
They never need to send the HTML back, and browsers could not save into it
anyway.

That answers file is both readable and machine-readable: the table at the top is
for humans, and a `#DATA` line at the bottom lets the reviewer load their own
file back in to resume, and lets us ingest it with

    python scripts/apply_review.py urdu-review-answers.txt

which reports the edits the review implies and changes nothing on its own.

Regenerate the page from the current rule files with:

    python scripts/build_review_page.py --out docs/review.html

Where human review has not reached, the rules are grounded in sources instead:
the CLE Urdu Word List from UET Lahore, 127k words of Pakistani news, and the
Rekhta Dictionary. See [grounding.md](grounding.md) for which source settled
what, and [review-round-1.md](review-round-1.md) for the first human round.

The rest of this document is the same material for anyone who would rather edit
the TSVs directly.

Three files, all under `src/urdunorm/data/`, all tab-separated:

| File | What it decides |
|---|---|
| `space_merges.tsv` | which spellings of the same phrase are folded together |
| `numbers_units.tsv` | the Urdu words for 0 to 99 |
| `numbers_scales.tsv` | سو، ہزار، لاکھ، کروڑ and friends |

Why this matters: these files change every word error rate the project reports.
A wrong entry does not crash anything. It quietly makes a model look better or
worse than it is. Deleting a row you are unsure about is always safe. Leaving a
row you are unsure about is not.

## Editing rules

- Fields are separated by a single tab, never a comma. Urdu text contains `،`
  and a comma-separated file would be ambiguous.
- Lines starting with `#` are comments.
- The last column is a free-text note. You can leave it off entirely.
- Do not add trailing spaces inside a field. A space is data in these files.

The package refuses to load a malformed file and says which line is wrong, so a
mistake in editing will not slip through silently.

## Reviewing `space_merges.tsv`

Each row says: when you see `variant`, treat it as `canonical`.

```
کیلئے	کے لیے	compound
اسکا	اس کا	postposition
کیوں کہ	کیونکہ	conjunction
```

For each row, three questions:

1. **Are both spellings real?** Do people actually write the variant? If nobody
   writes it, the row is dead weight; delete it.
2. **Is `canonical` the correct modern spelling?** This is the one the project
   folds everything onto. It is not always the split form:
   `کے لیے` is split, `کیونکہ` is joined. The criterion is correct
   orthography, not consistency of shape.
3. **Do the two spellings mean the same thing in every context?** If there is any
   sentence where the variant is a different word, delete the row. The rule fires
   everywhere and cannot check context.

### Question 3 is the one that bites

The rule matches whole words only, so `اسکاٹ لینڈ` is safe from the
`اسکا` rule: `اسکاٹ` is a different word. But a row like
`ہاں → ہان` would be wrong in every sentence, and a row like
`بھار → بہار` would silently destroy a distinction. The tests catch those
two specific cases. They cannot catch a subtler one.

### Known contested entries

These are the rows we are least sure of. Please rule on them:

- `چاہئے → چاہیے`. Which spelling do you consider standard?
- `کیجئے → کیجیے`, `دیجئے → دیجیے`, `لیجئے → لیجیے`. Same
  question.
- `لئے → لیے`. This is one rule covering both `کے لئے` and
  `اس لئے`. Is `لیے` always right, or is there a context where
  `لئے` is correct and should be kept?
- `جب کہ → جبکہ`. We picked the joined form as standard. Do you agree, or
  should it be the other direction?
- `حالاں کہ → حالانکہ`. Same question, and note the `ں` becomes
  `ن` because Urdu writes noon ghunna only at the end of a word. Is that
  right?
- `سیجئے → سیجیے`. Is `سیجیے` even a word we should list?

### What is missing

The list is a seed, not a survey. Categories we expect to be incomplete:

- pronouns fused to postpositions beyond اس، ان، جس، جن، کس
- `کے` and `کی` fused to a following noun, beyond the handful listed
- Persian ezafe constructions
- English loanword compounds
- honorifics and titles

If you know a variant pair that belongs, add a row. Correctness matters far more
than coverage: twenty rows you are certain of beat two hundred guesses.

## Reviewing `numbers_units.tsv`

The Urdu words for 0 to 99, all 100 listed because Urdu numerals are irregular
and cannot be generated by a rule.

This table has **not been checked by anyone**, and the range 50 to 99 is where we
expect mistakes. Please read every line.

Two known choices worth ruling on:

- 6 is written `چھ`. Some write `چھے`. Which should be canonical, and
  should the other be added to `space_merges.tsv` so both fold together?
- 26 is written `چھبیس`. Please confirm the spelling.

Until this file is signed off, spelling numbers out is switched off in every
mode, so nothing in the project depends on it yet.

## Reviewing `numbers_scales.tsv`

Short file. The thing to check is that the scale system is South Asian:
`لاکھ` is 100,000 and `کروڑ` is 10,000,000. If those were treated as
million and billion, every large number would be wrong.

Also worth confirming: `اعشاریہ` for the decimal point, and
`منفی` for a negative sign.

## When you are done

Tell us which files you reviewed and what you changed. If you signed off on the
number tables, say so explicitly, because that is what unlocks
`numbers_to_words`.
