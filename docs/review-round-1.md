# Review round 1

One annotator, 2026-08. 20 of 171 items answered, all in section 1 plus three
numbers. He said up front that he was not confident and asked for his answers to
be checked against grounded sources. That was the right call, and doing it
changed the outcome twice.

## The verdicts do not mean what they say

He marked 13 rules **No**. Read literally that is a rejection of half the
lexicon. Read with his notes, **11 of the 13 are endorsements of our rule**:

| rule | his verdict | his note |
|---|---|---|
| `اگر چہ` to `اگرچہ` | No | "اگرچہ IS CORRECT NOT LEFT" |
| `چوں کہ` to `چونکہ` | No | "RIGHT CORRECT" |
| `بل کہ` to `بلکہ` | No | "SHOULD BE TOGETHER" |
| `تا کہ` to `تاکہ` | No | "SHOULD BE TOGETHER" |
| `جب کہ` to `جبکہ` | No | "SHOULD BE TOGETHER" |
| `کےساتھ` to `کے ساتھ` | No | "SHOULD BE SPACED" |
| `کےخلاف` to `کے خلاف` | No | "SHOULD BE SPACED" |
| `کےبارے` to `کے بارے` | No | "SHOULD BE SPACED" |
| `کےدوران` to `کے دوران` | No | "SPACE" |
| `کےمطابق` to `کے مطابق` | No | "SPACE" |
| `اسلئے` to `اس لیے` | No | "SHOULD BE SPACED, RIGHT" |

In every one of these the note describes our canonical form. He was answering
"is the left-hand spelling correct Urdu?" when the form was asking "is this
rewrite right?". Our canonical is exactly what he says it should be.

The same reading explains the entries he left with no verdict at all but a note:
`حالاں کہ` "MOSTLY AS RIGHT ONE", `خطر ناک` "MOSTLY AS RIGHT",
`اسکا` "SPACE SHOULD BE THERE", `کےبعد` "SPACE". All agreements.

**This is our defect, not his.** The form put "Correct / Wrong" under two
spellings shown side by side and left it to the reader to work out which thing
was being judged. Fixed: each card now states the rewrite as a sentence in
English and Urdu, "wherever we see X we rewrite it as Y, is that right?", the
buttons answer that sentence, and choosing No forces a follow-up asking which
half is wrong. `apply_review.py` also flags any No whose note reads as agreement
instead of acting on it.

## The one real objection

`چاہیئے` to `چاہیے`, "DEPENDS ON GRAMMAR...DIFFERENT IN USE".

Checked: the [Rekhta Dictionary headword is چاہیے](https://www.rekhtadictionary.com/meaning-of-chaahiye),
with no variant listed. He separately marked `چاہئے` to `چاہیے` as **keep**, so
he accepts folding the single-yeh hamza form and objects only to the double-yeh
one. His concern is most likely the number agreement pair, `چاہیے` against
`چاہئیں`, which our lexicon does not touch: no rule mentions `چاہئیں`, and
folding `چاہیئے` cannot turn a plural into a singular.

Kept, with this note. Worth putting to a second reviewer as a direct question
rather than a rule card.

## Numbers: the counting charts are not trustworthy

He marked 0 and 46 correct, and 77 wrong with no correction.

Diffing our table against two independent "Urdu counting 1 to 100" web charts
surfaced four entries where **both** charts disagreed with us. Checking each
against the Rekhta Dictionary headword resolved three of them **in our favour**:

| n | ours | both charts | Rekhta headword | outcome |
|---|---|---|---|---|
| 63 | `ترسٹھ` | `تریسٹھ` | `تِرْسَٹْھ` | ours correct |
| 64 | `چوسٹھ` | `چونسٹھ` | `چَوسٹھ` | ours correct |
| 75 | `پچہتر` | `پچھتر` | `پَچہَتّر` | ours correct |
| 23 | `تیئس` | `تئیس` / `تیئیس` | `تیئِیْس` | **ours wrong, corrected to `تیئیس`** |

The 75 row is the one that matters. Both charts proposed `پچھتر` with
do-chashmi `ھ` where we have heh goal `ہ`. Taking a chart at its word would have
introduced a false aspiration into a number word, in a package whose main claim
is that it does not do that. Rekhta says heh goal.

77 `ستتر` is confirmed by both charts and by the dictionary, so his flag there
was a false alarm.

Net: one genuine correction out of 100, found by cross-checking sources rather
than by the review. The reviewer flagged an entry that was right and missed the
one that was wrong.

## What this round establishes

- Section 1 is in better shape than the raw verdicts suggest. Nothing was
  deleted.
- The review form had a defect that would have corrupted every future round.
  Fixed before sending it to anyone else.
- Counting charts are not usable as a source. `numbers_units.tsv` now says so in
  its header, and names the dictionary headwords used.
- 116 of 136 shipped rules are still unreviewed, so `numbers_to_words` stays off.

## For the next reviewer

Ask these directly, they are worth more than another pass over the cards:

1. `چاہیے` against `چاہئے` against `چاہیئے`. Is folding all three onto
   `چاہیے` ever wrong?
2. `کیجیے` against `کیجئے`, and the same for `دیجیے` and `لیجیے`.
   [Rekhta lists both spellings](https://www.rekhtadictionary.com/meaning-of-kiijiye),
   so prescription and usage genuinely differ here.
3. `چناں چہ`. Annotator 1 said "NO ONE WRITES LEFT". If nobody writes it the rule
   is dead weight and can go.
4. Numbers 50 to 99, against a dictionary rather than a chart.
