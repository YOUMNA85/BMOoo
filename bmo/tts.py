"""Text-to-speech for BMO.

Two engines, both producing an MP3, which is then converted to a small
16 kHz / 16-bit mono WAV (via ffmpeg) that the ESP32 can stream and play.

* gtts     - Google Translate TTS (default, no extra key, fast)
* edge-tts - Microsoft Edge TTS (nicer Egyptian voice, needs `edge-tts`)

Requires `ffmpeg` on PATH for the MP3 -> WAV conversion.
"""

import asyncio
import hashlib
import logging
import os
import shutil
import subprocess

from bmo import config

_log = logging.getLogger("bmo.tts")

os.makedirs(config.AUDIO_OUT_DIR, exist_ok=True)

# Short names (used by the web UI / ESP32) -> edge-tts voice ids.
VOICE_ALIASES = {
    "salma": "ar-EG-SalmaNeural",   # Egyptian female, friendly
    "shakir": "ar-EG-ShakirNeural",  # Egyptian male
}


def _text_language(text: str) -> str:
    letters = [char for char in text if char.isalpha()]
    arabic_letters = sum("\u0600" <= char <= "\u06ff" for char in letters)
    return "ar" if arabic_letters and arabic_letters * 2 >= len(letters) else "en"


def resolve_voice(name: str | None, language: str = "ar") -> str | None:
    """Map a short voice name to an Edge TTS voice for the reply language."""
    if language == "en":
        normalized = (name or "").lower()
        return "en-US-GuyNeural" if "shakir" in normalized or "guy" in normalized else "en-US-AriaNeural"
    if not name:
        return None
    key = name.strip().lower().replace("ar-eg-", "").replace("neural", "").replace("_", "")
    return VOICE_ALIASES.get(key, name if "Neural" in name else VOICE_ALIASES.get(key.split("_")[0]))


def _find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError) as exc:
        raise RuntimeError(
            "ffmpeg not found. Install project dependencies with "
            "python -m pip install -r requirements.txt"
        ) from exc


def _mp3_to_wav(mp3_path: str, wav_path: str) -> str:
    """Convert MP3 -> 16 kHz 16-bit mono WAV using ffmpeg."""
    cmd = [
        _find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
        "-i", mp3_path,
        "-ar", str(config.MIC_SAMPLE_RATE),
        "-ac", "1",
        "-sample_fmt", "s16",
        wav_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg conversion failed: {result.stderr}")
    return wav_path


def _tts_gtts(text: str, out_path: str, language: str) -> str:
    from gtts import gTTS

    gTTS(text=text, lang=language, slow=False).save(out_path)
    return out_path


def _tts_edge_tts(text: str, out_path: str, voice: str | None = None) -> str:
    import edge_tts

    voice = voice or config.EDGE_TTS_VOICE

    async def _run():
        communicate = edge_tts.Communicate(text, voice=voice)
        await communicate.save(out_path)

    asyncio.run(_run())
    return out_path


def synthesize(text: str, out_dir: str | None = None,
               voice: str | None = None) -> dict:
    """Synthesize `text` to a WAV for the ESP32.

    Args:
        voice: Optional edge-tts voice name, e.g. "ar-EG-SalmaNeural".
               Falls back to config.EDGE_TTS_VOICE (ignored for gtts).

    Returns:
        {"wav": <path>, "mp3": <path>, "text": <text>}
    """
    out_dir = out_dir or config.AUDIO_OUT_DIR
    os.makedirs(out_dir, exist_ok=True)

    language = _text_language(text)
    voice = resolve_voice(voice, language=language)
    suffix = ""
    if voice:
        suffix = "_" + voice.replace("ar-EG-", "").replace("Neural", "").lower()

    stem = "bmo_" + hashlib.md5((text + suffix).encode("utf-8")).hexdigest()[:10]
    mp3_path = os.path.join(out_dir, stem + suffix + ".mp3")
    wav_path = os.path.join(out_dir, stem + suffix + ".wav")

    if config.TTS_ENGINE == "edge-tts":
        try:
            _tts_edge_tts(text, mp3_path, voice=voice)
        except Exception as exc:  # noqa: BLE001
            _log.warning("edge-tts failed (%s); falling back to gtts", exc)
            _tts_gtts(text, mp3_path, language=language)
    else:
        _tts_gtts(text, mp3_path, language=language)

    _mp3_to_wav(mp3_path, wav_path)
    return {"wav": wav_path, "mp3": mp3_path, "text": text}
