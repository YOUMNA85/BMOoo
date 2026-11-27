#!/usr/bin/env python3
"""BMO voice assistant - Flask server.

Endpoints
---------
GET  /            -> health / status
POST /chat        -> JSON {"text": "...", "history": [...]}
                   returns JSON {"reply": "..."} and can stream a WAV
POST /ask         -> raw audio body (WAV/PCM) from the ESP32 mic
                   returns WAV audio (16 kHz / 16-bit / mono) to play
POST /tts         -> JSON {"text": "..."} -> WAV audio (local testing)
GET  /test        -> plays a canned welcome voice out loud (browser test)

Run:  python bmo_server.py
"""

import logging
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from urllib.parse import quote

# Allow running from the project root: `python bmo_server.py`
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_file

from bmo import config
from bmo import gemini as bmo_gemini
from bmo import llm as bmo_llm
from bmo import tts as bmo_tts

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s: %(message)s",
)
log = logging.getLogger("bmo.server")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024  # 15 MB max upload


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _wav_response(wav_path: str):
    """Send a WAV file back with the exact format the ESP32 expects."""
    return send_file(
        wav_path,
        mimetype="audio/wav",
        as_attachment=False,
        download_name="bmo_reply.wav",
        conditional=True,
    )


def _friendly_llm_error(exc: Exception) -> str:
    """Turn a provider-specific exception into a short, actionable message."""
    msg = str(exc)
    lower_msg = msg.lower()
    if any(marker in lower_msg for marker in ("429", "quota", "rate limit", "resource_exhausted")):
        return "Limit is reached. Please try again later."
    if "api key not valid" in lower_msg or "api_key_invalid" in lower_msg or "rejected the key" in lower_msg:
        return "I can't connect to the AI service right now. Please check the API key."
    return "I'm having trouble right now. Please try again in a moment."


def _strip_emoji(text: str) -> str:
    cleaned = "".join(
        char for char in text
        if unicodedata.category(char) not in {"So", "Sk"}
        and char not in {"\u200d", "\ufe0e", "\ufe0f", "\u20e3"}
        and not 0xE0020 <= ord(char) <= 0xE007F
    )
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"[ \t]+([,.!?;:،؛؟])", r"\1", cleaned)
    return cleaned.strip()


def _save_upload_to_wav() -> tuple[bytes, str] | None:
    """Turn the request body (WAV or raw PCM) into a clean WAV blob.

    Returns (wav_bytes, mime). If the body is already a WAV, it is used
    as-is. If it is raw PCM (ESP32 often streams raw I2S data), it is
    wrapped with a 44-byte WAV header.
    """
    data = request.get_data(cache=True)
    if not data:
        return None

    # Already a WAV?
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return data, "audio/wav"

    content_type = (request.mimetype or "").lower()
    raw_audio_types = {"audio/pcm", "audio/l16", "audio/raw"}
    if content_type.startswith("audio/") and content_type not in raw_audio_types:
        suffix = {
            "audio/webm": ".webm",
            "audio/ogg": ".ogg",
            "audio/mp4": ".mp4",
            "audio/mpeg": ".mp3",
        }.get(content_type, ".audio")
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = os.path.join(temp_dir, "recording" + suffix)
            wav_path = os.path.join(temp_dir, "recording.wav")
            with open(source_path, "wb") as source_file:
                source_file.write(data)
            result = subprocess.run(
                [
                    bmo_tts._find_ffmpeg(), "-hide_banner", "-loglevel", "error",
                    "-y", "-i", source_path, "-ar", str(config.MIC_SAMPLE_RATE),
                    "-ac", "1", "-sample_fmt", "s16", wav_path,
                ],
                capture_output=True,
                text=True,
            )
            if result.returncode:
                raise ValueError(result.stderr.strip() or "unsupported audio format")
            with open(wav_path, "rb") as wav_file:
                return wav_file.read(), "audio/wav"

    # Assume raw 16-bit mono little-endian PCM.
    sr = config.MIC_SAMPLE_RATE
    import io
    import struct

    buf = io.BytesIO()
    data_len = len(data)
    buf.write(b"RIFF")
    buf.write(struct.pack("<I", 36 + data_len))
    buf.write(b"WAVE")
    buf.write(b"fmt ")
    buf.write(struct.pack("<I", 16))          # fmt chunk size
    buf.write(struct.pack("<H", 1))           # PCM
    buf.write(struct.pack("<H", 1))           # mono
    buf.write(struct.pack("<I", sr))          # sample rate
    buf.write(struct.pack("<I", sr * 2))      # byte rate
    buf.write(struct.pack("<H", 2))           # block align
    buf.write(struct.pack("<H", 16))          # bits per sample
    buf.write(b"data")
    buf.write(struct.pack("<I", data_len))
    buf.write(data)
    return buf.getvalue(), "audio/wav"


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #
@app.get("/")
def index():
    """Interactive BMO chat page (talk with the mic or type)."""
    page = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "bmo", "web", "chat.html")
    if os.path.isfile(page):
        return send_file(page)
    return jsonify({"error": "chat page not found"})


@app.get("/image.png")
def bmo_image():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "image.png")
    if os.path.isfile(path):
        return send_file(path, mimetype="image/png")
    return jsonify({"error": "BMO image not found"}), 404


@app.get("/voice/<name>")
def voice_sample(name):
    """Playable MP3 samples of BMO's candidate voices: /voice/salma, /voice/shakir"""
    path = os.path.join(config.AUDIO_OUT_DIR, f"voice_{name}.mp3")
    if os.path.isfile(path):
        return send_file(path)
    return jsonify({"error": f"voice sample '{name}' not found"}), 404


@app.get("/status")
def status():
    return jsonify(
        {
            "name": "BMO voice assistant",
            "status": "ok",
            "api_key": "set" if config.GEMINI_API_KEY else "MISSING",
            "llm_provider": bmo_llm._provider(),
            "model": config.GEMINI_MODEL,
            "tts_engine": config.TTS_ENGINE,
        }
    )


@app.post("/chat")
def chat():
    """Text in -> BMO text out. Optionally returns a WAV if `voice=true`."""
    payload = request.get_json(silent=True) or {}
    text = (payload.get("text") or "").strip()
    history = payload.get("history") or None
    want_voice = bool(payload.get("voice", False))
    voice_name = payload.get("voice_name") or None

    if not text:
        return jsonify({"error": "empty 'text'"}), 400

    log.info("CHAT  %r (provider=%s)", text, bmo_llm._provider())
    try:
        reply = bmo_llm.ask(text, history=history)
    except Exception as exc:  # noqa: BLE001
        log.error("LLM error: %s", exc)
        return jsonify({"error": _friendly_llm_error(exc)}), 502
    reply = _strip_emoji(reply)

    if want_voice:
        audio = bmo_tts.synthesize(reply, voice=voice_name)
        resp = _wav_response(audio["wav"])
        # Header values must be latin-1 -> percent-encode the Arabic reply.
        resp.headers["X-BMO-Reply"] = quote(reply, safe="")
        return resp

    return jsonify({"reply": reply, "text": reply})


@app.post("/ask")
def ask():
    """Raw audio (WAV or raw PCM) in -> WAV voice out."""
    try:
        result = _save_upload_to_wav()
    except (RuntimeError, ValueError) as exc:
        return jsonify({"error": f"could not process audio: {exc}"}), 400
    if not result:
        return jsonify({"error": "no audio in request body"}), 400

    wav_bytes, _mime = result
    voice_name = request.headers.get("X-BMO-Voice") or None
    log.info("ASK   received %d bytes of audio", len(wav_bytes))
    try:
        transcript, reply = bmo_gemini.ask_gemini_with_audio(wav_bytes)
    except Exception as exc:  # noqa: BLE001
        log.error("Gemini audio error: %s", exc)
        return jsonify({"error": _friendly_llm_error(exc)}), 502
    reply = _strip_emoji(reply)

    audio = bmo_tts.synthesize(reply, voice=voice_name)
    resp = _wav_response(audio["wav"])
    resp.headers["X-BMO-Reply"] = quote(reply, safe="")  # latin-1 safe
    resp.headers["X-BMO-Transcript"] = quote(transcript, safe="")
    return resp


@app.post("/tts")
def tts():
    """Local testing: type any text, get BMO's voice back."""
    payload = request.get_json(silent=True) or {}
    text = (payload.get("text") or "").strip()
    if not text:
        return jsonify({"error": "empty 'text'"}), 400
    audio = bmo_tts.synthesize(text, voice=payload.get("voice_name"))
    return _wav_response(audio["wav"])


@app.get("/test")
def test():
    """A canned welcome so you can hear BMO in a browser instantly."""
    audio = bmo_tts.synthesize(
        "مرحبا! أنا بيمو، أنا هاخدك في مغامرة عظيمة.",
        voice=request.args.get("voice_name"))
    return _wav_response(audio["wav"])


# --------------------------------------------------------------------------- #
# Optional: play audio locally (nice for a quick laptop test, no browser)
# --------------------------------------------------------------------------- #
def _play_locally(wav_path: str):
    for cmd in (
        ["ffplay", "-nodisp", "-autoexit", wav_path],
        ["afplay", wav_path],
        ["start", "wav", wav_path],
        ["powershell", "-NoProfile", "-Command",
         f"Add-Type -AssemblyName System.Speech; (New-Object System.Speech.SpeechSynthesizer).Speak('{wav_path}')"],
    ):
        try:
            import subprocess
            subprocess.run(cmd, check=False)
            return
        except Exception:  # noqa: BLE001
            continue
    log.info("No local player found; WAV saved at %s", wav_path)


if __name__ == "__main__":
    print("=" * 60)
    print("  BMO voice assistant server")
    print(f"  gemini model : {config.GEMINI_MODEL}")
    print(f"  tts engine   : {config.TTS_ENGINE}")
    print(f"  api key      : {'set' if config.GEMINI_API_KEY else 'MISSING (set .env)'}")
    print(f"  listening on : http://{config.HOST}:{config.PORT}")
    print(f"  test voice   : http://YOUR_LAN_IP:{config.PORT}/test")
    print("=" * 60)
    try:
        # threaded=True so the ESP32 / browser can hit multiple routes at once.
        app.run(host=config.HOST, port=config.PORT, threaded=True, debug=False)
    except KeyboardInterrupt:
        print("\nBMO is going to sleep... bye!")
