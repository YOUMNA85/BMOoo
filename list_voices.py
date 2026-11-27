# -*- coding: utf-8 -*-
"""List all Arabic (ar-*) edge-tts voices currently available."""
import asyncio
import json
import re

import edge_tts


async def main() -> None:
    voices = await edge_tts.list_voices()
    ar = [v for v in voices if v["Locale"].lower().startswith("ar")]
    print(f"{len(ar)} arabic voices available:\n")
    for v in sorted(ar, key=lambda x: (x["Locale"].split("-")[1], x["Gender"])):
        print(f'  {v["ShortName"]:30} {v["Locale"]:10} {v["Gender"]}')
    # sanity: exact Salaa id?
    print()
    print("has SalaaNeural:", any("SalaaNeural" in v["ShortName"] for v in voices))
    print("has NaguyNeural:", any("NaguyNeural" in v["ShortName"] for v in voices))


asyncio.run(main())
