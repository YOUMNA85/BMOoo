// ============================================================================
//  BMO  -  ESP32-S3 voice assistant firmware
// ----------------------------------------------------------------------------
//  Hardware:
//    * ESP32-S3  (Arduino-esp32 core >= 3.0 which ships the new I2S.h lib)
//    * INMP441   - I2S digital MEMS microphone
//    * MAX98357A - I2S mono Class-D speaker amplifier
//    * 1 push button wired to G0 (BOOT) with internal pull-up
//
//  One-button flow:
//    1. Press & HOLD  -> BMO records SAMPLE_RATE audio for RECORD_MS.
//    2. Release       -> the PCM is POSTed to the Flask server (/ask) and
//       BMO plays the returned WAV voice reply on the speaker.
//
//  Pin map (ESP32-S3  <->  device pin)
//    INMP441 :  WS  -> GPIO11    SD -> GPIO16    SCK -> GPIO12   GND/3V3
//    MAX98357: LRC -> GPIO14    DIN-> GPIO45    BCLK-> GPIO15   GND/3V3
//    Button  :  G0 <-> GND
//
//  !!! EDIT YOUR Wi-Fi AND SERVER IP IN  bmo_config.ino  FIRST !!!
// ============================================================================

#include <WiFi.h>
#include <HTTPClient.h>
#include <I2S.h>

#include "bmo_config.ino"

// --------------------------------------------------------------------------- //
//  I2S pin definitions
// --------------------------------------------------------------------------- //
// Microphone (INMP441)  - data IN
#define MIC_I2S_WS    11   // LRC / WS
#define MIC_I2S_SD    16   // serial data
#define MIC_I2S_SCK   12   // BCLK

// Speaker (MAX98357A)   - data OUT
#define SPK_I2S_WS    14   // LRC
#define SPK_I2S_DIN   45   // serial data
#define SPK_I2S_SCK   15   // BCLK

#define BUTTON_PIN    0     // G0 / BOOT, internal pull-up, LOW when pressed
#define RECORD_MS     3000  // how long we record per press

#define SAMPLE_RATE   16000 // 16 kHz mono 16-bit (server expects this)

// --------------------------------------------------------------------------- //
//  Globals
// --------------------------------------------------------------------------- //
I2SClass i2s;

// 3 s * 16 kHz * 2 bytes/16-bit = 96 KB
uint8_t recordBuf[RECORD_MS * (SAMPLE_RATE / 1000) * 2 + 512];
size_t  recordLen = 0;

// --------------------------------------------------------------------------- //
//  I2S init helpers  (pins passed as:  ws, bclk, din, dout )
// --------------------------------------------------------------------------- //
void startI2S_Input() {
  i2s.deinit();
  bool ok = i2s.begin(
      I2S_MODE_RX, SAMPLE_RATE, I2S_BITS_PER_SAMPLE_16BIT,
      I2S_CHANNEL_FORMAT_SLOT, I2S_DATA_BIT_ORDER_MSBFIRST,
      I2S_SLOT_MASK_LEFT_ENABLE, I2S_SLOT_WIDTH_16BIT,
      MIC_I2S_WS, MIC_I2S_SCK, MIC_I2S_SD, -1);
  Serial.printf("I2S RX (mic) : %s\n", ok ? "OK" : "FAIL");
}

void startI2S_Output() {
  i2s.deinit();
  bool ok = i2s.begin(
      I2S_MODE_TX, SAMPLE_RATE, I2S_BITS_PER_SAMPLE_16BIT,
      I2S_CHANNEL_FORMAT_SLOT, I2S_DATA_BIT_ORDER_MSBFIRST,
      I2S_SLOT_MASK_LEFT_ENABLE, I2S_SLOT_WIDTH_16BIT,
      SPK_I2S_WS, SPK_I2S_SCK, -1, SPK_I2S_DIN);
  if (ok) i2s.enableMute();
  Serial.printf("I2S TX (spk) : %s\n", ok ? "OK" : "FAIL");
}

// --------------------------------------------------------------------------- //
void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== BMO booting up... ===");

  pinMode(BUTTON_PIN, INPUT_PULLUP);

  // ---- Wi-Fi ----
  WiFi.mode(WIFI_STA);
  WiFi.setHostname("bmo");
  WiFi.begin(BMO_WIFI_SSID, BMO_WIFI_PASS);
  Serial.print("Connecting to \""); Serial.print(BMO_WIFI_SSID); Serial.print("\" ... ");
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED) {
    if (millis() - t0 > 15000) {
      Serial.println(" timed out");
      Serial.println("Checking Wi-Fi SSID / password in bmo_config.ino");
      // keep trying anyway
    }
    delay(400);
    Serial.print('.');
  }
  Serial.println(" OK");
  Serial.print("  local IP: ");
  Serial.println(WiFi.localIP());
  Serial.printf("  server  : %s:%u\n", BMO_SERVER, BMO_PORT);

  // Start with the speaker initialized (idle, muted) so the amp is happy.
  startI2S_Output();
  Serial.println("I2S ready. HOLD the button to talk to BMO!");
}

// --------------------------------------------------------------------------- //
//  Record AUDIO from the microphone into recordBuf.
// --------------------------------------------------------------------------- //
void recordMic() {
  startI2S_Input();
  recordLen = 0;
  const uint32_t t0 = millis();
  Serial.print("BMO: I'm listening ... (keep HOLDING the button) ");

  // Stop early if the user releases the button, otherwise RECORD_MS cap.
  while (millis() - t0 < RECORD_MS && (digitalRead(BUTTON_PIN) == LOW)) {
    int n = i2s.readBytes(reinterpret_cast<char*>(recordBuf) + recordLen,
                          sizeof(recordBuf) - recordLen);
    if (n > 0) recordLen += n;
  }
  Serial.printf("recorded %u bytes of PCM\n", (unsigned)recordLen);
}

// --------------------------------------------------------------------------- //
//  POST PCM to /ask, then stream the returned WAV out to the speaker.
//  The server sends a 16 kHz / 16-bit / mono WAV; we skip the 44-byte
//  RIFF header and feed the raw PCM straight to I2S.
// --------------------------------------------------------------------------- //
void sendAndPlay() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi is down. Reconnecting...");
    WiFi.reconnect();
    delay(2000);
    if (WiFi.status() != WL_CONNECTED) {
      Serial.println("  still down - giving up this turn.");
      return;
    }
  }

  HTTPClient http;
  String url = "http://" + String(BMO_SERVER) + ":" + String(BMO_PORT) + "/ask";
  Serial.print("BMO: sending question to server... ");
  http.begin(url);
  http.addHeader("Content-Type", "application/octet-stream");
  http.addHeader("Content-Length", String(recordLen));

  int code = http.POST(recordBuf, recordLen);
  Serial.printf("HTTP %d\n", code);
  if (code != HTTPC_CODE_OK) {
    Serial.printf("  error body: %s\n", http.errorToString(code).c_str());
    http.end();
    return;
  }

  int len = http.getSize();
  Serial.printf("BMO: got %d bytes of audio, playing...\n", len);

  WiFiClient* stream = http.getStreamPtr();
  if (!stream) { http.end(); return; }

  // Switch I2S to output and unmute, then feed the WAV body.
  startI2S_Output();
  i2s.enableMute(false);

  // Skip the 44-byte WAV header.
  uint8_t hdr[44];
  stream->readBytes(hdr, 44);

  // Drain everything from the HTTP stream as raw PCM.
  uint8_t tmp[1024];
  int n;
  int played = 0;
  while (http.connected() && (n = stream->readBytes(tmp, sizeof(tmp))) > 0) {
    i2s.write(tmp, n);
    played += n;
  }
  i2s.enableMute(true);
  Serial.printf("BMO: done, played %d bytes\n", played);
  http.end();
}

// --------------------------------------------------------------------------- //
//  Button state machine
// --------------------------------------------------------------------------- //
void loop() {
  const bool pressed = (digitalRead(BUTTON_PIN) == LOW);

  static uint32_t lastChange = 0;
  static bool     lastPressed = false;
  static bool     awaitingRelease = false;

  // Debounce: act only after the button state has been stable for 40 ms.
  if (pressed != lastPressed) {
    lastPressed = pressed;
    lastChange = millis();
  }
  if (millis() - lastChange < 40) return;

  // 1) Rising edge (fresh press) -> record (blocks until release or RECORD_MS).
  if (pressed && !awaitingRelease) {
    recordMic();
    awaitingRelease = true;   // we now own this turn; wait for a clean release
    return;
  }

  // 2) Clean release (debounced) after a capture -> ask the server and play.
  if (awaitingRelease && !pressed) {
    if (recordLen > 0) sendAndPlay();
    recordLen = 0;
    awaitingRelease = false;
  }
}
