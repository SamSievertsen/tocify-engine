"""
Setup check: one button that tells a person whether their digest will work, and exactly
where to click if not. Every failure we have hit during setup so far has a check here.

Runs inside GitHub Actions. Uses the workflow's own token to inspect the repository.
"""
import json
import os
import urllib.error
import urllib.request

from . import llm, settings as settings_mod
from .config import UA
from .pipeline import pubmed_count, journal_term, http_get, interleave_by_host
import feedparser

REQUIRED = "required"
ADVICE = "advice"


def gh(method, path, body=None):
    """Call the GitHub API with the workflow token. Returns (status, json-or-None)."""
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN", "")
    req = urllib.request.Request(
        f"https://api.github.com{path}", method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:
        return 0, None


def check_key():
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        return False, "No OpenRouter key found.", (
            "Settings > Secrets and variables > Actions > New repository secret. "
            "Name: OPENROUTER_API_KEY. Secret: your key from openrouter.ai/keys.")
    req = urllib.request.Request("https://openrouter.ai/api/v1/key",
                                 headers={"Authorization": f"Bearer {key}", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = (json.loads(r.read()) or {}).get("data", {}) or {}
        tier = "free tier, no card on file" if data.get("is_free_tier") else "working"
        return True, f"Key accepted by OpenRouter ({tier}).", ""
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return False, "OpenRouter rejected the key.", (
                "Create a new key at openrouter.ai/keys, then replace the OPENROUTER_API_KEY "
                "secret: Settings > Secrets and variables > Actions > the pencil next to it.")
        return None, f"Could not confirm the key (OpenRouter answered {e.code}). Probably fine.", ""
    except Exception as e:
        return None, f"Could not reach OpenRouter to confirm the key ({type(e).__name__}).", ""


def check_public(repo):
    status, data = gh("GET", f"/repos/{repo}")
    if status != 200 or data is None:
        return None, "Could not read repository details.", ""
    if data.get("private"):
        return False, "This repository is private.", (
            "Free GitHub Pages needs a public repository. Settings > General > scroll to "
            "'Danger Zone' > Change repository visibility > Make public.")
    return True, "Repository is public.", ""


def check_pages(repo):
    status, data = gh("GET", f"/repos/{repo}/pages")
    fix = "Settings > Pages > under 'Build and deployment', set Source to 'GitHub Actions'."
    if status == 404:
        return False, "GitHub Pages is not turned on.", fix
    if status != 200 or data is None:
        return None, f"Could not read Pages settings (GitHub answered {status}).", ""
    if data.get("build_type") != "workflow":
        return False, "GitHub Pages is on, but set to 'Deploy from a branch'.", fix
    return True, f"GitHub Pages is on. Your site: {data.get('html_url', '')}", ""


def check_write(repo):
    sha = os.environ.get("GITHUB_SHA", "")
    ref = "tocify-setup-check"
    status, _ = gh("POST", f"/repos/{repo}/git/refs", {"ref": f"refs/heads/{ref}", "sha": sha})
    if status in (201, 422):   # 422: left over from an earlier check, which also proves write access
        gh("DELETE", f"/repos/{repo}/git/refs/heads/{ref}")
        return True, "The digest can save its weekly results to your repository.", ""
    return False, "The digest is not allowed to save to your repository.", (
        "Settings > Actions > General > scroll to 'Workflow permissions' > choose "
        "'Read and write permissions' and tick 'Allow GitHub Actions to create and approve "
        "pull requests' > Save.")


def check_settings(path):
    try:
        st = settings_mod.load(path)
    except settings_mod.SettingsError as e:
        only_unstarted = all(("Draft my settings" in p) or ("Research description" in p)
                             for p in e.problems)
        detail = "my-digest.md is not ready yet:<br>" + "<br>".join(f"• {p}" for p in e.problems)
        fix = ("Write your research description and journals in my-digest.md, then run "
               "'Draft my settings' in the Actions tab." if only_unstarted
               else "Fix the lines listed, in my-digest.md.")
        return False, detail, fix, None
    msg = f"my-digest.md is valid: {len(st.sections)} sections, {len(st.journals)} journals, " \
          f"{len(st.pubmed)} PubMed searches, {len(st.feeds)} feeds."
    if st.warnings:
        msg += "<br>Notes: " + "<br>".join(f"• {w}" for w in st.warnings)
    return True, msg, "", st


def check_sources(st):
    bad = []
    for disp, term in st.journals:
        if pubmed_count(journal_term(term)) <= 0:
            bad.append(f"Journal '{disp}' was not found in PubMed. Check the spelling.")
    for name, q in st.pubmed:
        n = pubmed_count(q)
        if n < 0:
            bad.append(f"PubMed search '{name}' has an error in it. Test it at pubmed.ncbi.nlm.nih.gov.")
        elif n == 0:
            bad.append(f"PubMed search '{name}' found nothing in the past year.")
    for name, url in interleave_by_host(st.feeds):
        try:
            if not feedparser.parse(http_get(url)).entries:
                bad.append(f"Feed '{name}' returned nothing. It may be temporarily blocked; "
                           f"if this repeats, delete it.")
        except Exception as e:
            bad.append(f"Feed '{name}' could not be reached ({type(e).__name__}). If this "
                       f"repeats, delete it.")
    total = len(st.journals) + len(st.pubmed) + len(st.feeds)
    if not bad:
        return True, f"All {total} sources answered.", ""
    return None, f"{total - len(bad)} of {total} sources answered.<br>" + \
        "<br>".join(f"• {b}" for b in bad), "Optional: fix or remove the sources listed."


def check_models():
    found = llm.discover_free_models()
    if found:
        return True, f"{len(found)} free AI models available. First choice: {found[0]}.", ""
    return None, "No free models with structured output found right now; the digest will " \
                 "fall back to OpenRouter's automatic router.", ""


def run(repo_dir):
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    rows = []
    ok, msg, fix, st = check_settings(os.path.join(repo_dir, settings_mod.SETTINGS_FILE))
    rows.append(("Settings file", REQUIRED, ok, msg, fix))
    for name, fn in (("OpenRouter key", check_key),):
        rows.append((name, REQUIRED) + fn())
    if repo:
        rows.append(("Public repository", REQUIRED) + check_public(repo))
        rows.append(("GitHub Pages", REQUIRED) + check_pages(repo))
        rows.append(("Permission to save", REQUIRED) + check_write(repo))
    rows.append(("AI models", ADVICE) + check_models())
    if st is not None:
        rows.append(("Journals, searches, feeds", ADVICE) + check_sources(st))

    icon = {True: "✅", False: "❌", None: "⚠️"}
    failed = [r for r in rows if r[1] == REQUIRED and r[2] is False]
    L = ["# Setup check", ""]
    L.append("**All set.** Run *Weekly digest* from the Actions tab to build your first digest."
             if not failed else f"**{len(failed)} thing(s) to fix.** Each one says where to click.")
    L += ["", "| | Check | Result | How to fix |", "|---|---|---|---|"]
    for name, _kind, ok, msg, fix in rows:
        L.append(f"| {icon[ok]} | {name} | {msg} | {fix} |")
    report = "\n".join(L) + "\n"
    print(report.replace("<br>", "\n    "))
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(report)
    return 1 if failed else 0
