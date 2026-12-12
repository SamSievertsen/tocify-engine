"""
The weekly run: gather new papers, trim to the most promising, have the model score
them against the person's settings, and write digest.md.

    feeds + journals + PubMed searches -> fetch -> dedupe -> prefilter -> triage -> render
"""
import html
import json
import math
import os
import random
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

import feedparser
from dateutil import parser as dtparser

from . import llm
from .config import env_str, env_int, env_float, UA

MAX_ITEMS_PER_FEED = env_int("MAX_ITEMS_PER_FEED", 60)
# Safety valve only. ScienceDirect feeds carry no dates, so their items sort last; a low
# cap here once silently discarded exactly those. The prefilter does the real selection.
MAX_TOTAL_ITEMS = env_int("MAX_TOTAL_ITEMS", 2500)
SUMMARY_MAX_CHARS = env_int("SUMMARY_MAX_CHARS", 500)
PREFILTER_KEEP_TOP = env_int("PREFILTER_KEEP_TOP", 280)
BATCH_SIZE = env_int("BATCH_SIZE", 40)
FEED_TIMEOUT = env_int("FEED_TIMEOUT", 45)
# nature.com and others serve an HTML challenge page when hit in bursts, which looks
# exactly like a dead feed. Interleaving hosts plus this floor avoids that.
HOST_DELAY = env_float("HOST_DELAY", 10.0)
FEED_RETRIES = env_int("FEED_RETRIES", 3)
PUBMED_RETMAX = env_int("PUBMED_RETMAX", 60)
JOURNAL_RETMAX = env_int("JOURNAL_RETMAX", 40)
NCBI_API_KEY = env_str("NCBI_API_KEY")
CONTACT_EMAIL = env_str("CONTACT_EMAIL")
SECTION_SHARE = env_float("SECTION_SHARE", 0.75)   # of the prefilter, split across sections

PROMPT_TEMPLATE = os.path.join(os.path.dirname(__file__), "prompt_template.txt")


# ---------------------------------------------------------------- helpers
def sha1(s):
    import hashlib
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def clean(s, limit=None):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    if limit and len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0] + "…"
    return s


_BOILERPLATE = re.compile(r"(publication date\s*:|source\s*:|author\(s\)\s*:|«|abstract\s*$)", re.I)


def clean_rss_summary(s, limit=None):
    """ScienceDirect and Wiley put 'Publication date... Author(s)...' where an abstract
    should be. Strip it; whatever prose survives is the real abstract."""
    s = clean(s)
    if not s:
        return ""
    if re.match(r"^\s*publication date\s*:", s, re.I):
        tail = re.split(r"author\(s\)\s*:", s, flags=re.I)
        if len(tail) < 2:
            return ""
        sentences = re.split(r"(?<=[.!?])\s+", tail[1])
        s = " ".join(x for x in sentences if len(x) > 80 and x.count(",") < len(x) / 25).strip()
    if _BOILERPLATE.fullmatch(s.strip()):
        return ""
    return clean(s, limit)


def keyword_pattern(kw):
    """Match at a word start always, and at a word end too for short keywords.

    So 'suicid' finds 'suicidal', but 'EMA' does not find 'schema' or 'emaciated'.
    """
    kw = kw.lower().strip()
    tail = r"(?![a-z0-9])" if len(kw) <= 4 else ""
    return re.compile(r"(?<![a-z0-9])" + re.escape(kw) + tail)


# ---------------------------------------------------------------- RSS
def parse_date(entry):
    for attr in ("published_parsed", "updated_parsed"):
        t = getattr(entry, attr, None)
        if t:
            try:
                return datetime(*t[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    for key in ("published", "updated", "created", "dc_date"):
        val = entry.get(key)
        if val:
            try:
                dt = dtparser.parse(val)
                return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            except Exception:
                pass
    return None


_last_hit = {}


def _throttle(url):
    host = urllib.parse.urlparse(url).netloc
    wait = HOST_DELAY - (time.monotonic() - _last_hit.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    _last_hit[host] = time.monotonic()


def http_get(url):
    _throttle(url)
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
        "Accept-Language": "en-US,en;q=0.9",
    })
    return urllib.request.urlopen(req, timeout=FEED_TIMEOUT).read()


def fetch_one_feed(name, url, cutoff):
    out, d = [], None
    for attempt in range(FEED_RETRIES):
        try:
            raw = http_get(url)
        except Exception as e:
            print(f"  ! {name}: fetch failed ({type(e).__name__}: {str(e)[:60]})")
            return out
        d = feedparser.parse(raw)
        if d.entries:
            break
        head = raw[:400].decode("utf-8", "ignore").lower()
        if ("<html" in head or "<!doctype html" in head) and attempt < FEED_RETRIES - 1:
            time.sleep(15 * (attempt + 1) + random.random() * 5)
            continue
        break
    if not d or not d.entries:
        print(f"  ! {name}: 0 entries")
        return out
    kept = 0
    for e in d.entries[:MAX_ITEMS_PER_FEED]:
        title = clean(e.get("title", ""))
        link = (e.get("link") or "").strip()
        if not (title and link):
            continue
        dt = parse_date(e)
        if dt and dt < cutoff:
            continue
        out.append({"id": sha1(f"{title}|{link}"), "source": name, "title": title,
                    "link": link, "published_utc": dt.isoformat() if dt else None,
                    "summary": clean_rss_summary(e.get("summary") or e.get("description") or "",
                                                 SUMMARY_MAX_CHARS)})
        kept += 1
    print(f"  · {name}: {kept} new / {len(d.entries)} in feed")
    return out


def interleave_by_host(feeds):
    """Round-robin across hosts so no host gets a burst of consecutive requests."""
    buckets = {}
    for name, url in feeds:
        buckets.setdefault(urllib.parse.urlparse(url).netloc, []).append((name, url))
    order, queues = [], list(buckets.values())
    while queues:
        for q in list(queues):
            order.append(q.pop(0))
            if not q:
                queues.remove(q)
    return order


def fetch_rss(feeds, lookback_days):
    if not feeds:
        return []
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    print(f"Fetching {len(feeds)} feeds (lookback {lookback_days}d)…")
    items = []
    for name, url in interleave_by_host(feeds):
        items.extend(fetch_one_feed(name, url, cutoff))
    return items


# ---------------------------------------------------------------- PubMed
def eutils(endpoint, params):
    params = dict(params, tool="tocify")
    if CONTACT_EMAIL:
        params["email"] = CONTACT_EMAIL
    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY
    url = (f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/{endpoint}?"
           f"{urllib.parse.urlencode(params)}")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=FEED_TIMEOUT).read()


def pubmed_count(term, days=365):
    """How many PubMed records a query matched in the last `days`. -1 on error."""
    try:
        raw = eutils("esearch.fcgi", {"db": "pubmed", "term": term, "retmode": "json",
                                      "retmax": 0, "reldate": days, "datetype": "edat"})
        res = json.loads(raw).get("esearchresult", {})
        if res.get("errorlist"):
            return -1
        return int(res.get("count", 0))
    except Exception:
        return -1


def journal_term(term):
    return f'"{term.replace(chr(34), "").strip()}"[Journal]'


def parse_pubmed_xml(raw):
    out = []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        print(f"  ! PubMed XML parse failed: {e}")
        return out
    for art in root.findall(".//PubmedArticle"):
        pmid = art.findtext(".//MedlineCitation/PMID")
        title_el = art.find(".//Article/ArticleTitle")
        if pmid is None or title_el is None:
            continue
        title = clean("".join(title_el.itertext()))
        if not title:
            continue
        parts = []
        for ab in art.findall(".//Article/Abstract/AbstractText"):
            text = "".join(ab.itertext()).strip()
            if text:
                label = (ab.get("Label") or "").strip()
                parts.append(f"{label}: {text}" if label else text)
        journal = (art.findtext(".//Journal/ISOAbbreviation")
                   or art.findtext(".//Journal/Title") or "PubMed")
        pub = None
        y = art.findtext(".//Article/ArticleDate/Year") or art.findtext(".//JournalIssue/PubDate/Year")
        m = (art.findtext(".//Article/ArticleDate/Month")
             or art.findtext(".//JournalIssue/PubDate/Month") or "1")
        dd = art.findtext(".//Article/ArticleDate/Day") or "1"
        if y:
            try:
                pub = dtparser.parse(f"{y}-{m}-{dd}").replace(tzinfo=timezone.utc).isoformat()
            except Exception:
                pass
        link = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
        out.append({"id": sha1(f"{title}|{link}"), "source": f"{journal} (PubMed)",
                    "title": title, "link": link, "published_utc": pub,
                    "summary": clean(" ".join(parts), SUMMARY_MAX_CHARS)})
    return out


def fetch_pubmed(searches, lookback_days):
    """searches: [(label, query, retmax)]."""
    if not searches:
        return []
    print(f"Querying PubMed ({len(searches)} searches, last {lookback_days}d)…")
    items = []
    for label, query, retmax in searches:
        try:
            raw = eutils("esearch.fcgi", {"db": "pubmed", "term": query, "retmode": "json",
                                          "retmax": retmax, "reldate": lookback_days,
                                          "datetype": "edat"})
            ids = json.loads(raw).get("esearchresult", {}).get("idlist", [])
            if not ids:
                print(f"  · {label}: 0 hits")
                continue
            time.sleep(0.4)
            got = parse_pubmed_xml(eutils("efetch.fcgi", {"db": "pubmed", "id": ",".join(ids),
                                                          "retmode": "xml"}))
            items.extend(got)
            print(f"  · {label}: {len(got)} hits ({sum(1 for g in got if g['summary'])} with abstracts)")
            time.sleep(0.4)
        except Exception as e:
            print(f"  ! {label}: PubMed failed ({type(e).__name__}: {str(e)[:70]})")
    return items


# ---------------------------------------------------------------- dedupe
def title_key(title):
    """A 40-character normalised prefix. PubMed keeps subtitles that publisher feeds
    drop, so whole-title matching missed duplicates."""
    return re.sub(r"[^a-z0-9]+", "", title.lower())[:40]


def merge_records(a, b):
    pa, pb = "(PubMed)" in a["source"], "(PubMed)" in b["source"]
    primary, other = (b, a) if (pa and not pb) else (a, b)
    merged = dict(primary)
    if len(other.get("summary") or "") > len(merged.get("summary") or ""):
        merged["summary"] = other["summary"]
    merged["published_utc"] = merged.get("published_utc") or other.get("published_utc")
    if pa != pb:
        merged["source"] = f"{primary['source']} / PubMed"
    return merged


def dedupe(items):
    by_id, by_title = {}, {}
    for it in items:
        if it["id"] in by_id:
            continue
        key = title_key(it["title"])
        if key in by_title:
            prev = by_title[key]
            merged = merge_records(prev, it)
            by_id.pop(prev["id"], None)
            by_id[merged["id"]] = merged
            by_title[key] = merged
            continue
        by_id[it["id"]] = it
        by_title[key] = it
    out = sorted(by_id.values(), key=lambda x: x["published_utc"] or "", reverse=True)
    return out[:MAX_TOTAL_ITEMS]


# ---------------------------------------------------------------- prefilter
JUNK = re.compile(
    r"^(correction|corrigend|erratum|errata|retraction|editorial|error in|"
    r"author correction|publisher correction|in this issue|this month in|masthead|"
    r"issue information|book review|table of contents|front matter|back matter|"
    r"acknowledg|highlights|cover image|editor'?s? (choice|pick))", re.I)


def keyword_hits(it, patterns):
    text = (it.get("title", "") + " " + it.get("summary", "")).lower()
    return sum(1 for p in patterns if p.search(text))


def prefilter(items, settings, keep_top):
    """Reserve a share of the budget per section, then fill the rest by keyword rank.

    Without the reservation, a keyword list weighted toward one topic sends almost
    nothing from the other sections to the model and they come back empty.
    """
    live = [it for it in items if not JUNK.match(it["title"])]
    if len(items) != len(live):
        print(f"Dropped {len(items) - len(live)} editorial/correction items")
    pats = [keyword_pattern(k) for k in settings.all_keywords()]
    scored = sorted(((keyword_hits(it, pats), it) for it in live), key=lambda p: p[0], reverse=True)
    chosen, seen = [], set()

    def take(pool, n):
        got = 0
        for it in pool:
            if got >= n:
                break
            if it["id"] not in seen:
                seen.add(it["id"])
                chosen.append(it)
                got += 1
        return got

    with_kw = [s for s in settings.sections if s.keywords]
    share = int(keep_top * SECTION_SHARE / max(1, len(with_kw)))
    for s in with_kw:
        sp = [keyword_pattern(k) for k in s.keywords]
        pool = [it for _h, it in scored if keyword_hits(it, sp)]
        n = take(pool, share)
        print(f"  prefilter: '{s.title}' reserved {n}/{share} ({len(pool)} candidates)")
    take([it for _h, it in scored], keep_top - len(chosen))
    return chosen[:keep_top]


# ---------------------------------------------------------------- triage
def triage_schema(settings):
    return {
        "type": "object", "additionalProperties": False, "required": ["ranked"],
        "properties": {"ranked": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "section", "score", "why", "tags"],
            "properties": {
                "id": {"type": "string"},
                "section": {"type": "string", "enum": settings.section_ids},
                "score": {"type": "number"},
                "why": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            }}}},
    }


def build_prompt(settings, lean_items):
    with open(PROMPT_TEMPLATE, encoding="utf-8") as f:
        t = f.read()
    sections = "\n".join(f"- {s.id}. {s.title}." + (f" {s.description}" if s.description else "")
                         for s in settings.sections)
    bullets = lambda xs: "\n".join(f"- {x}" for x in xs) if xs else "- (none listed)"
    return (t.replace("{{SECTION_IDS}}", ", ".join(settings.section_ids))
             .replace("{{SECTIONS}}", sections)
             .replace("{{PRIORITIZE}}", bullets(settings.prioritize))
             .replace("{{DEPRIORITIZE}}", bullets(settings.deprioritize))
             .replace("{{NARRATIVE}}", settings.narrative)
             .replace("{{KEYWORDS}}", json.dumps(settings.all_keywords(), ensure_ascii=False))
             .replace("{{ITEMS}}", json.dumps(lean_items, ensure_ascii=False)))


def triage(client, settings, items):
    schema = triage_schema(settings)
    total = math.ceil(len(items) / BATCH_SIZE)
    ranked, warnings, failed = [], [], 0
    for i in range(0, len(items), BATCH_SIZE):
        batch, n = items[i:i + BATCH_SIZE], i // BATCH_SIZE + 1
        print(f"  Triage batch {n}/{total} ({len(batch)} items)")
        lean = [{"id": it["id"], "source": it["source"], "title": it["title"],
                 "summary": it["summary"][:SUMMARY_MAX_CHARS]} for it in batch]
        try:
            res = llm.complete(client, build_prompt(settings, lean), schema)
        except Exception as e:
            failed += 1
            print(f"    ! batch {n} failed, skipping: {e}")
            continue
        ranked.extend(res.get("ranked", []))
    if total and failed == total:
        raise RuntimeError(f"All {total} triage batches failed. The AI service may be down, "
                           f"or your OpenRouter key may have hit its daily limit.")
    if failed:
        warnings.append(f"{failed} of {total} scoring batches failed this week, so about "
                        f"{failed * BATCH_SIZE} papers were not scored.")
    return {"warnings": warnings, "ranked": consolidate(ranked, settings)}


def consolidate(ranked, settings):
    best, ids = {}, set(settings.section_ids)
    for r in ranked:
        rid = r.get("id")
        if not rid:
            continue
        try:
            r["score"] = float(r.get("score", 0))
        except (TypeError, ValueError):
            r["score"] = 0.0
        if r.get("section") not in ids:
            r["section"] = settings.section_ids[-1]
        if rid not in best or r["score"] > best[rid]["score"]:
            best[rid] = r
    return list(best.values())


def dry_run_triage(settings, items):
    pats = [keyword_pattern(k) for k in settings.all_keywords()]
    sec_pats = [(s.id, [keyword_pattern(k) for k in s.keywords]) for s in settings.sections]
    ranked = []
    for it in items:
        text = (it["title"] + " " + it["summary"]).lower()
        sec = next((sid for sid, ps in sec_pats if any(p.search(text) for p in ps)),
                   settings.section_ids[-1])
        h = keyword_hits(it, pats)
        ranked.append({"id": it["id"], "section": sec, "score": round(min(0.99, 0.30 + 0.12 * h), 2),
                       "why": f"Practice run: scored by keyword matches only ({h}). No AI was used.",
                       "tags": ["practice-run"]})
    return {"warnings": ["Practice run. Scores are keyword counts, not AI judgements."],
            "ranked": ranked}


# ---------------------------------------------------------------- render
def render(settings, result, items_by_id, stats):
    week_of = datetime.now(timezone.utc).date().isoformat()
    buckets = {s.id: [] for s in settings.sections}
    for r in result.get("ranked", []):
        if r["id"] in items_by_id and r["section"] in buckets:
            buckets[r["section"]].append(r)
    kept = {s.id: [r for r in sorted(buckets[s.id], key=lambda x: x["score"], reverse=True)
                   if r["score"] >= s.min_score][:s.max_items] for s in settings.sections}
    total = sum(len(v) for v in kept.values())
    kept_items = [items_by_id[r["id"]] for v in kept.values() for r in v]
    with_abs = sum(1 for it in kept_items if it.get("summary"))
    sources = len({it["source"].replace(" / PubMed", "") for it in kept_items})

    about = settings.about or ("New papers gathered automatically each week and ranked "
                               "against the [interests](interests.html) behind this digest.")
    L = [f"# {settings.title}", "", f"*Week of {week_of}*", "",
         about + " Scores are an AI model's judgement from the title and abstract only, "
                 "so read them as triage and not as appraisal.", ""]
    for w in result.get("warnings", []):
        L += [f"> {w}", ""]
    L += ["| Section | Kept | Threshold |", "|---|---:|---:|"]
    L += [f"| {s.title} | {len(kept[s.id])} | ≥ {s.min_score:.2f} |" for s in settings.sections]
    L += ["", f"*{total} kept from {stats['scored']} scored, out of {stats['gathered']} papers "
              f"gathered in the last {settings.lookback_days} days. {sources} sources; "
              f"{with_abs} of {total} include an abstract.*", "", "---", ""]
    if not total:
        return "\n".join(L + ["_Nothing met the threshold this week._", ""])
    for s in settings.sections:
        if not kept[s.id]:
            continue
        L += [f"## {s.title}", ""]
        for r in kept[s.id]:
            it = items_by_id[r["id"]]
            meta = [f"*{it['source']}*", f"**{r['score']:.2f}**"]
            if it.get("published_utc"):
                meta.append(it["published_utc"][:10])
            L += [f"### [{it['title']}]({it['link']})", "", " · ".join(meta), ""]
            if r.get("tags"):
                L += ["`" + "` `".join(str(t) for t in r["tags"][:6]) + "`", ""]
            L += [clean(r.get("why", "")), ""]
            if it.get("summary"):
                L += ["<details><summary>Abstract snippet</summary>", "", it["summary"], "",
                      "</details>", ""]
        L += ["---", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- run
def sources_for(settings):
    searches = [(f"Journal: {disp}", journal_term(term), JOURNAL_RETMAX)
                for disp, term in settings.journals]
    searches += [(f"Search: {name}", q, PUBMED_RETMAX) for name, q in settings.pubmed]
    return searches


def run(settings, out_path, dry_run=False, limit=0):
    items = fetch_rss(settings.feeds, settings.lookback_days)
    items += fetch_pubmed(sources_for(settings), settings.lookback_days)
    items = dedupe(items)
    print(f"\n{len(items)} unique papers after removing duplicates")
    if not items:
        # With journals plus PubMed a genuinely empty week is essentially impossible, so
        # zero papers means the sources could not be reached. Fail WITHOUT touching
        # digest.md: the site keeps last week's digest and the failure notice opens,
        # instead of a "successful" run that blanks the page.
        raise RuntimeError(
            "No papers could be gathered from any source this week. Your site keeps last "
            "week's digest. This is usually a temporary outage at PubMed or the journals.")
    gathered = len(items)
    items = prefilter(items, settings, PREFILTER_KEEP_TOP)
    if limit:
        items = items[:limit]
    print(f"{len(items)} papers to score ({sum(1 for i in items if i['summary'])} with abstracts)\n")
    items_by_id = {it["id"]: it for it in items}
    if dry_run:
        result = dry_run_triage(settings, items)
    else:
        result = triage(llm.make_client(), settings, items)
    md = render(settings, result, items_by_id, {"gathered": gathered, "scored": len(items)})
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"\nWrote {out_path} ({len(md):,} characters)")
