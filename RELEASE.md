# Releasing urdunorm

Everything below is prepared. These are the steps only you can do, because they
need your accounts.

## One time

**1. Create the repo and push.**

```bash
cd ~/urdu/urdunorm
git remote add origin git@github.com:hunzed/urdunorm.git
git push -u origin main
```

The repository must be public before Zenodo or JOSS will look at it.

**2. Set up PyPI trusted publishing.** No API token goes in the repo, by design.

At <https://pypi.org/manage/account/publishing/>, add a pending publisher:

| field | value |
|---|---|
| PyPI project name | `urdunorm` |
| Owner | `hunzed` |
| Repository name | `urdunorm` |
| Workflow name | `publish.yml` |
| Environment name | `pypi` |

Then in the GitHub repo, Settings, Environments, create an environment named
`pypi`. The name has to match or the workflow cannot claim the identity token.

`urdunorm` was free on PyPI as of 2026-08-09. Nothing reserves it until the first
upload.

**3. Turn on Zenodo.** Sign in at <https://zenodo.org> with GitHub, then flip the
switch for `hunzed/urdunorm`. Zenodo only sees releases created *after* the
switch is on, so do this before step 4.

## Per release

**4. Tag and release.**

```bash
git tag -a v0.1.0 -m "urdunorm 0.1.0"
git push origin v0.1.0
```

Then create a GitHub Release from that tag. Publishing the release fires
`publish.yml`, which builds, refuses to continue if the built version does not
match the tag, and uploads to PyPI. Zenodo mints a DOI from the same event.

**5. Put the DOI back into the repo.** Zenodo gives you a concept DOI that always
points at the newest version. Add its badge to `README.md` and set the `doi:`
field in `CITATION.cff`. Both are currently missing that field on purpose rather
than carrying a fake one.

## JOSS, after the DOI exists

`paper/paper.md` and `paper/paper.bib` are drafted. Before submitting:

- Fill in your ORCID in `paper/paper.md`. The placeholder zeros are not valid and
  JOSS checks.
- Confirm the affiliation line. It currently reads Qatar Computing Research
  Institute, Hamad Bin Khalifa University.
- Decide co-authors. Anyone who reviews the Urdu rule files has a reasonable
  claim.

Submit at <https://joss.theoj.org/papers/new>. JOSS wants a released version, a
DOI, an OSI licence, and documentation, all of which will be in place.

Two things reviewers will look for, and where they are:

- Automated tests: `.github/workflows/ci.yml`, matrix over Python 3.9 to 3.13.
- Community guidelines: **not written yet.** JOSS requires contributing and
  support guidance. Add `CONTRIBUTING.md` before submitting.

## What is deliberately not done

`numbers_to_words` ships switched off in every mode. The Urdu number tables are
grounded in the CLE word list but have not been signed off by a native speaker.
Turning it on before that sign-off would put unreviewed Urdu into other people's
results.
