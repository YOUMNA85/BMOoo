# -*- coding: utf-8 -*-
"""Benchmark gemini models: time to first full reply for a short prompt."""
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bmo import config  # noqa: E402

key = config.GEMINI_API_KEY
QUESTION = "اشرحلي باختصار ايه هي لغة بايثون"
body = json.dumps(
    {"contents": [{"role": "user", "parts": [{"text": QUESTION}]}]}
).encode("utf-8")

MODELS = [
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3-flash-preview",
]

for name in MODELS:
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + name
        + ":generateContent?key="
        + key
    )
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            d = json.loads(r.read())
        reply = d["candidates"][0]["content"]["parts"][0]["text"]
        print("%-24s OK    %6.1fs  len=%d  %s" % (
            name, time.time() - t0, len(reply), reply[:60].replace("\n", " ")))
    except urllib.error.HTTPError as e:
        print("%-24s HTTP-%d  %6.1fs  %s" % (
            name, e.code, time.time() - t0,
            e.read().decode(errors="ignore")[:80].replace("\n", " ")))
    except Exception as e:
        print("%-24s FAIL  %6.1fs  %s" % (name, time.time() - t0, str(e)[:80]))
