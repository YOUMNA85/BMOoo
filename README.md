#  BMO  -  a cute voice assistant that sounds like the game console from Adventure Time 🎮

**BMO** is a two-part voice assistant:

* A small **Python Flask server** running on your laptop that does all the "thinking":
  * Gemini API (via `google-generativeai`) — the brain, tuned with a BMO personality
    (cute, innocent, Egyptian Arabic, very short 1‑2 sentence replies).
  * `gtts` (or `edge-tts`) — turns the reply into a spoken voice.
* An **ESP32-S3** microcontroller that:
  * listens on an INMP441 I2S microphone when you press a button,
  * POSTs the 16 kHz / 16-bit mono PCM to the server,
  * plays back the WAV reply on a MAX98357A I2S speaker.

---

## 1.  Project file tree

```
BMO/
├── bmo_server.py                 # Flask server (text/chat + audio endpoints)
├── bmo/                          # Python package used by the server
│   ├── __init__.py
│   ├── config.py                 # env / api-key / prompt configuration
│   ├── envfile.py                # minimal .env loader
│   ├── gemini.py                 # Gemini API wrapper + STT-with-audio
│   └── tts.py                    # gtts / edge-tts + WAV conversion
├── test_bmo.py                   # browser / CLI test harness (no HW needed)
├── requirements.txt              # Python dependencies
├── .env.example                  # copy-and-fill env file
├── .env                          # local env (already has your API key)
├── esp32/
│   └── BMO/
│       ├── bmo.ino               # main ESP32 firmware
│       └── bmo_config.ino        # Wi-Fi + server IP (edit this!)
└── README.md
```

The server saves generated WAVs to `server/audio/*.wav` automatically.

---

## 2.  Hardware & wiring

### 2.1  Bill of materials

| Item | Qty | Notes |
|---|---|---|
| ESP32-S3 dev board | 1 | Anything with 4+ free GPIOs (DevKitC-1, N16R8, or "Super Mini" 12x12 module all work) |
| INMP441 digital MEMS mic | 1 | I2S, 3.3 V |
| MAX98357A I2S Class-D amp | 1 | 3.3 V mono (5 mW - 3 W) |
| 8 Ω 3 W speaker | 1 | |
| Push button | 1 | |
| Jumper wires, 3.3 V / 5 V rails | – | |

### 2.2  Wiring diagram

```
            ┌─────────────────────────┐
            │       ESP32-S3          │
            │                         │
 INMP441 ───┼─ 3V3 ┐                  │
            │   GND ├─────────────────┤
            │   WS  ├─ GPIO 11  ◄─────┼─── MAX98357A  LRC  (GPIO14)
            │   SD  ├─ GPIO 16  ◄──┐  │
            │   SCK ├─ GPIO 12  ◄──┼──┤
            │       │       │      │  │
            │       │       │      │  │  MAX98357A
            │       │       │      └──┤   DIN   ─ GPIO 45
            │       │                └─┤   BCLK  ─ GPIO 15
            │                          │   GND   ─ GND
            │                          │   3V3   ─ 3V3
            │                          │   Gain  ─ pull HIGH (23 dB) for 3 W
            │                          │   SD_MODE ─ pull HIGH (digital)
            │                          │
 G0 (BOOT)  ├─ GPIO  0 ── button ── GND (internal pull-up)
            │
            └─────────────────────────┘
```

### 2.3  Pin-map table

| ESP32-S3 pin | Device pin | Notes |
|---|---|---|
| GPIO 11 | INMP441 **WS** (LRC) |  |
| GPIO 16 | INMP441 **SD** |  |
| GPIO 12 | INMP441 **SCK** (BCLK) |  |
| 3V3   | INMP441 **VDD** |  |
| GND   | INMP441 **GND** |  |
| GPIO 14 | MAX98357A **LRC** |  |
| GPIO 45 | MAX98357A **DIN** |  |
| GPIO 15 | MAX98357A **BCLK** |  |
| 3V3   | MAX98357A **VDD** / **VS** |  |
| GND   | MAX98357A **GND** / **SPKG** |  |
| 3V3/5V| MAX98357A **Gain** | HIGH = +23 dB (3 W) |
| 3V3   | MAX98357A **SD** | HIGH = digital input mode |
| G0 (BOOT) | button | other button pin to GND (internal pull-up) |

> **Speaker wiring:** connect your 8 Ω speaker to MAX98357A **L/R+** and **L/R−**.
> Use a small wire-wrapped 5 V rail for the amp if the board's 3V3 can't supply ~200 mA.

---

## 3.  Python server — install & run

### 3.1  Prerequisites
* Python **3.9 – 3.13** (3.14 works with warnings).
* A **valid Google Gemini API key**: https://aistudio.google.com/app/apikey
  (A real Gemini key starts with `AIza...`.)
> ⚠️ **About your current key** (`sk-ae4cea3ff08cc22d340ec306b5df`): Google
> rejects it for *every* model with `API_KEY_INVALID`, and its `sk-...`
> prefix is the OpenAI key format, **not** a Gemini key. Until you paste a real
> `AIza...` key into `.env`, `/chat` and `/ask` return a friendly error saying
> exactly this. Everything else (TTS, `/tts`, `/test`, ESP32 firmware) still
> works without a valid key.

### 3.2  Install

```powershell
cd E:\Program\BMO
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

> On Apple Silicon / Linux replace `python` with `python3`.
> Optional audio player for `test_bmo.py`: `winget install FFmpeg` or
> `winget install mpv` (Linux: `sudo apt install ffplay`).

### 3.3  Configure `.env`

Edit `.env` (create it from `.env.example`) and put your real key in:

```ini
GEMINI_API_KEY=AIzaSy...your_real_key...   # must start with "AIza"
GEMINI_MODEL=gemini-2.0-flash   # gemini-1.5-flash is deprecated
TTS_ENGINE=gtts
HOST=0.0.0.0
PORT=5000
```

To switch to the *prettier* Egyptian voice from Microsoft Edge:

```ini
TTS_ENGINE=edge-tts
EDGE_TTS_VOICE=ar-EG-SalaaNeural
```

(requires `edge-tts` to be uncommented in `requirements.txt`).

### 3.4  Run

```powershell
python bmo_server.py
```

You should see:

```
============================================================
  BMO voice assistant server
  gemini model : gemini-1.5-flash
  tts engine   : gtts
  api key      : set
  listening on : http://0.0.0.0:5000
  test voice   : http://YOUR_LAN_IP:5000/test
============================================================
```

Find your laptop IP (Windows: `ipconfig`, Windows PowerShell:
`Get-NetIPAddress | ? {$_.IPAddress -like '192.*'}`).

### 3.5  Test without hardware

```powershell
python test_bmo.py
```

Then at a prompt type e.g. `اخبارك` — you'll see BMO reply in the console, and
if a local audio player is installed, hear it.

Quick browser check: open your browser and navigate to
`http://<YOUR_LAN_IP>:5000/test` — BMO will say *"مرحبا! أنا بيمو…"*.

---

## 4.  ESP32-S3 firmware

### 4.1  Arduino IDE setup

1. Install the latest **ESP32 Arduino Core** (≥ 3.0.0) —
   `File > Preferences > Additional boards-manager URLs`, add the esp32 URL,
   then `Boards Manager > install "esp32"`. The project uses the new
   `#include <I2S.h>` and `I2SClass i2s;` API which ships with core 3.x.
2. Pick the **"ESP32S3 Dev Module"** board.
3. Set **USB CDC On Boot = Enabled** (Tools menu) so `Serial.monitor` works on the same USB cable.
4. Set **Flash Size = 16MB**, **PSRAM = OPI PSRAM** (match your board).

### 4.2  Edit your values

Open `esp32/BMO/bmo_config.ino`:

```c
#define BMO_WIFI_SSID     "YOUR_WIFI_SSID"
#define BMO_WIFI_PASS     "YOUR_WIFI_PASSWORD"
#define BMO_SERVER        "192.168.1.100"   // <-- your laptop IP
#define BMO_PORT          5000
```

### 4.3  Flash

* Open `E:\Program\BMO\esp32\BMO\bmo.ino`.
* Pick port, then **Tools → Burn Bootloader** then **Sketch → Upload**.
* Open the Serial Monitor at **115200 baud**.

You should see:

```
=== BMO booting up... ===
Connecting to "YourSSID" ...
Wi-Fi OK. Local IP: 192.168.1.42
Server: 192.168.1.100:5000
I2S ready. HOLD the button to talk to BMO!
```

### 4.4  Usage

| Button action | What happens |
|---|---|
| **Press & hold** ~1 s | BMO records up to 3 s from the INMP441 (early stop on release) |
| **Release** | The PCM is wrapped & POSTed to `/ask` — the server sends it to Gemini, TTS, and streams WAV back. BMO speaks. |

---

## 5.  Server HTTP API (reference)

| Method & path | Body | Returns |
|---|---|---|
| `GET /` | – | JSON status (is the key set? which model?) |
| `POST /chat` | `{"text":"...","history":[...],"voice":false}` | `{"reply":"..."}` (text) — or a WAV if `voice:true` |
| `POST /ask` | raw bytes (WAV or raw 16-bit mono 16 kHz PCM) | WAV audio (16 kHz / 16-bit / mono) + `X-BMO-Reply` header |
| `POST /tts` | `{"text":"..."}` | WAV audio (useful for testing TTS alone) |
| `GET /test` | – | canned welcome WAV (browser test) |

The `/ask` route is what the ESP32 firmware uses.  Raw PCM is automatically
wrapped into a 44-byte WAV header on the server, so the firmware can simply
POST the `recordBuf` contents with `recordLen`.

### 5.1  Example with `curl`

```powershell
# text chat
curl -X POST http://localhost:5000/chat \
     -H "Content-Type: application/json" \
     -d '{"text":"اهلا بيمو","voice":false}'

# TTS for any sentence
curl -X POST http://localhost:5000/tts \
     -H "Content-Type: application/json" \
     -d '{"text":"اخبارك النهارده يا صاحبي"}' -o reply.wav

# canned BMO hello
curl http://localhost:5000/test -o hello.wav
```

---

## 6.  Troubleshooting

| Symptom | Likely cause |
|---|---|
| `Gemini error: API key invalid` | Key was rotated / mistyped. Edit `.env`. |
| `tts: no sound in browser` | Your browser needs a click to play audio (`/test`). Use `ffplay` for CLI. |
| Server can't be reached from ESP32 | Different Wi-Fi subnet, or laptop is asleep. Keep the laptop awake and on the same Wi-Fi; use the *correct* LAN IP. |
| Mic sounds like hiss or is silent | INMP441 **SD**/**WS**/**SCK** swapped; check pin map in §2.3. |
| Speaker buzzes but no speech | MAX98357 LRC / DIN / BCLK swapped, or Gain pin floating. Pull **Gain** HIGH, **SD** HIGH, **PAUSE** HIGH. |
| `I2S RX (mic): FAIL` | Pins already mapped to another peripheral. Move pins and rebuild. |
| First response is ~4 s slow | Gemini + TTS round-trip over Wi-Fi. Use `edge-tts` (shorter) or 5 GHz Wi-Fi on the ESP32. |

---

## 7.  BMO system prompt (tuning)

The personality prompt lives in `bmo/config.py :: BMO_SYSTEM_PROMPT`.
Tweak freely — you could, for example, add:

```
- لو في السؤال أي حاجة عن بيمو نفسه، بتقول "أنا بيمو، الكونسول اللي بيلعب معاك!"
- ممنوع تتكلم أكتر من 15 كلمة.
```

---

## 8.  Extending BMO

Ideas to make it more "BMO":

* **Two-button**: one for voice, one for "play a song on the speaker" (add an `I2S.write`
  path with a pre-loaded WAV).
* **Face on a small LCD**: draw happy/sad faces when BMO is thinking vs. replying.
* **LED ring**: pulse LEDs while recording, blink while speaking.
* **Local LLM**: swap `gemini.py` for an Ollama host and run it offline.

---

## License

MIT — do with it whatever. Have fun, and keep BMO's innocent energy. 🎮
#   B M O  
 #   B M O  
 #   B M O  
 #   B M O  
 "# BMOoo" 
"# BMOoo" 
