"""
Draft my settings: turn a person's research description and journal list into a full
settings file, then open a pull request for them to review.

The model proposes; PubMed verifies. Every journal and every search is checked against
PubMed before it is written, so a hallucinated journal abbreviation or a query with a
syntax error never reaches someone's digest. Feeds come only from a catalog of feeds
that have been confirmed to work from GitHub's servers.
"""
import os
import re
import time

from . import llm
from .pipeline import pubmed_count, journal_term
from .settings import Settings, Section, slugify, to_markdown, parse

CATALOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "catalog", "feeds.txt")
VERY_BROAD = 20000   # PubMed records per year; above this a search is mostly noise

DRAFT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title", "about", "sections", "keywords", "prioritize", "deprioritize",
                 "journals", "suggested_journals", "pubmed_searches", "catalog_feeds"],
    "properties": {
        "title": {"type": "string"},
        "about": {"type": "string"},
        "sections": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["title", "description", "keywords"],
            "properties": {"title": {"type": "string"}, "description": {"type": "string"},
                           "keywords": {"type": "array", "items": {"type": "string"}}}}},
        "keywords": {"type": "array", "items": {"type": "string"}},
        "prioritize": {"type": "array", "items": {"type": "string"}},
        "deprioritize": {"type": "array", "items": {"type": "string"}},
        "journals": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["name", "nlm_abbreviation"],
            "properties": {"name": {"type": "string"}, "nlm_abbreviation": {"type": "string"}}}},
        "suggested_journals": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["name", "nlm_abbreviation", "reason"],
            "properties": {"name": {"type": "string"}, "nlm_abbreviation": {"type": "string"},
                           "reason": {"type": "string"}}}},
        "pubmed_searches": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["name", "query"],
            "properties": {"name": {"type": "string"}, "query": {"type": "string"}}}},
        "catalog_feeds": {"type": "array", "items": {"type": "string"}},
    },
}

PROMPT = """You are helping an academic researcher set up a weekly digest of new papers in
their field. From their description and journal list, draft the settings below. Be
specific to THIS researcher, not generic to the field.

RESEARCH DESCRIPTION:
{narrative}

JOURNALS THEY LISTED:
{journals}

Produce:
- title: a short digest title, 2 to 6 words, e.g. "Pediatric Neurotrauma Digest".
- about: one sentence for the top of their digest page saying what it covers.
- sections: 3 or 4 sections, ordered by priority, most central first. The last section
  should be a broader "adjacent" catch-all for nearby work. Each has a title of 2 to 6
  words, a 1 to 2 sentence description of what belongs there, and 8 to 15 keywords.
  Keywords should be the words that actually appear in titles and abstracts: include
  common abbreviations AND their spelled-out forms. Short word stems are fine
  (e.g. "suicid" matches suicide and suicidal).
- keywords: 10 to 25 extra keywords that cut across sections.
- prioritize: 3 to 7 short phrases for what should push a paper's score up, such as
  populations, designs, methods, or data types they care about.
- deprioritize: 2 to 5 short phrases for what should push a score down.
- journals: for EVERY journal they listed, its exact NLM title abbreviation as used in
  PubMed's [Journal] field (e.g. "Journal of Neurotrauma" -> "J Neurotrauma").
- suggested_journals: up to 5 more journals that clearly fit their description, each with
  NLM abbreviation and a one-line reason. Do not repeat journals they listed.
- pubmed_searches: 3 to 5 PubMed searches, each a short name and a valid PubMed query.
  Use field tags such as [tiab] and [MeSH Terms], quote multi-word phrases, combine
  concepts with AND and synonyms with OR. Each search should be specific enough to
  return dozens to a few hundred papers a year, not thousands.
- catalog_feeds: up to 6 names copied EXACTLY from the list below that would add useful
  coverage, such as relevant preprint servers. Leave it empty if none fit.

FEED CATALOG (choose names only from this list):
{catalog}
"""


def load_catalog(path=CATALOG):
    """[(name, url, [aliases])] from 'Name | URL | alias; alias' lines."""
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = [p.strip() for p in s.split("|")]
            if len(parts) >= 2:
                aliases = [a.strip() for a in parts[2].split(";")] if len(parts) > 2 else []
                out.append((parts[0], parts[1], [a for a in aliases if a]))
    return out


def norm(name):
    s = re.sub(r"[^a-z0-9]+", " ", name.lower())
    return re.sub(r"\b(the|of|and)\b", " ", s).split()


def match_catalog(names, catalog):
    """Catalog feeds whose name or alias matches any of `names`, normalised."""
    wanted = {" ".join(norm(n)) for n in names if n}
    return [(n, u) for n, u, al in catalog
            if " ".join(norm(n)) in wanted or any(" ".join(norm(a)) in wanted for a in al)]


def verify_journal(name, abbrev, counter=None):
    """Return (term, yearly_count) for the first form PubMed recognises, else (None, 0)."""
    counter = counter or pubmed_count
    for term in [abbrev, name]:
        if not term or not term.strip():
            continue
        n = counter(journal_term(term))
        time.sleep(0.35)
        if n > 0:
            return term.strip(), n
    return None, 0


def draft(st_in, client=None, counter=None, catalog=None, complete=None):
    """Return (new Settings, report lines, titles of existing sections being replaced)."""
    counter = counter or pubmed_count
    catalog = load_catalog() if catalog is None else catalog
    complete = complete or llm.complete
    client = client if client is not None else llm.make_client()
    prompt = PROMPT.format(
        narrative=st_in.narrative,
        journals="\n".join(f"- {d}" for d, _t in st_in.journals) or "(none listed)",
        catalog="\n".join(f"- {n}" for n, _u, _a in catalog) or "(empty)")
    print("Asking the AI to draft settings from your description…")
    d = complete(client, prompt, DRAFT_SCHEMA, post=llm.require_object)

    report = []
    st = Settings(narrative=st_in.narrative, lookback_days=st_in.lookback_days)
    st.title = (st_in.title if st_in.title != Settings().title else "") or d.get("title") or st.title
    st.about = st_in.about or d.get("about", "")

    # Sections
    used = set()
    for s in d.get("sections", [])[:6]:
        title = (s.get("title") or "").strip()
        if not title or slugify(title) in used:
            continue
        used.add(slugify(title))
        kws = [k.strip() for k in s.get("keywords", []) if k and k.strip()][:20]
        st.sections.append(Section(slugify(title), title, (s.get("description") or "").strip(),
                                   kws, 0.60, 15))
    if st.sections:
        st.sections[-1].min_score = 0.65   # the catch-all should be stricter
    st.keywords = [k.strip() for k in d.get("keywords", []) if k and k.strip()][:30]
    st.prioritize = [p.strip() for p in d.get("prioritize", []) if p and p.strip()][:8]
    st.deprioritize = [p.strip() for p in d.get("deprioritize", []) if p and p.strip()][:6]

    # Journals: verify every one the person listed.
    print("Checking each journal in PubMed…")
    proposed = {j.get("name", "").strip().lower(): j.get("nlm_abbreviation", "")
                for j in d.get("journals", [])}
    unresolved = []
    for display, term in st_in.journals:
        guess = proposed.get(display.strip().lower(), "")
        explicit = term if term and term != display else ""
        found, n = verify_journal(display, explicit or guess, counter)
        if found:
            st.journals.append((display, found))
            report.append(f"- Journal **{display}**: found in PubMed as `{found}`, "
                          f"about {n:,} papers a year.")
        else:
            st.journals.append((display, display))
            unresolved.append(display)
    for j in unresolved:
        report.append(f"- Journal **{j}**: **not found in PubMed.** Check the spelling, or "
                      f"replace it with the journal's full official name.")

    # Searches: keep only ones PubMed accepts and that are not hopelessly broad.
    print("Checking each PubMed search…")
    names = {n.lower() for n, _q in st_in.pubmed}
    st.pubmed = list(st_in.pubmed)
    for s in d.get("pubmed_searches", [])[:6]:
        name, q = (s.get("name") or "").strip(), (s.get("query") or "").strip()
        if not q or name.lower() in names:
            continue
        n = counter(q)
        time.sleep(0.35)
        if n <= 0:
            report.append(f"- Search *{name}*: dropped, PubMed {'rejected it' if n < 0 else 'found nothing'}.")
        elif n > VERY_BROAD:
            report.append(f"- Search *{name}*: dropped, too broad ({n:,} papers a year).")
        else:
            st.pubmed.append((name, q))
            names.add(name.lower())
            report.append(f"- Search *{name}*: kept, about {n:,} papers a year.")

    # Feeds: the person's own, catalog matches for their journals, and AI picks from the catalog.
    st.feeds = list(st_in.feeds)
    have = {u for _n, u in st.feeds}
    by_name = {n: u for n, u, _a in catalog}
    journal_names = [x for pair in st.journals for x in pair]
    picks = match_catalog(journal_names, catalog)
    picks += [(n, by_name[n]) for n in d.get("catalog_feeds", []) if n in by_name]
    for n, u in picks:
        if u not in have:
            st.feeds.append((n, u))
            have.add(u)
            report.append(f"- Feed **{n}** added from the catalog of tested feeds.")

    # Suggestions go in the PR description only; the person decides.
    sugg = []
    listed = {d_.lower() for d_, _t in st.journals}
    for j in d.get("suggested_journals", [])[:5]:
        name = (j.get("name") or "").strip()
        if not name or name.lower() in listed:
            continue
        found, n = verify_journal(name, j.get("nlm_abbreviation", ""), counter)
        if found:
            sugg.append(f"- {name} | {found}  ({j.get('reason', '').strip()})")
    if sugg:
        report += ["", "**Journals you might also want.** Copy any line into `## Journals` "
                       "(without the part in brackets):", ""] + sugg

    if not st.sections:
        raise RuntimeError("The AI did not return any sections. Run Draft my settings again.")
    parse(to_markdown(st))   # round-trip check: never commit a file the digest can't read
    replaced = [s.title for s in st_in.sections]
    return st, report, replaced


def pr_body(st, report, replaced=()):
    secs = "\n".join(f"- **{s.title}**: {s.description}" for s in st.sections)
    warn = ""
    if replaced:
        warn = ("> **Heads up: this replaces settings you already had.** Your current sections ("
                + ", ".join(replaced) + "), keywords, and priorities would be swapped for the "
                "draft below. If you customized them and want to keep them, click **Close pull "
                "request** at the bottom instead of merging. Your journals, PubMed searches, "
                "and feeds are kept either way.\n\n")
    return f"""{warn}Drafted from your research description. **Nothing changes until you merge this.**

### Sections proposed
{secs}

### What was checked
{chr(10).join(report)}

### What to do
1. Click the **Files changed** tab and read through `my-digest.md`. Rename sections, add or
   remove keywords, anything you like. To edit, click the three dots on the file, then
   **Edit file**, then commit to this same branch.
2. When it looks right, go back to **Conversation** and click **Merge pull request**, then
   **Confirm merge**. If you'd rather keep what you had, click **Close pull request** instead.
3. Open the **Actions** tab, choose **Weekly digest**, and click **Run workflow** to get your
   first digest now instead of waiting for Monday.
"""
