"""
Build the Quarto website for a person's digest, from their settings.

Nobody's repository carries Quarto files. They are generated here at publish time, so
a site fix ships to everyone from the engine instead of needing an edit in every repo.
"""
import json
import os
import shutil


def about_page(st):
    L = ["# About this digest", ""]
    if st.about:
        L += [st.about, ""]
    L += ["## Research description", "", st.narrative or "_Not written yet._", ""]
    if st.sections:
        L += ["## Sections", ""]
        for s in st.sections:
            L += [f"### {s.title}", ""]
            if s.description:
                L += [s.description, ""]
            if s.keywords:
                L += [f"*Keywords: {', '.join(s.keywords)}*", ""]
    if st.journals:
        L += ["## Journals followed", ""] + [f"- {d}" for d, _t in st.journals] + [""]
    extra = [f"- PubMed search: {n}" for n, _q in st.pubmed] + [f"- Feed: {n}" for n, _u in st.feeds]
    if extra:
        L += ["## Also followed", ""] + extra + [""]
    L += ["---", "", "*To change any of this, edit `my-digest.md` in this digest's GitHub "
                     "repository, then run the Weekly digest workflow.*", ""]
    return "\n".join(L)


def quarto_yml(st, repo_url):
    q = json.dumps  # JSON strings are valid YAML, and this escapes anything in a title
    return f"""project:
  type: website
  output-dir: _site
  render:
    - index.qmd
    - interests.qmd

website:
  title: {q(st.title)}
  navbar:
    left:
      - href: index.qmd
        text: Digest
      - href: interests.qmd
        text: About
    right:
      - icon: github
        href: {q(repo_url)}
  page-footer:
    center: "Built with tocify. Scores are AI judgements, not peer review."

format:
  html:
    theme: cosmo
    toc: true
    toc-depth: 3
    anchor-sections: true
"""


def build(repo_dir, st, out_dir, repo_url):
    if os.path.exists(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)
    digest = os.path.join(repo_dir, "digest.md")
    if os.path.exists(digest):
        shutil.copy(digest, os.path.join(out_dir, "digest.md"))
    else:
        with open(os.path.join(out_dir, "digest.md"), "w", encoding="utf-8") as f:
            f.write(f"# {st.title}\n\n_Your first digest has not been generated yet. In your "
                    f"repository, open the Actions tab and run 'Weekly digest'._\n")
    files = {
        "interests.md": about_page(st),
        "_quarto.yml": quarto_yml(st, repo_url),
        "index.qmd": f"---\npagetitle: {json.dumps(st.title)}\n---\n\n{{{{< include digest.md >}}}}\n",
        "interests.qmd": "---\ntitle: \"About this digest\"\n---\n\n{{< include interests.md >}}\n",
    }
    for name, text in files.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write(text)
    return out_dir
