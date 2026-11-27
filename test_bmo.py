#!/usr/bin/env python3
"""Quick laptop test for the BMO server (no microphone needed).

Type sentences at the prompt; you'll see BMO's text reply and (if you
installed ffplay/mpv/audio player) you'll hear the voice.

Run:  python test_bmo.py
"""

import json
import os
import sys
import urllib.parse
import urllib.request

BASE = os.environ.get("BMO_BASE", "http://127.0.0.1:5000")

POST_HEADERS = {"Content-Type": "application/json"}


def chat(text: str) -> str:
    req = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"text": text, "voice": False}).encode("utf-8"),
        headers=POST_HEADERS,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))["reply"]


def chat_with_voice(text: str) -> None:
    """Post with voice=true, save the returned WAV and try to play it."""
    req = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"text": text, "voice": True}).encode("utf-8"),
        headers=POST_HEADERS,
        method="POST",
    )
    out = os.path.join(os.path.dirname(__file__), "test_reply.wav")
    with urllib.request.urlopen(req, timeout=90) as resp:
        wav = resp.read()
    with open(out, "wb") as f:
        f.write(wav)
    print(f"  -> WAV saved to {out} ({len(wav)} bytes)")
    _play(out)


def _play(wav_path: str):
    import subprocess
    for cmd in (
        ["ffplay", "-nodisp", "-autoexit", wav_path],
        ["mpv", wav_path],
        ["afplay", wav_path],
        ["start", wav_path],   # Windows
    ):
        try:
            subprocess.run(cmd, check=False)
            return
        except Exception:  # noqa: BLE001
            continue
    print("  (no player found; open the WAV manually)")


def main():
    print("BMO server test.  Type 'voice' to hear replies out loud.")
    print(f"  server: {BASE}\n")
    try:
        with urllib.request.urlopen(BASE + "/test", timeout=60) as r:
            r.read(0)  # warm up
        print("[hello] server is up.\n")
    except Exception as exc:  # noqa: BLE001
        print(f"[error] cannot reach server at {BASE}: {exc}")
        sys.exit(1)

    try:
        while True:
            line = input("you > ").strip()
            if not line:
                continue
            if line.lower() in ("q", "quit", "exit"):
                break
            if line.lower() in ("hello test",):
                chat_with_voice("اخبارك")
                continue
            if line.lower() == "voice":
                chat_with_voice("اخبارك النهارده")
                continue
            try:
                reply = chat(line)
                print(f"BMO > {reply}\n")
            except Exception as exc:  # noqa: BLE001
                print(f"[error] {exc}\n")
    except (KeyboardInterrupt, EOFError):
        print("\nbye-bye, BMO going to play now.")


if __name__ == "__main__":
    main()
