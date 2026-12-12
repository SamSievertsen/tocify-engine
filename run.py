"""
tocify engine command line. The reusable workflows call this; people never need to.

    python run.py digest --repo PATH [--dry-run] [--limit N]
    python run.py draft  --repo PATH --pr-body FILE
    python run.py check  --repo PATH
    python run.py site   --repo PATH --out DIR [--repo-url URL]
    python run.py validate --repo PATH
    python run.py models
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tocify import settings as S  # noqa: E402


def summary(text):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def load_or_explain(repo, require_complete=True):
    try:
        return S.load(os.path.join(repo, S.SETTINGS_FILE), require_complete)
    except S.SettingsError as e:
        msg = ("## my-digest.md needs a fix\n\n" + "\n".join(f"- {p}" for p in e.problems)
               + "\n\nOpen my-digest.md in your repository, click the pencil icon, fix the "
                 "lines above, and commit. Then run this again.")
        print(msg)
        summary(msg)
        sys.exit(2)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("digest", "draft", "check", "site", "validate"):
        p = sub.add_parser(name)
        p.add_argument("--repo", required=True, help="path to the person's repository")
        if name == "digest":
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--limit", type=int, default=0)
        if name == "draft":
            p.add_argument("--pr-body", required=True)
        if name == "site":
            p.add_argument("--out", required=True)
            p.add_argument("--repo-url", default="")
    sub.add_parser("models")
    a = ap.parse_args()

    if a.cmd == "models":
        from tocify import llm
        llm.list_free_models()
    elif a.cmd == "validate":
        st = load_or_explain(a.repo)
        print(f"OK: {len(st.sections)} sections, {len(st.journals)} journals, "
              f"{len(st.pubmed)} searches, {len(st.feeds)} feeds.")
        for w in st.warnings:
            print(f"Note: {w}")
    elif a.cmd == "digest":
        from tocify import pipeline
        st = load_or_explain(a.repo)
        for w in st.warnings:
            print(f"Note: {w}")
        try:
            pipeline.run(st, os.path.join(a.repo, "digest.md"), dry_run=a.dry_run, limit=a.limit)
        except RuntimeError as e:
            # Expected failure modes (outage, AI service down, key limit) get a plain
            # message, not a traceback. digest.md is untouched, so the site keeps last week's.
            msg = f"## This week's digest did not finish\n\n{e}\n\nYour website still shows last week's digest."
            print(msg)
            summary(msg)
            sys.exit(1)
    elif a.cmd == "draft":
        from tocify import draft
        st_in = load_or_explain(a.repo, require_complete=False)
        st, report, replaced = draft.draft(st_in)
        with open(os.path.join(a.repo, S.SETTINGS_FILE), "w", encoding="utf-8") as f:
            f.write(S.to_markdown(st))
        body = draft.pr_body(st, report, replaced)
        with open(a.pr_body, "w", encoding="utf-8") as f:
            f.write(body)
        summary("## Draft my settings\n\n" + body)
        print(body)
    elif a.cmd == "site":
        from tocify import site
        try:
            st = S.load(os.path.join(a.repo, S.SETTINGS_FILE), require_complete=False)
        except S.SettingsError:
            st = S.Settings()
        url = a.repo_url or (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/"
                             f"{os.environ.get('GITHUB_REPOSITORY', '')}")
        site.build(a.repo, st, a.out, url)
        print(f"Site source written to {a.out}")
    elif a.cmd == "check":
        from tocify import check
        sys.exit(check.run(a.repo))


if __name__ == "__main__":
    main()
