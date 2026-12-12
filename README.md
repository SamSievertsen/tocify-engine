# tocify engine

The shared code behind everyone's weekly research digest. People do not use this
repository directly. They copy [tocify-template](https://github.com/SamSievertsen/tocify-template),
which holds only their settings and three short workflows that call this engine.

**Setting up a digest?** Go to the template. Its README is the step-by-step guide.

---

## How it fits together

```
their repo (from the template)              this repo (the engine)
  my-digest.md          settings              tocify/        the Python package
  digest.md             latest output         run.py         command line the workflows call
  .github/workflows/                          catalog/       feeds proven to work from GitHub
    weekly-digest.yml ──uses──► run-digest.yml      digest, save, build site, publish, report
    setup-check.yml   ──uses──► setup-check.yml     green/red checklist
    draft-settings.yml──uses──► draft-settings.yml  AI drafts settings, opens a PR
```

People pin to `@v1`. Moving the `v1` tag ships a change to everyone on their next run.
Nobody else edits code, and nobody has to merge anything.

| Piece | What it does |
|---|---|
| `tocify/settings.py` | Reads `my-digest.md`. Forgiving Markdown, plain-English errors with line numbers |
| `tocify/pipeline.py` | Fetch feeds and PubMed, dedupe, prefilter, AI triage, render `digest.md` |
| `tocify/llm.py` | OpenRouter client, live discovery of free models, fallback across models |
| `tocify/draft.py` | Draft my settings. The AI proposes; PubMed verifies every journal and search |
| `tocify/check.py` | Setup check. Key, Pages, permissions, visibility, settings, sources, models |
| `tocify/site.py` | Builds the Quarto site from settings, so no one's repo carries site files |
| `tocify/prompt_template.txt` | The scoring rubric, with each person's sections and priorities slotted in |
| `catalog/feeds.txt` | Feeds confirmed to work from GitHub. Draft only adds feeds from here |
| `examples/` | The template's starter file, and Sam's settings as a full worked example |

---

## Releasing a change

The rule: **your own digest tries every change first.** Sam's digest repo calls `@main`;
everyone else calls `@v1`.

1. Push the change to `main`. The **Tests** workflow must pass (green check on the commit).
2. In your own digest repo, run **Weekly digest**. It uses `main`. Check the site looks right.
3. Promote it to everyone:

   ```
   git tag -f v1
   git push -f origin v1
   ```

**Undo a bad release** by pointing `v1` back at the last good commit:

```
git tag -f v1 <last-good-commit>
git push -f origin v1
```

Breaking changes to the settings format, or to the workflow inputs the template passes, go
to a new tag (`v2`) instead, with a note to everyone on how to switch.

### Your canary setup

In your own digest repo, `.github/workflows/weekly-digest.yml` differs from the template in
two places:

```yaml
    uses: SamSievertsen/tocify-engine/.github/workflows/run-digest.yml@main
    with:
      engine_ref: main
```

Both must say `main`. The first picks the workflow file, the second the Python code.

---

## Maintaining the feed catalog

Add a feed to `catalog/feeds.txt` only after it has returned papers in a real digest run
from GitHub. Several publishers block GitHub's servers (Wiley, Taylor & Francis, Springer,
psychiatryonline.org, journal-branded Elsevier sites). Those journals still work through
PubMed when listed under `## Journals`. For Elsevier titles,
`https://rss.sciencedirect.com/publication/science/{ISSN}` works where the branded site does not.

---

## Running it locally

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v          # offline tests, about 6 seconds

python run.py validate --repo path/to/their-repo
python run.py digest   --repo path/to/their-repo --dry-run   # keyword scores, no AI
python run.py models                                         # free models available today

export OPENROUTER_API_KEY=sk-or-v1-...
python run.py digest   --repo path/to/their-repo
```

---

## Design notes worth keeping

- **One job builds and publishes.** Separate workflows once let the site build check out the
  commit before the digest was saved, publishing the previous week's digest.
- **Model discovery.** By November 2026 every pinned free model had been retired. The engine
  now asks OpenRouter at run time which free, schema-capable models exist.
- **Output coercion.** Without strict schema, models return bare arrays or odd wrappers. All
  shapes are coerced, and a batch that still fails is skipped rather than ending the run.
- **Prefilter quotas.** Each section reserves part of the papers sent to the AI. Otherwise a
  keyword list weighted toward one topic starves the other sections.
- **Failure issues.** A failed run opens an issue in the person's repo and closes it on the
  next success. GitHub disables schedules on repos with no activity for 60 days, so silent
  failures must not go unnoticed.

---

Forked from [voytek/tocify](https://github.com/voytek/tocify) by Bradley Voytek, with earlier
work by [Renee (Hui Xin) Ng](https://github.com/nghuixin). The original idea and scaffolding
are theirs. Maintained by Sam Sievertsen.
