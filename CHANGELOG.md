# Changelog

## 0.1.0, 2026-08-09

First release.

- Three normalization modes: `eval`, `display`, `lums-compat`. Protocols are
  frozen dataclasses, so an ablation is a field override and is reportable.
- `wer`, `cer` and `score` normalize both sides under a named mode and record
  which protocol produced the number. No WER dependency; parity with `jiwer` is
  tested where it is installed.
- Character rules preserve the contrasts Urdu normalizers usually merge. The
  package refuses to import if a rule table would map a preserved character away.
- Space repair matches whole tokens, never substrings.
- `urdunorm.lums` reproduces the WER We Stand (COLING 2025) preprocessing,
  including its asymmetry, for validating an eval harness against their table.
- Rules live in reviewable TSVs. Grounded in the CLE Urdu Word List, 127k words
  of Pakistani news, and the Rekhta Dictionary. See `docs/grounding.md`.
- `numbers_to_words` ships switched off in every mode until the number tables
  have a native-speaker sign-off.
