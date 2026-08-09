# Where the rules come from

Human review reached its limit at 20 of 171 items, so the rest is grounded in
sources instead. This records which source settled what, and where sources
disagree.

Reproduce any number here with:

```bash
python scripts/fetch_news_corpus.py --out docs/news-ur.txt
python scripts/ground_lexicon.py --corpus docs/news-ur.txt --out docs/grounding-news.json
```

## Sources, and how much each is trusted

| Source | What it is | Used for |
|---|---|---|
| **CLE Urdu Word List** | 149,466 entries, ~144,000 from Urdu Lughat, published by the Center for Language Engineering, UET Lahore | Headword authority. Pakistani. Settles the number table |
| **Pakistani news, 127k words** | BBC Urdu, Jang, Express, Independent Urdu, fetched from the publishers | Frequency and direction. The register our ASR targets |
| **Rekhta Dictionary** | rekhtadictionary.com headwords | Cross-check. Indian and literary, so it loses to CLE where they conflict |
| **ITU segmentation corpus** | 111k tokens, manually annotated, Cohen's kappa 0.98 | Cross-check only. See the warning below |
| **Urdu Wikipedia, 210k tokens** | the sample already used for the normalizer comparison | Cross-check. Bot-cleaned, so it understates joined spellings |

Two sources were tried and rejected.

**`El-chapoo/Urdu-1M-news-text` on HuggingFace is unusable.** A character census
over 771k characters finds **zero** `آ`, zero `ؤ`, zero `ۂ`, and no
punctuation at all. It has been through a cleaner that deleted alef madda
outright, so `اسلام آباد` appears as `اسلام باد`. Any orthographic
frequency measured on it would describe the cleaner, not Urdu. This is why the
corpus here is fetched from publishers.

**General "Urdu counting 1 to 100" web charts are not reliable.** Three
independent ones were checked. They disagree with each other on 13 of 99 entries
and, where two or more agreed against us, the dictionary sided with us more often
than with them. Do not edit `numbers_units.tsv` from a chart.

**The ITU corpus is too clean to settle direction.** It is a translation of Wall
Street Journal copy, edited to a house style. It reports `جب کہ` 78 and
`جبکہ` 0, while Pakistani news reports `جبکہ` 200 against `جب کہ` 4.
Opposite answers from the same question. News wins, because it is the register
we transcribe.

## The number table

All 100 entries of `numbers_units.tsv` and all 8 of `numbers_scales.tsv` are now
CLE headwords. Four were changed to get there:

| n | was | now | why |
|---|---|---|---|
| 23 | `تیئس` | `تئیس` | original was in no source at all |
| 67 | `سڑسٹھ` | `سرسٹھ` | CLE headword |
| 71 | `اکہتر` | `اکھتر` | CLE headword |
| 75 | `پچہتر` | `پچھتر` | CLE headword |

CLE and Rekhta disagree on two of these, systematically rather than randomly:
Rekhta prefers heh goal where CLE prefers do-chashmi (`پَچہَتّر` against
`پچھتر`). CLE wins here because it is the Pakistani source and this is a
Pakistani-speech project. The choice is recorded in the file header so it can be
revisited.

Six numeral pairs where both spellings are CLE headwords are now folded together,
so the choice between them cannot move a WER number: 6, 23, 51, 53, 63, 76.

**Four more were refused by the phonemic guards**, and this is the part worth
keeping:

| n | pair | why refused |
|---|---|---|
| 64 | `چونسٹھ` / `چوسٹھ` | nasal count differs |
| 69 | `انھتر` / `انہتر` | aspiration count differs |
| 71 | `اکہتر` / `اکھتر` | aspiration count differs |
| 75 | `پچہتر` / `پچھتر` | aspiration count differs |

A rule that changes a `ھ` count is the one thing this package refuses to do,
and those are exactly the entries where tidying the table by hand would have
introduced one. The guard caught it. They stay unfolded.

`سڑسٹھ` / `سرسٹھ` is also left unfolded: it crosses retroflex `ڑ`
against plain `ر`, and merging retroflexion is not a habit worth starting for
one numeral.

## The lexicon: every direction checked

Measured on 127k words of Pakistani news, across all 61 shipped rules:

* **zero rules have a minority canonical**
* **zero rules have a canonical that never appears**

Every direction we chose is the majority direction in the register we transcribe.
15 rules fire on this corpus; the rest are for sloppier text than a subedited
newspaper.

The ones that matter most:

| rule | variant | canonical | ratio |
|---|---|---|---|
| `کیلئے` to `کے لیے` | 33 | 545 | 16:1 |
| `جب کہ` to `جبکہ` | 4 | 200 | 50:1 |
| `لئے` to `لیے` | 5 | 627 | 125:1 |
| `کیوں کہ` to `کیونکہ` | 5 | 49 | 10:1 |
| `چاہیئے` to `چاہیے` | 1 | 65 | 65:1 |

`جبکہ` is worth singling out. The one human reviewer said "SHOULD BE
TOGETHER", Pakistani news agrees 50 to 1, and the 1988 املا نامہ agrees.
The ITU corpus is the lone dissenter and it is a copy-edited translation.

`چاہیے` settles the reviewer's only real objection. Pakistani news 65 to 1,
ITU 65 to 0, and it is the Rekhta headword.

## 27 rules promoted from the candidates file

The pronoun-plus-postposition family was parked because the candidates file
warned that some joined forms collide with unrelated CLE headwords: `انکا`
sits in the `انک` "ink" paradigm, `لیکر` is its own headword.

That warning was theoretical, so it was checked against real text. Across 210k
tokens of Urdu Wikipedia, **all 56 occurrences read as pronoun plus
postposition**, with no collision: `انکا ذکر`, `انکا بڑھتا ہوا اصرار`,
and `لیکر` only ever inside `سے لیکر`, which is `سے لے کر`.

So `اس`, `ان`, `جس` and `جن` fused to a postposition were promoted, 27 rules.
Whole-token matching is what keeps this safe, and `اسکاٹ`, `اسکول` and
`اسکیم` are covered by a test.

**`کس` stayed parked.** `کسکو` sits in the `کسک` "pang" paradigm and the
whole family is near-unattested, so promoting it would take a real risk for no
measurable gain. A test now enforces that it stays out.

## Two candidates are backwards, and news proves it

| pair | Urdu Wikipedia | Pakistani news |
|---|---|---|
| `عبداللہ` / `عبد اللہ` | spaced leads 8,572 to 1,652 | joined 9, spaced **0** |
| `وزیراعظم` / `وزیر اعظم` | spaced leads 4,137 to 661 | joined **64**, spaced 42 |

Both are proper nouns and both stay disabled, but the direction in the candidates
file has been corrected: if they are ever enabled, the joined form is canonical
for Pakistani text. Wikipedia gave the opposite answer for both, which is a clean
illustration of why the corpus you measure on is itself a protocol decision.

## Still open

* The polite imperatives. Urdu Wikipedia has `کیجئے` 8 against `کیجیے` 0,
  and Pakistani news has neither in quantity. Prescription is uniform for
  `یے` (CLE, Rekhta, the ur.wikipedia املائی منشور); usage on
  Wikipedia runs the other way for the three highest-frequency verbs. We follow
  prescription. Direction does not affect WER validity, so this is low stakes.
* The verb-plus-auxiliary family. `ہوگا` beats `ہو گا` 82 to 28 in Pakistani
  news, and `جائے گا` beats `جائیگا` 91 to 1. But the family is large
  (`ہوگی`, `ہوں گے`, `کرے گا`) and Durrani and Hussain's 30-speaker survey
  split exactly 15 to 15 on whether `ہوگی` is one word. Promoting two members
  of a large family would be arbitrary. It needs one systematic pass, not two
  rules.
* `چناں چہ` is unattested in all three corpora. The reviewer said "NO ONE
  WRITES LEFT". It is harmless dead weight and can go whenever someone confirms.
* 116 of 136 shipped rules still have no human sign-off. `numbers_to_words`
  stays off.
