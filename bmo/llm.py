"""Unified LLM brain for BMO.

Two backends, selected automatically by the key shape (or forced via env):

* Google Gemini   - key starts with "AIza"   (uses google-generativeai)
* OpenAI-compatible - key starts with "sk-"  (plain HTTPS chat/completions;
  works with OpenAI, Groq, Cerebras, Mistral, any OpenAI-compatible endpoint)

Override manually in .env:
    LLM_PROVIDER=openai          # or "gemini"
    OPENAI_BASE_URL=https://api.openai.com/v1
    OPENAI_MODEL=gpt-4o-mini
"""

import json
import logging
import os
import urllib.error
import urllib.request

from bmo import config

_log = logging.getLogger("bmo.llm")


def _provider() -> str:
    forced = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if forced in ("gemini", "openai", "auto", ""):
        if forced in ("gemini", "openai"):
            return forced
    key = (config.GEMINI_API_KEY or "").strip()
    if key.startswith("AIza"):
        return "gemini"
    if key.startswith("sk-"):
        return "openai"
    return "gemini"


OPENAI_BASE_URL = os.environ.get(
    "OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")


def ask(user_text: str, history: list | None = None) -> str:
    """Return BMO's concise, language-matched reply for `user_text`."""
    backend = _provider()
    if not config.GEMINI_API_KEY or config.GEMINI_API_KEY.startswith("YOUR_"):
        raise RuntimeError("No API key configured in .env")
    if backend == "openai":
        return _ask_openai(user_text, history)
    return _ask_gemini(user_text, history)


# --------------------------------------------------------------------------- #
def _ask_gemini(user_text: str, history: list | None = None) -> str:
    import bmo.gemini as g
    return g.ask_gemini(user_text, history=history)


def _ask_openai(user_text: str, history: list | None = None) -> str:
    messages = [{"role": "system", "content": config.BMO_SYSTEM_PROMPT}]
    if history:
        for item in history:
            role = item.get("role", "user").lower()
            if role in ("model", "assistant", "bmo"):
                role = "assistant"
            else:
                role = "user"
            text = (item.get("content") or "").strip()
            if text:
                messages.append({"role": role, "content": text})
    messages.append({"role": "user", "content": user_text})

    url = OPENAI_BASE_URL + "/chat/completions"
    body = json.dumps({
        "model": OPENAI_MODEL,
        "messages": messages,
        "max_tokens": 2048,
        "temperature": 0.7,
    }).encode("utf-8")

    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={
            "Authorization": "Bearer " + config.GEMINI_API_KEY,
            "Content-Type": "application/json",
        })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())
        reply = data["choices"][0]["message"]["content"].strip()
        if not reply:
            reply = "ههه، أنا مش فاهم! قول لي تاني من فضلك."
        return reply
    except urllib.error.HTTPError as e:
        err = e.read().decode(errors="ignore")[:300]
        if e.code in (401, 403):
            raise RuntimeError(
                f"OpenAI-compatible API rejected the key (HTTP {e.code}). "
                "Set OPENAI_BASE_URL / OPENAI_MODEL in .env to match the "
                f"provider that owns this key. Provider said: {err}"
            ) from e
        raise RuntimeError(f"LLM request failed (HTTP {e.code}): {err}") from e
