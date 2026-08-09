# Contributing

## The one rule that matters

Never merge Urdu characters that are phonemically distinct. Above all,
`ھ` U+06BE do-chashmi heh must never become `ہ` U+06C1 heh goal, and
`ں` U+06BA noon ghunna must never become `ن`.

A normalizer that makes either merge reports a *lower* word error rate, because
it has destroyed the information that would have shown the error. It looks like
an improvement. The test suite has guards for both, and the package refuses to
import if a mapping table would break them. If a change of yours trips those
guards, the guard is almost certainly right.

## Reviewing the Urdu rules, without writing code

Most of what needs checking is not code. The spelling rules and number words live
in tab-separated files under `src/urdunorm/data/`, one rule per line.

The easiest way is `docs/review.html`. Open it in a browser, mark each rule
correct or wrong, and press "Save my answers". It works offline and needs no
install. `docs/data-review.md` explains what each file decides.

Corrections to Urdu orthography are the most valuable contribution this project
can receive, and you do not need to be a programmer to make one.

## Changing a rule

Rules are data, so a change is a line in a TSV, not a patch to a Python file.

- Say what evidence you have. A dictionary headword, a corpus count, or a
  prescriptive source beats an opinion. `docs/grounding.md` shows the standard.
- Prefer deleting a rule you doubt over keeping it. A wrong rule does not crash
  anything; it quietly changes every number the package produces.
- The loader rejects a malformed file and names the line, so a bad edit will not
  slip through.

## Changing code

```bash
uv sync --all-groups
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

All four must pass. CI runs them on Python 3.9 through 3.13.

- Every character rule needs a test using a real Urdu word, not a synthetic
  string. A rule that only works on `"aXb"` is not a rule about Urdu.
- The package has no runtime dependencies and that is a feature, not an accident.
  A pull request adding one needs to argue for it first.
- If you change what a protocol does, say so in `CHANGELOG.md`. Someone's
  published number depends on it.

## Reporting a problem

Open an issue at <https://github.com/hunzed/urdunorm/issues>. For a wrong
normalization, the most useful report is the input, what you got, what you
expected, and the mode you used:

```python
from urdunorm import normalize

normalize("...", mode="eval")
```

## Licence

Apache-2.0. Contributions are accepted under the same licence.
