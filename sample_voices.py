# -*- coding: utf-8 -*-
"""Generate voice samples for the Egyptian edge-tts voices so the user
can listen and pick a favorite.  Saves MP3s to server/audio/.

Run:  .venv\Scripts\python sample_voices.py
Then open the MP3s (double-click) to hear:
    server/audio/voice_萨拉.mp3   (female, friendly)
    server/audio/voice_شاكير.mp3 (male)
    server/audio/voice_ناجي.mp3   (male, warm)
"""
import asyncio
import os

import edge_tts

from bmo import config  # noqa: E402

SAMPLE = (
    "أهلا يا صديقي الغالي! أنا بيمو، الكونسوال اللطيف. "
    "إيه أخبارك النهارده؟ أنا مبسوط أوي إنك معايا دلوقتي! "
    "قولي أي سؤال وأنا هجاوبك بسرعة البرق! ههههه!"
)

VOICES = {
    "voice_salma": "ar-EG-SalmaNeural",    # بنت مصرية - لطيفة
    "voice_shakir": "ar-EG-ShakirNeural",  # ولد مصري
}


async def main() -> None:
    os.makedirs(config.AUDIO_OUT_DIR, exist_ok=True)
    for filename, voice in VOICES.items():
        path = os.path.join(config.AUDIO_OUT_DIR, filename + ".mp3")
        try:
            await edge_tts.Communicate(SAMPLE, voice).save(path)
            print("saved:", path, "(voice:", voice + ")")
        except Exception as exc:  # noqa: BLE001
            print("FAILED", voice, "->", exc)


asyncio.run(main())
