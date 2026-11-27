# -*- coding: utf-8 -*-
"""Test if the Gemini key supports Google Search grounding (google_search_retrieval).

Run: .venv\Scripts\python.exe test_search.py
"""
import sys

import google.generativeai as genai

from bmo import config

genai.configure(api_key=config.GEMINI_API_KEY)

Q = "من هي شركة بيمو؟ اعمل لي بحث في جوجل عن آخر أخبارها"

tools = [
    {"google_search_retrieval": {"dynamic_retrieval_config": {"mode": "MODE_DYNAMIC"}}},
]

try:
    model = genai.GenerativeModel(model_name=config.GEMINI_MODEL)
    resp = model.generate_content(
        Q,
        tools=tools,
        safety_settings={
            "HARM_CATEGORY_HARASSMENT": "BLOCK_NONE",
        },
    )
    print("=== SUCCESS: search tool accepted ===")
    print("REPLY:", resp.text[:500])
    meta = getattr(resp, "grounding_metadata", None)
    if meta and meta.grounding_attributions:
        print("GROUNDED with", len(meta.grounding_attributions), "sources")
        for s in meta.grounding_attributions[:5]:
            u = s.web_source_uri if hasattr(s, "web_source_uri") else ""
            t = (s.web_source_title or "") if hasattr(s, "web_source_title") else ""
            print("  -", t, "|", u)
    else:
        print("(no grounding metadata -> tool was ignored)")
except Exception as exc:  # noqa: BLE001
    print("FAILED:", str(exc)[:600])
