"""Gemini integration for BMO.

Turns a user text (or a list of {role, content} history items) into a
short, cute, Egyptian-Arabic BMO reply using the Google Generative AI API.

Google Search grounding (live web results) is OFF by default but optional:
the search tool requires a Google Cloud project linked to billing, so it
is disabled automatically on accounts that can't use it. Toggle in .env:
    GEMINI_SEARCH=on   or  GEMINI_SEARCH=off   (default)
"""

import json
import logging
import os
import threading

import google.generativeai as genai

from bmo import config

_log = logging.getLogger("bmo.gemini")

_client = None
_search_lock = threading.Lock()
# None  -> not probed yet
# True  -> search tool works with this key
# False -> search tool rejected -> fall back to plain generation
_search_ok = None


def _get_client():
    global _client
    if _client is None:
        if not config.GEMINI_API_KEY:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Copy .env.example to .env and fill it in."
            )
        genai.configure(api_key=config.GEMINI_API_KEY)
        _client = True
    return True


Search = os.environ.get("GEMINI_SEARCH", "off").strip().lower() not in ("off", "0", "no")
_search_tool = None


def _get_search_tool() -> genai.types.Tool | None:
    """Build the Google Search tool lazily (only when searching is enabled)."""
    global _search_tool
    if Search and _search_tool is None:
        _search_tool = genai.types.Tool(
            google_search_retrieval=genai.protos.GoogleSearchRetrieval()
        )
    return _search_tool


def _search_supported() -> bool:
    """Probe once whether this account may use the search tool."""
    global _search_ok
    if _search_ok is None:
        with _search_lock:
            if _search_ok is None:
                _search_ok = Search
                if Search:
                    try:
                        model = genai.GenerativeModel(model_name=config.GEMINI_MODEL)
                        model.generate_content("اوكاي", tools=[_get_search_tool()])
                        _log.info("Google Search grounding: ENABLED")
                    except Exception as exc:  # noqa: BLE001
                        _search_ok = False
                        _log.warning(
                            "Search tool not allowed for this key (%s) - "
                            "falling back to model-only answers.", str(exc)[:200]
                        )
            else:
                pass
    return bool(_search_ok)


def ask_gemini(user_text: str, history: list | None = None) -> str:
    """Return BMO's reply for `user_text`.

    Args:
        user_text: The user's message (text typed on the ESP32, or the
                   result of server-side speech-to-text).
        history: Optional list of chat history entries used for context,
                 e.g. [{"role": "user", "content": "..."},
                        {"role": "model", "content": "..."}].
    """
    _get_client()

    # Real Google Search grounding: whenever BMO's answer needs up-to-date or
    # factual knowledge, it searches Google *inside the API call* and answers
    # directly with what it found.  The tool is only probed/sent once; if
    # the account can't use it, we silently continue without it.
    tools = [_get_search_tool()] if _search_supported() else None

    model = genai.GenerativeModel(
        model_name=config.GEMINI_MODEL,
        system_instruction=config.BMO_SYSTEM_PROMPT,
    )

    # Build a conversation from the optional history + the new user turn.
    contents = []
    if history:
        for item in history:
            role = item.get("role", "user").lower()
            text = (item.get("content") or "").strip()
            if not text:
                continue
            if role in ("model", "assistant", "bmo"):
                contents.append({"role": "model", "parts": [{"text": text}]})
            else:
                contents.append({"role": "user", "parts": [{"text": text}]})

    contents.append({"role": "user", "parts": [{"text": user_text}]})

    response = model.generate_content(
        contents,
        tools=tools,
        generation_config={"max_output_tokens": 2048, "temperature": 0.7},
        safety_settings={
            "HARM_CATEGORY_HARASSMENT": "BLOCK_NONE",
            "HARM_CATEGORY_HATE_SPEECH": "BLOCK_NONE",
            "HARM_CATEGORY_SEXUALLY_EXPLICIT": "BLOCK_NONE",
            "HARM_CATEGORY_DANGEROUS_CONTENT": "BLOCK_NONE",
        },
    )

    reply = response.text.strip()
    if not reply:
        reply = "ههه، أنا مش فاهم! قول لي تاني من فضلك."
    return reply


def ask_gemini_with_audio(audio_bytes: bytes, sample_rate: int | None = None) -> tuple[str, str]:
    """Return the transcript and a concise reply for recorded audio.

    Falls back to a friendly message if the audio cannot be processed.
    """
    _get_client()
    tools = [_get_search_tool()] if _search_supported() else None
    model = genai.GenerativeModel(
        model_name=config.GEMINI_MODEL,
        system_instruction=config.BMO_SYSTEM_PROMPT,
    )

    prompt = [
        {"mime_type": "audio/wav", "data": audio_bytes},
        "Transcribe the speech verbatim in its original language, then answer as BMO in that same language. Keep simple answers brief and explain complex questions fully. Return only JSON with string keys 'transcript' and 'reply'. Do not translate the transcript.",
    ]

    try:
        response = model.generate_content(
            prompt,
            tools=tools,
            generation_config={"max_output_tokens": 2048, "temperature": 0.3},
        )
        result = json.loads(response.text.strip())
        transcript = str(result.get("transcript") or "").strip()
        reply = str(result.get("reply") or "").strip()
        if not reply:
            reply = "I couldn't understand that audio. Please try again."
        return transcript, reply
    except Exception as exc:  # noqa: BLE001
        _log.warning("Gemini audio request failed: %s", exc)
        error_text = str(exc).lower()
        if any(marker in error_text for marker in ("429", "quota", "rate limit", "resource_exhausted")):
            raise
        return "", "I couldn't understand that audio. Please try again."
