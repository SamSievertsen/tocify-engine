"""
Offline tests for the tocify engine. No network, no API key.

Run:  python -m unittest discover -s tests -v
Each test names the failure or requirement it guards.
"""
import json
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tocify import settings as S, llm, pipeline, draft, site, check  # noqa: E402
from tocify.config import env_str  # noqa: E402

STARTER = os.path.join(ROOT, "examples", "starter-my-digest.md")
SAM = os.path.join(ROOT, "examples", "sam-my-digest.md")

MINIMAL = """## Research description
I study outcomes after pediatric traumatic brain injury using prospective cohorts.
## Journals
- Journal of Neurotrauma | J Neurotrauma
## Sections
### Neurotrauma
TBI and concussion in children.
Keywords: concussion, TBI
### Adjacent
Everything nearby.
Keywords: MRI
"""


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def settings():
    return S.parse(MINIMAL)


class FakeClient:
    """Replies are strings or exceptions, consumed one per API call."""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    @property
    def chat(self):
        return types.SimpleNamespace(completions=types.SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append((kw["model"], "response_format" in kw))
        r = self.replies.pop(0) if self.replies else json.dumps({"ranked": []})
        if isinstance(r, Exception):
            raise r
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=r))],
            error=None, model_extra={})


def reset_models(candidates):
    llm._working.update(model=None, schema=None)
    llm._candidates = list(candidates)


ITEM = {"id": "abc", "section": "neurotrauma", "score": 0.8, "why": "w", "tags": ["t"]}


# ---------------------------------------------------------------- settings
class SettingsFile(unittest.TestCase):

    def test_starter_template_asks_for_research_description(self):
        with self.assertRaises(S.SettingsError) as e:
            S.load(STARTER, require_complete=False)
        self.assertTrue(any("Research description" in p for p in e.exception.problems))

    def test_starter_with_description_is_draftable_but_not_runnable(self):
        md = read(STARTER).replace(
            "Replace this paragraph with 3 to 5 sentences describing your research.",
            "I study sleep and mood in adolescents.")
        st = S.parse(md, require_complete=False)
        self.assertEqual(st.journals, [])          # the example journal line is ignored
        with self.assertRaises(S.SettingsError) as e:
            S.parse(md)
        self.assertTrue(any("Draft my settings" in p for p in e.exception.problems))

    def test_sams_migrated_settings_parse(self):
        st = S.load(SAM)
        self.assertEqual([s.min_score for s in st.sections], [0.55, 0.60, 0.65, 0.62])
        self.assertEqual(len(st.feeds), 42)
        self.assertEqual(st.warnings, [])

    def test_round_trip(self):
        st = settings()
        again = S.parse(S.to_markdown(st))
        self.assertEqual(again.section_ids, st.section_ids)
        self.assertEqual(again.journals, st.journals)
        self.assertEqual([s.keywords for s in again.sections], [s.keywords for s in st.sections])

    def test_forgiving_format(self):
        md = MINIMAL.replace("## Journals", "## MUST-READ JOURNALS:").replace(
            "Keywords: concussion, TBI", "- keywords: concussion; TBI")
        st = S.parse(md)
        self.assertEqual(st.sections[0].keywords, ["concussion", "TBI"])

    def test_comments_ignored_and_line_numbers_kept(self):
        md = "<!-- a\nb\nc -->\n## Research description\nReplace this.\n"
        with self.assertRaises(S.SettingsError) as e:
            S.parse(md, require_complete=False)
        self.assertIn("line 4", e.exception.problems[0])

    def test_plain_english_errors(self):
        bad = MINIMAL + "### Neurotrauma\nMinimum score: 2\n"
        with self.assertRaises(S.SettingsError) as e:
            S.parse(bad.replace("Keywords: MRI", "Minimum score: lots"))
        text = " ".join(e.exception.problems)
        self.assertIn("between 0 and 1", text)
        self.assertIn("different title", text)

    def test_unknown_heading_is_a_warning_not_an_error(self):
        st = S.parse(MINIMAL + "## Favourite colour\nblue\n")
        self.assertTrue(st.warnings)

    def test_feed_without_url_is_an_error(self):
        with self.assertRaises(S.SettingsError):
            S.parse(MINIMAL + "## Feeds\n- Some feed | not a url\n")

    def test_keyword_union(self):
        st = S.parse(MINIMAL + "## Keywords\n- concussion\n- recovery\n")
        self.assertEqual(st.all_keywords(), ["concussion", "recovery", "TBI", "MRI"])


# ---------------------------------------------------------------- llm
class ModelOutput(unittest.TestCase):
    """2026-08 and 2026-11: models returned bare arrays in plain-JSON mode and the run
    died with AttributeError: 'list' object has no attribute 'get'."""

    def shape(self, raw):
        return llm.normalize_ranked(llm.extract_json(raw))

    def test_shapes(self):
        cases = [json.dumps([ITEM]), json.dumps({"ranked": [ITEM]}), json.dumps({"results": [ITEM]}),
                 json.dumps(ITEM), "Here:\n" + json.dumps([ITEM]) + "\nDone.",
                 "```json\n" + json.dumps([ITEM]) + "\n```"]
        for raw in cases:
            self.assertEqual(self.shape(raw)["ranked"], [ITEM], raw[:30])

    def test_junk_dropped_or_rejected(self):
        self.assertEqual(self.shape(json.dumps([ITEM, "x", 3]))["ranked"], [ITEM])
        with self.assertRaises(ValueError):
            self.shape(json.dumps(["a", "b"]))
        with self.assertRaises(ValueError):
            llm.extract_json("I cannot help with that.")

    def test_require_object(self):
        with self.assertRaises(ValueError):
            llm.require_object([1, 2])


class ModelChoice(unittest.TestCase):

    def test_schema_mode_on_every_model_first(self):
        reset_models(["dead1", "dead2", "good"])
        c = FakeClient([ValueError("404"), ValueError("404"), json.dumps({"ranked": [ITEM]})])
        llm.complete(c, "p", {})
        self.assertEqual(c.calls, [("dead1", True), ("dead2", True), ("good", True)])

    def test_working_model_reused(self):
        reset_models(["dead", "good"])
        c = FakeClient([ValueError("404"), json.dumps({"ranked": [ITEM]})])
        llm.complete(c, "p", {})
        c.calls.clear()
        llm.complete(c, "p", {})
        self.assertEqual(c.calls, [("good", True)])

    def test_discovery_filters_and_orders(self):
        m = lambda mid, free=True, schema=True, out=("text",), ctx=131072: {
            "id": mid, "pricing": {"prompt": "0" if free else "0.1", "completion": "0"},
            "supported_parameters": ["structured_outputs"] if schema else [],
            "architecture": {"output_modalities": list(out)}, "context_length": ctx}
        cat = [m("v/small-3b:free"), m("v/paid-70b", free=False), m("v/noschema-70b:free", schema=False),
               m("google/lyria-3-pro-preview"), m("v/img-40b:free", out=("image",)),
               m("v/short-90b:free", ctx=8000), m("v/llama-guard-8b:free"), m("openrouter/free"),
               m("v/mid-31b:free"), m("v/big-120b-a12b:free"), m("v/unsized-flash:free")]
        self.assertEqual(llm.rank_free_models(cat),
                         ["v/big-120b-a12b:free", "v/mid-31b:free", "v/unsized-flash:free"])

    def test_size_parsing(self):
        self.assertEqual(llm.model_size_b("nvidia/nemotron-3-super-120b-a12b:free"), 120)
        self.assertEqual(llm.model_size_b("liquid/lfm-3-1.7b:free"), 1.7)
        self.assertIsNone(llm.model_size_b("baidu/ernie-5.5-flash-preview:free"))

    def test_candidates_order(self):
        saved = (llm.MODEL_CHAIN, llm.discover_free_models)
        try:
            llm.MODEL_CHAIN = ["pinned/a:free"]
            llm.discover_free_models = lambda: ["pinned/a:free", "found/x:free"]
            llm._candidates = None
            self.assertEqual(llm.candidate_models(), ["pinned/a:free", "found/x:free", "openrouter/free"])
        finally:
            llm.MODEL_CHAIN, llm.discover_free_models = saved
            llm._candidates = None


# ---------------------------------------------------------------- pipeline
class Triage(unittest.TestCase):

    def items(self, n):
        return [{"id": f"i{k}", "source": "S", "title": f"t{k}", "summary": ""} for k in range(n)]

    def test_regression_bare_array_on_batch_two(self):
        reset_models(["m1"])
        good = json.dumps({"ranked": [ITEM]})
        res = pipeline.triage(FakeClient([good, json.dumps([ITEM]), good]), settings(),
                              self.items(3 * pipeline.BATCH_SIZE))
        self.assertEqual(res["warnings"], [])

    def test_failed_batch_skipped_not_fatal(self):
        reset_models(["m1"])
        good = json.dumps({"ranked": [ITEM]})
        res = pipeline.triage(FakeClient([good, KeyError("x"), KeyError("x"), good]), settings(),
                              self.items(3 * pipeline.BATCH_SIZE))
        self.assertIn("1 of 3", res["warnings"][0])

    def test_all_batches_failing_raises(self):
        reset_models(["m1"])
        with self.assertRaises(RuntimeError):
            pipeline.triage(FakeClient([ValueError("x")] * 50), settings(),
                            self.items(2 * pipeline.BATCH_SIZE))

    def test_unknown_section_goes_to_last(self):
        out = pipeline.consolidate([dict(ITEM, section="nonsense")], settings())
        self.assertEqual(out[0]["section"], "adjacent")

    def test_prompt_has_no_leftover_placeholders(self):
        p = pipeline.build_prompt(settings(), [{"id": "x"}])
        self.assertNotIn("{{", p)
        self.assertIn("neurotrauma, adjacent", p)


class Selection(unittest.TestCase):

    def test_keyword_pattern(self):
        self.assertFalse(pipeline.keyword_pattern("EMA").search("a schema"))
        self.assertTrue(pipeline.keyword_pattern("EMA").search("an ema study"))
        self.assertTrue(pipeline.keyword_pattern("suicid").search("suicidal ideation"))

    def test_prefilter_reserves_each_section(self):
        st = settings()
        items = [{"id": f"c{i}", "title": f"concussion TBI study {i}", "summary": ""} for i in range(300)]
        items += [{"id": f"m{i}", "title": f"MRI study {i}", "summary": ""} for i in range(20)]
        chosen = pipeline.prefilter(items, st, 100)
        self.assertEqual(sum(1 for c in chosen if c["id"].startswith("m")), 20)

    def test_dedupe_merges_subtitle_variant(self):
        a = {"id": "a", "source": "JAMA Network Open", "title": "Preventing Firearm-Related Suicide Deaths Among Youth",
             "link": "https://jama/x", "published_utc": None, "summary": "short"}
        b = {"id": "b", "source": "JAMA Netw Open (PubMed)",
             "title": "Preventing Firearm-Related Suicide Deaths Among Youth-Action Is the Antidote.",
             "link": "https://pubmed/1", "published_utc": None, "summary": "a much longer abstract"}
        out = pipeline.dedupe([a, b])
        self.assertEqual((len(out), out[0]["link"], out[0]["summary"]),
                         (1, "https://jama/x", "a much longer abstract"))

    def test_total_outage_fails_and_leaves_last_digest_alone(self):
        d = tempfile.mkdtemp()
        out = os.path.join(d, "digest.md")
        write(out, "last week's good digest")
        saved = (pipeline.fetch_rss, pipeline.fetch_pubmed)
        try:
            pipeline.fetch_rss = lambda feeds, days: []
            pipeline.fetch_pubmed = lambda searches, days: []
            with self.assertRaises(RuntimeError):
                pipeline.run(settings(), out, dry_run=True)
        finally:
            pipeline.fetch_rss, pipeline.fetch_pubmed = saved
        self.assertEqual(read(out), "last week's good digest")

    def test_journals_become_pubmed_searches(self):
        self.assertEqual(pipeline.sources_for(settings())[0][1], '"J Neurotrauma"[Journal]')

    def test_render_uses_title_and_thresholds(self):
        st = S.parse(MINIMAL.replace("## Journals", "## Title\nKid TBI Digest\n## Journals"))
        it = {"id": "x", "source": "S", "title": "T", "link": "L", "published_utc": None, "summary": ""}
        md = pipeline.render(st, {"ranked": [dict(ITEM, id="x", score=0.59)]}, {"x": it},
                             {"gathered": 1, "scored": 1})
        self.assertTrue(md.startswith("# Kid TBI Digest"))
        self.assertIn("Nothing met the threshold", md)   # 0.59 < default 0.60


# ---------------------------------------------------------------- draft
class Draft(unittest.TestCase):

    CATALOG = [("Pediatric Neurology", "https://rss/pn", ["Pediatr Neurol"]),
               ("medRxiv Pediatrics", "https://rss/mp", [])]

    def run_draft(self, reply, counts):
        st_in = S.parse("## Research description\nI study pediatric TBI.\n## Journals\n"
                        "- Pediatric Neurology\n- Journal of Imaginary Results\n",
                        require_complete=False)
        counter = lambda q: counts.get(q, 0)
        return draft.draft(st_in, client=object(), counter=counter, catalog=self.CATALOG,
                           complete=lambda *a, **k: reply)

    def reply(self):
        return {"title": "Kid TBI Digest", "about": "About.",
                "sections": [{"title": "Neurotrauma", "description": "TBI.", "keywords": ["TBI"]},
                             {"title": "Adjacent", "description": "Near.", "keywords": ["MRI"]}],
                "keywords": ["concussion"], "prioritize": ["prospective"], "deprioritize": ["adults"],
                "journals": [{"name": "Pediatric Neurology", "nlm_abbreviation": "Pediatr Neurol"},
                             {"name": "Journal of Imaginary Results", "nlm_abbreviation": "J Imag Res"}],
                "suggested_journals": [{"name": "Brain Injury", "nlm_abbreviation": "Brain Inj", "reason": "fits"}],
                "pubmed_searches": [{"name": "good", "query": "tbi[tiab]"},
                                    {"name": "empty", "query": "zzz[tiab]"},
                                    {"name": "broad", "query": "child[tiab]"}],
                "catalog_feeds": ["medRxiv Pediatrics", "Made Up Feed"]}

    def test_everything_is_verified(self):
        counts = {'"Pediatr Neurol"[Journal]': 900, '"Brain Inj"[Journal]': 400,
                  "tbi[tiab]": 300, "child[tiab]": 90000}
        st, report, replaced = self.run_draft(self.reply(), counts)
        self.assertEqual(replaced, [])                                    # first draft: nothing replaced
        self.assertEqual(st.journals[0], ("Pediatric Neurology", "Pediatr Neurol"))
        self.assertIn(("Journal of Imaginary Results", "Journal of Imaginary Results"), st.journals)
        self.assertTrue(any("not found in PubMed" in r for r in report))
        self.assertEqual([n for n, _q in st.pubmed], ["good"])           # empty and broad dropped
        self.assertEqual([n for n, _u in st.feeds], ["Pediatric Neurology", "medRxiv Pediatrics"])
        self.assertTrue(any("Brain Injury" in r for r in report))         # suggestion, not added
        self.assertEqual(st.sections[-1].min_score, 0.65)                 # catch-all is stricter
        S.parse(S.to_markdown(st))                                        # and it round-trips

    def test_pr_body_tells_them_what_to_do(self):
        st, report, replaced = self.run_draft(self.reply(), {})
        body = draft.pr_body(st, report, replaced)
        self.assertIn("Merge pull request", body)
        self.assertIn("Nothing changes until you merge", body)
        self.assertNotIn("Heads up", body)

    def test_redraft_warns_before_replacing_custom_sections(self):
        """2026-12-12: re-running Draft on curated settings proposed removing a section the
        owner wanted to keep. The PR must say so up front."""
        st_in = S.parse(MINIMAL)
        st, report, replaced = draft.draft(st_in, client=object(), counter=lambda q: 100,
                                           catalog=self.CATALOG, complete=lambda *a, **k: self.reply())
        self.assertEqual(replaced, ["Neurotrauma", "Adjacent"])
        body = draft.pr_body(st, report, replaced)
        self.assertTrue(body.startswith("> **Heads up"))
        self.assertIn("Close pull", body)


# ---------------------------------------------------------------- site and check
class SiteAndCheck(unittest.TestCase):

    def test_site_files_and_escaping(self):
        st = settings()
        st.title = 'Tricky "quoted": title'
        d = tempfile.mkdtemp()
        out = site.build(d, st, os.path.join(d, "_src"), "https://github.com/a/b")
        self.assertEqual(sorted(os.listdir(out)),
                         ["_quarto.yml", "digest.md", "index.qmd", "interests.md", "interests.qmd"])
        yml = read(os.path.join(out, "_quarto.yml"))
        self.assertIn(json.dumps(st.title), yml)

    def test_check_tells_unstarted_from_broken(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, S.SETTINGS_FILE)
        write(p, read(STARTER))
        ok, _msg, fix, st = check.check_settings(p)
        self.assertFalse(ok)
        self.assertIn("Draft my settings", fix)
        write(p, MINIMAL + "## Feeds\n- bad | nope\n")
        ok, _msg, fix, _st = check.check_settings(p)
        self.assertIn("Fix the lines listed", fix)

    def test_empty_env_var_falls_back_to_default(self):
        os.environ["TOCIFY_TEST_EMPTY"] = ""
        try:
            self.assertEqual(env_str("TOCIFY_TEST_EMPTY", "d"), "d")
        finally:
            del os.environ["TOCIFY_TEST_EMPTY"]


    def test_reusable_workflows_declare_secrets(self):
        # "secrets: inherit" does not cross account boundaries, so lab members' repos pass
        # secrets by name. GitHub rejects a named secret the called workflow doesn't declare.
        wf = os.path.join(ROOT, ".github", "workflows")
        for name in ("run-digest.yml", "setup-check.yml", "draft-settings.yml"):
            text = read(os.path.join(wf, name))
            head = text.split("\njobs:")[0]
            for secret in ("OPENROUTER_API_KEY", "NCBI_API_KEY"):
                self.assertIn("      %s:\n        required: false" % secret, head, name)

if __name__ == "__main__":
    unittest.main()
