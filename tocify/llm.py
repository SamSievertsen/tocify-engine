"""
Talking to the language model through OpenRouter.

Everything here exists because something broke in production:
- OpenRouter returns errors as HTTP 200 with no choices (crashed 2026-08).
- Without strict schema, models return bare arrays or odd wrappers (crashed 2026-08, 2026-11).
- Free models get retired, so a fixed list rots (every pinned model gone by 2026-11).
"""
import json
import os
import re
import time
import urllib.request

import httpx
from openai import OpenAI
from openai import APITimeoutError, APIConnectionError, RateLimitError

from .config import env_str, env_int, UA, REPO_URL

OPENROUTER_BASE = "https://openrouter.ai/api/v1"

# Tried first, in order, if they still exist. These go stale; discovery below covers that.
DEFAULT_MODEL_CHAIN = [
    "openrouter/free",   # auto-router, always tried last regardless of position here
]
MODEL_CHAIN = [m.strip() for m in env_str("MODEL_CHAIN", ",".join(DEFAULT_MODEL_CHAIN)).split(",")
               if m.strip()]
AUTO_DISCOVER = env_str("AUTO_DISCOVER", "1") not in ("0", "false", "False")
DISCOVER_MAX = env_int("DISCOVER_MAX", 4)


class ModelUnavailable(RuntimeError):
    """The provider accepted the request but returned no usable completion."""


# ---------------------------------------------------------------- client
def make_client():
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "No OpenRouter key found. Add it as a repository secret named "
            "OPENROUTER_API_KEY (Settings > Secrets and variables > Actions).")
    http_client = httpx.Client(
        timeout=httpx.Timeout(connect=30.0, read=300.0, write=30.0, pool=30.0),
        trust_env=False, headers={"Connection": "close"},
    )
    return OpenAI(api_key=key, base_url=OPENROUTER_BASE, http_client=http_client,
                  default_headers={"HTTP-Referer": REPO_URL, "X-Title": "tocify"})


# ---------------------------------------------------------------- discovery
def fetch_model_catalog():
    """OpenRouter's public model list. No API key needed, and not billed."""
    req = urllib.request.Request(f"{OPENROUTER_BASE}/models", headers={"User-Agent": UA})
    return json.loads(urllib.request.urlopen(req, timeout=60).read()).get("data", [])


_NOT_A_TRIAGE_MODEL = re.compile(
    r"(guard|safety|moderation|embed|rerank|lyria|audio|tts|whisper|speech)", re.I)


def model_size_b(model_id):
    """Parameter count in billions parsed from the ID, or None.

    "nemotron-3-super-120b-a12b" -> 120 (the a12b active-parameter tag is ignored),
    "gemma-4-31b-it" -> 31, "lfm-3-1.7b" -> 1.7, "ernie-5.5-flash" -> None.
    """
    sizes = re.findall(r"(?<![a-z0-9.])(\d+(?:\.\d+)?)b(?![a-z])", model_id.lower())
    return max(float(s) for s in sizes) if sizes else None


def rank_free_models(catalog, min_context=32000, min_size_b=7.0):
    """Free, schema-capable, text-out models, best guess first.

    The catalog has no quality score, so this ranks by a weak proxy: parameter count
    parsed from the ID, then context length. Models with no size in the name are treated
    as mid-sized (15B) rather than dropped. A reasonable default, not a benchmark.
    """
    rows = []
    for m in catalog:
        mid = m.get("id") or ""
        if not mid or mid.startswith("openrouter/") or _NOT_A_TRIAGE_MODEL.search(mid):
            continue
        p = m.get("pricing") or {}
        try:
            if any(float(p.get(k, 0) or 0) != 0 for k in ("prompt", "completion")):
                continue
        except (TypeError, ValueError):
            continue
        params = m.get("supported_parameters") or []
        if "structured_outputs" not in params and "response_format" not in params:
            continue
        if ((m.get("architecture") or {}).get("output_modalities") or ["text"]) != ["text"]:
            continue
        ctx = int(m.get("context_length") or 0)
        if ctx < min_context:
            continue
        size = model_size_b(mid)
        if size is not None and size < min_size_b:
            continue
        rows.append((-(size if size is not None else 15.0), -ctx, mid))
    return [mid for *_k, mid in sorted(rows)]


def discover_free_models():
    if not AUTO_DISCOVER:
        return []
    try:
        return rank_free_models(fetch_model_catalog())
    except Exception as e:
        print(f"  (model discovery skipped: {type(e).__name__}: {str(e)[:60]})")
        return []


_candidates = None


def candidate_models():
    """Pinned models first, then today's discovered free models, auto-router last."""
    global _candidates
    if _candidates is None:
        routers = [m for m in MODEL_CHAIN if m.startswith("openrouter/")] or ["openrouter/free"]
        pinned = [m for m in MODEL_CHAIN if not m.startswith("openrouter/")]
        found = [m for m in discover_free_models() if m not in pinned][:DISCOVER_MAX]
        _candidates = pinned + found + routers
        print(f"  Model candidates: {', '.join(_candidates)}")
    return _candidates


# ---------------------------------------------------------------- parsing output
def extract_json(text):
    """Models wrap JSON in prose or code fences. Recover the object or array."""
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        depth, start = 0, None
        for i, ch in enumerate(text):
            if ch == opener:
                if depth == 0:
                    start = i
                depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0 and start is not None:
                    try:
                        return json.loads(text[start:i + 1])
                    except json.JSONDecodeError:
                        start = None
    raise ValueError("no parseable JSON in model output")


def normalize_ranked(obj):
    """Coerce triage output of any shape into {"ranked": [dict, ...]}.

    Raises ValueError for shapes that cannot be coerced, so the caller moves on to the
    next model instead of the run crashing.
    """
    lst = None
    if isinstance(obj, list):
        lst = obj
    elif isinstance(obj, dict):
        if isinstance(obj.get("ranked"), list):
            lst = obj["ranked"]
        else:
            for k in ("items", "results", "data", "articles", "output", "papers"):
                if isinstance(obj.get(k), list):
                    lst = obj[k]
                    break
            else:
                if {"id", "score"} <= set(obj):
                    lst = [obj]
                else:
                    lists = [v for v in obj.values() if isinstance(v, list)]
                    if len(lists) == 1:
                        lst = lists[0]
    if lst is None:
        raise ValueError(f"unexpected JSON shape from model: {type(obj).__name__}")
    rows = [r for r in lst if isinstance(r, dict)]
    if lst and not rows:
        raise ValueError("model returned a list with no objects in it")
    return {"ranked": rows}


def require_object(obj):
    if not isinstance(obj, dict):
        raise ValueError(f"expected a JSON object, got {type(obj).__name__}")
    return obj


# ---------------------------------------------------------------- calling
def call_model(client, model, prompt, schema, use_schema, post):
    kwargs = {"model": model, "messages": [{"role": "user", "content": prompt}],
              "temperature": 0}
    if use_schema:
        kwargs["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "tocify_output", "strict": True, "schema": schema},
        }
    resp = client.chat.completions.create(**kwargs)
    if not getattr(resp, "choices", None):
        err = getattr(resp, "error", None)
        if err is None and getattr(resp, "model_extra", None):
            err = resp.model_extra.get("error")
        raise ModelUnavailable(f"{model}: no choices returned. Provider said: {err!r}")
    content = resp.choices[0].message.content
    if not content or not content.strip():
        raise ModelUnavailable(f"{model}: returned empty content")
    return post(extract_json(content))


# The last model that worked, tried first next time so later calls cost one request.
_working = {"model": None, "schema": None}


def complete(client, prompt, schema, post=normalize_ranked):
    """Try every candidate in strict-schema mode, then every one in plain-JSON mode."""
    models = candidate_models()
    plan = []
    if _working["model"]:
        plan.append((_working["model"], _working["schema"]))
    for use_schema in (True, False):
        for model in models:
            if (model, use_schema) not in plan:
                plan.append((model, use_schema))

    last = None
    for model, use_schema in plan:
        for attempt in range(3):
            try:
                out = call_model(client, model, prompt, schema, use_schema, post)
                if (model, use_schema) != (_working["model"], _working["schema"]):
                    print(f"    (via {model}, schema={use_schema})")
                    _working.update(model=model, schema=use_schema)
                return out
            except (APITimeoutError, APIConnectionError, RateLimitError) as e:
                last = e
                time.sleep(min(45, 3 * 2 ** attempt))
            except Exception as e:
                last = e
                if _working["model"] == model:
                    _working.update(model=None, schema=None)
                break
    raise RuntimeError(f"All models failed. Last error: {type(last).__name__}: {last}")


def list_free_models():
    rows = []
    catalog = fetch_model_catalog()
    for m in catalog:
        p = m.get("pricing") or {}
        try:
            free = all(float(p.get(k, 0) or 0) == 0 for k in ("prompt", "completion"))
        except (TypeError, ValueError):
            free = False
        if not free:
            continue
        params = m.get("supported_parameters") or []
        rows.append((m["id"], "structured_outputs" in params or "response_format" in params,
                     m.get("context_length", 0)))
    rows.sort(key=lambda r: (not r[1], r[0]))
    print(f"{'MODEL ID':<56}{'JSON-SCHEMA':<13}CONTEXT")
    for mid, so, ctx in rows:
        print(f"{mid:<56}{'yes' if so else 'no':<13}{ctx:,}")
    picks = rank_free_models(catalog)[:DISCOVER_MAX]
    print(f"\nAuto-discovery would currently try: {', '.join(picks) or '(none)'}")
