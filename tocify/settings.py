"""
Read and check a person's my-digest.md.

The file is plain Markdown so it can be edited in GitHub's web editor by someone who
has never coded. Headings mark the parts. Order does not matter, capitalisation does
not matter, and HTML comments (<!-- like this -->) are ignored, so the template can
carry instructions that never show up anywhere.

Every problem is reported in plain English with the line it is on, because the
person reading the error is not a programmer.
"""
import re
from dataclasses import dataclass, field

SETTINGS_FILE = "my-digest.md"

# Heading text a person might plausibly write -> the part it means.
HEADINGS = {
    "title": "title",
    "digest title": "title",
    "about": "about",
    "about this digest": "about",
    "research description": "narrative",
    "research interests": "narrative",
    "my research": "narrative",
    "description": "narrative",
    "narrative": "narrative",
    "journals": "journals",
    "priority journals": "journals",
    "must-read journals": "journals",
    "my journals": "journals",
    "sections": "sections",
    "keywords": "keywords",
    "prioritize": "prioritize",
    "prioritise": "prioritize",
    "up-weight": "prioritize",
    "upweight": "prioritize",
    "deprioritize": "deprioritize",
    "deprioritise": "deprioritize",
    "down-weight": "deprioritize",
    "downweight": "deprioritize",
    "pubmed searches": "pubmed",
    "pubmed queries": "pubmed",
    "pubmed": "pubmed",
    "feeds": "feeds",
    "rss feeds": "feeds",
    "options": "options",
    "advanced options": "options",
}

PLACEHOLDER = re.compile(r"replace this|replace with", re.I)
BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
META = re.compile(r"^\s*(?:[-*+]\s+)?(keywords?|min(?:imum)?\s+score|max(?:imum)?\s+items)\s*:\s*(.*)$", re.I)

DEFAULT_MIN_SCORE = 0.60
DEFAULT_MAX_ITEMS = 15


@dataclass
class Section:
    id: str
    title: str
    description: str
    keywords: list
    min_score: float
    max_items: int


@dataclass
class Settings:
    title: str = "My Research Digest"
    about: str = ""
    narrative: str = ""
    journals: list = field(default_factory=list)     # [(display name, PubMed journal term)]
    sections: list = field(default_factory=list)     # [Section]
    keywords: list = field(default_factory=list)
    prioritize: list = field(default_factory=list)
    deprioritize: list = field(default_factory=list)
    pubmed: list = field(default_factory=list)       # [(name, query)]
    feeds: list = field(default_factory=list)        # [(name, url)]
    lookback_days: int = 7
    warnings: list = field(default_factory=list)

    @property
    def section_ids(self):
        return [s.id for s in self.sections]

    def all_keywords(self):
        """Global keywords plus every section's keywords, de-duplicated, order kept."""
        seen, out = set(), []
        for k in self.keywords + [k for s in self.sections for k in s.keywords]:
            low = k.lower().strip()
            if low and low not in seen:
                seen.add(low)
                out.append(k.strip())
        return out


class SettingsError(Exception):
    """Raised with every problem found, one per line, so they can all be fixed at once."""

    def __init__(self, problems):
        self.problems = problems
        super().__init__("\n".join(problems))


def slugify(text):
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return s or "section"


def _strip_comments(md):
    # Replace each comment with the same number of newlines so line numbers stay true.
    return re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), md, flags=re.S)


def _bullets(lines):
    out = []
    for _n, line in lines:
        s = BULLET.sub("", line).strip()
        if s:
            out.append(s)
    return out


def _split_list(lines):
    """Bullets, one per line, and commas or semicolons inside a line all work."""
    out = []
    for item in _bullets(lines):
        out.extend(x.strip() for x in re.split(r"[;,]", item) if x.strip())
    return out


def _pairs(lines):
    out = []
    for n, line in lines:
        s = BULLET.sub("", line).strip()
        if not s:
            continue
        if "|" in s:
            name, val = [x.strip() for x in s.split("|", 1)]
        else:
            name, val = "", s
        out.append((n, name, val))
    return out


def _text(lines):
    return " ".join(line.strip() for _n, line in lines if line.strip())


def _blocks(lines, level):
    """Split (line_no, text) pairs on headings of exactly `level` #'s."""
    pat = re.compile(r"^\s*#{%d}\s+(.+?)\s*#*\s*$" % level)
    blocks, current = [], None
    for n, line in lines:
        m = pat.match(line)
        if m and not line.lstrip().startswith("#" * (level + 1)):
            current = {"heading": m.group(1).strip().rstrip(":"), "line": n, "lines": []}
            blocks.append(current)
        elif current is not None:
            current["lines"].append((n, line))
    return blocks


def parse(md, require_complete=True):
    """Return Settings, or raise SettingsError listing every problem found.

    require_complete=False is used by Draft my settings, which runs before a person
    has sections, keywords, or sources: it needs only the research description.
    """
    lines = list(enumerate(_strip_comments(md).splitlines(), start=1))
    st = Settings()
    problems = []
    seen_parts = {}

    for b in _blocks(lines, 2):
        part = HEADINGS.get(b["heading"].lower())
        if part is None:
            st.warnings.append(f"Line {b['line']}: '## {b['heading']}' is not a heading this "
                               f"file uses, so it was ignored.")
            continue
        if part in seen_parts:
            problems.append(f"Line {b['line']}: '## {b['heading']}' appears twice "
                            f"(first on line {seen_parts[part]}). Merge them into one.")
            continue
        seen_parts[part] = b["line"]
        body, where = b["lines"], f"Under '## {b['heading']}' (line {b['line']})"

        if part == "title":
            t = _text(body)
            if t and not PLACEHOLDER.search(t):
                st.title = t
        elif part == "about":
            t = _text(body)
            st.about = "" if PLACEHOLDER.search(t) else t
        elif part == "narrative":
            st.narrative = _text(body)
            if not st.narrative or PLACEHOLDER.search(st.narrative):
                problems.append(f"{where}: write 3 to 5 sentences about your research. "
                                f"This is the most important part of the file. It still "
                                f"contains the template's example text.")
                st.narrative = ""
        elif part == "journals":
            for n, name, term in _pairs(body):
                if PLACEHOLDER.search(name + term):
                    continue
                display = name or term
                st.journals.append((display, term))
        elif part == "sections":
            _parse_sections(body, st, problems, where)
        elif part == "keywords":
            st.keywords = [k for k in _split_list(body) if not PLACEHOLDER.search(k)]
        elif part == "prioritize":
            st.prioritize = [k for k in _bullets(body) if not PLACEHOLDER.search(k)]
        elif part == "deprioritize":
            st.deprioritize = [k for k in _bullets(body) if not PLACEHOLDER.search(k)]
        elif part == "pubmed":
            for n, name, query in _pairs(body):
                if PLACEHOLDER.search(name + query):
                    continue
                st.pubmed.append((name or query[:40], query))
        elif part == "feeds":
            for n, name, url in _pairs(body):
                if PLACEHOLDER.search(name + url):
                    continue
                if not re.match(r"https?://", url):
                    problems.append(f"Line {n}: a feed needs a web address starting with "
                                    f"http:// or https://, written as 'Name | https://...'.")
                    continue
                st.feeds.append((name or url, url))
        elif part == "options":
            _parse_options(body, st, problems)

    if "narrative" not in seen_parts:
        problems.append("Add a '## Research description' heading with 3 to 5 sentences "
                        "about your research under it.")

    if require_complete:
        if not st.sections:
            problems.append("Add at least one section under '## Sections'. The easiest way "
                            "is to press 'Draft my settings' in the Actions tab.")
        if not (st.journals or st.pubmed or st.feeds):
            problems.append("There is nothing to read yet. List at least one journal under "
                            "'## Journals', or press 'Draft my settings'.")
        if not st.all_keywords():
            st.warnings.append("No keywords were found, so every paper is treated as equally "
                               "likely before the AI scores it. Adding keywords under each "
                               "section improves results.")

    if problems:
        raise SettingsError(problems)
    return st


def _parse_sections(body, st, problems, where):
    blocks = _blocks(body, 3)
    if not blocks and _text(body):
        problems.append(f"{where}: each section needs its own '### Section title' line.")
        return
    used = set()
    for b in blocks:
        title = b["heading"]
        if PLACEHOLDER.search(title):
            continue
        sid = slugify(title)
        if sid in used:
            problems.append(f"Line {b['line']}: two sections are both called '{title}'. "
                            f"Give each section a different title.")
            continue
        used.add(sid)
        desc, kws, mn, mx = [], [], DEFAULT_MIN_SCORE, DEFAULT_MAX_ITEMS
        for n, line in b["lines"]:
            m = META.match(line)
            if not m:
                if line.strip():
                    desc.append(BULLET.sub("", line).strip())
                continue
            key, val = m.group(1).lower(), m.group(2).strip()
            if key.startswith("keyword"):
                kws.extend(x.strip() for x in re.split(r"[;,]", val) if x.strip())
            elif "score" in key:
                try:
                    mn = float(val)
                    assert 0 <= mn <= 1
                except (ValueError, AssertionError):
                    problems.append(f"Line {n}: 'Minimum score' must be a number between "
                                    f"0 and 1, like 0.6. It says '{val}'.")
            else:
                try:
                    mx = int(val)
                    assert mx > 0
                except (ValueError, AssertionError):
                    problems.append(f"Line {n}: 'Maximum items' must be a whole number "
                                    f"above 0, like 15. It says '{val}'.")
        st.sections.append(Section(sid, title, " ".join(desc), kws, mn, mx))


def _parse_options(body, st, problems):
    for n, line in body:
        s = BULLET.sub("", line).strip()
        if not s:
            continue
        if ":" not in s:
            problems.append(f"Line {n}: options are written as 'Name: value'.")
            continue
        key, val = [x.strip() for x in s.split(":", 1)]
        if key.lower() in ("lookback days", "lookback"):
            try:
                st.lookback_days = int(val)
                assert 1 <= st.lookback_days <= 31
            except (ValueError, AssertionError):
                problems.append(f"Line {n}: 'Lookback days' must be a whole number from "
                                f"1 to 31. It says '{val}'.")
        else:
            st.warnings.append(f"Line {n}: option '{key}' is not recognised and was ignored.")


def to_markdown(st):
    """Write Settings back out in the format parse() reads. Used by Draft my settings."""
    fmt_score = lambda x: f"{x:.2f}".rstrip("0").rstrip(".") if x != int(x) else str(int(x))
    L = [
        "# My digest settings",
        "",
        "<!--",
        "This file controls your weekly digest. Edit it right here on GitHub: click the",
        "pencil icon, change things, then click 'Commit changes'. Text between these arrow",
        "marks is a note to you and is ignored. After saving, run 'Weekly digest' in the",
        "Actions tab to see the effect, or just wait for Monday.",
        "-->",
        "",
        "## Title",
        "",
        st.title,
        "",
        "## About",
        "",
        "<!-- One or two sentences shown at the top of your digest page. -->",
        st.about,
        "",
        "## Research description",
        "",
        "<!-- The most important part. The AI reads this every week to judge relevance. -->",
        st.narrative,
        "",
        "## Journals",
        "",
        "<!-- One per line. 'Full name | PubMed abbreviation' when the abbreviation is known. -->",
    ]
    L += [f"- {d} | {t}" if t and t != d else f"- {d}" for d, t in st.journals]
    L += [
        "",
        "## Sections",
        "",
        "<!-- Papers are sorted into these, in this order of priority. Keywords help the right",
        "     papers reach the AI. Minimum score: higher means fewer, stricter picks. -->",
        "",
    ]
    for s in st.sections:
        L += [f"### {s.title}", ""]
        if s.description:
            L += [s.description, ""]
        L += [f"Keywords: {', '.join(s.keywords)}", f"Minimum score: {fmt_score(s.min_score)}",
              f"Maximum items: {s.max_items}", ""]
    L += ["## Keywords", "", "<!-- Extra words and phrases that mark a paper as worth a look. -->"]
    L += [f"- {k}" for k in st.keywords]
    L += ["", "## Prioritize", "", "<!-- What should push a paper's score up. -->"]
    L += [f"- {p}" for p in st.prioritize]
    L += ["", "## Deprioritize", "", "<!-- What should push a paper's score down. -->"]
    L += [f"- {p}" for p in st.deprioritize]
    L += ["", "## PubMed searches", "",
          "<!-- 'Name | PubMed query'. Test a query at pubmed.ncbi.nlm.nih.gov first. -->"]
    L += [f"- {n} | {q}" for n, q in st.pubmed]
    L += ["", "## Feeds", "", "<!-- 'Name | web address of an RSS feed'. Optional. -->"]
    L += [f"- {n} | {u}" for n, u in st.feeds]
    L += ["", "## Options", "", f"- Lookback days: {st.lookback_days}", ""]
    return "\n".join(L)


def load(path, require_complete=True):
    try:
        with open(path, encoding="utf-8") as f:
            md = f.read()
    except FileNotFoundError:
        raise SettingsError([f"Could not find {SETTINGS_FILE} in your repository. It should "
                             f"be in the top folder, next to README.md."])
    return parse(md, require_complete=require_complete)
