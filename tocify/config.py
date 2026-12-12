"""Shared constants and environment readers.

GitHub Actions renders an unset ${{ vars.X }} as an empty string rather than leaving
the variable out, and os.getenv(k, default) returns "" in that case, not the default.
Every config read treats empty as missing, or defaults silently vanish.
"""
import os

ENGINE_REPO = "SamSievertsen/tocify-engine"
REPO_URL = f"https://github.com/{ENGINE_REPO}"
UA = f"tocify/1.0 (+{REPO_URL})"


def env_str(k, d=""):
    v = os.getenv(k)
    return v.strip() if v and v.strip() else d


def env_int(k, d):
    return int(env_str(k, str(d)))


def env_float(k, d):
    return float(env_str(k, str(d)))
