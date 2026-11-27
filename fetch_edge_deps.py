# -*- coding: utf-8 -*-
"""Download missing deps for edge-tts from PyPI (manual resolver),
then install them locally with pip --no-index."""
import importlib
import json
import os
import subprocess
import urllib.request

TEMP = os.environ["TEMP"]
PKGS = {
    "aiosignal": "aiosignal",
    "multidict": "multidict",
    "yarl": "yarl",
    "frozenlist": "frozenlist",
    "propcache": "propcache",
    "attrs": "attr",
    "certifi": "certifi",
    "tabulate": "tabulate",
    "aiohappyeyeballs": "aiohappyeyeballs",
}


def score(u: dict) -> int:
    f = u["filename"]
    if "win_amd64" in f and "cp314" in f and "cp314t" not in f:
        return 100
    if "py3-none-any" in f:
        return 50
    if "py2.py3-none-any" in f:
        return 50
    if "none-any" in f:
        return 40
    return 0


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=300).read()


to_install = []
for pkg, mod in PKGS.items():
    try:
        importlib.import_module(mod)
        print(f"{pkg:16} already installed, skip")
        continue
    except Exception:
        pass
    info = json.loads(get(f"https://pypi.org/pypi/{pkg}/json"))
    wheels = [u for u in info["urls"] if u["packagetype"] == "bdist_wheel"]
    wheels.sort(key=score, reverse=True)
    best = next((u for u in wheels if score(u) > 0), None)
    if not best:
        print(f"{pkg:16} NO SUITABLE WHEEL")
        continue
    data = get(best["url"])
    path = os.path.join(TEMP, best["filename"])
    with open(path, "wb") as fh:
        fh.write(data)
    to_install.append(path)
    print(f"{pkg:16} downloaded {best['filename']} ({len(data)} bytes)")

print(f"\n{len(to_install)} wheels to install")
if to_install:
    r = subprocess.run(
        [os.path.join(os.environ["ProgramFiles"] if False else ".",
        ".venv", "Scripts", "python.exe")] if False else
        [".venv/Scripts/python.exe", "-m", "pip", "install",
         "--no-index", "--no-deps"] + to_install,
        capture_output=True, text=True,
    )
    print(r.stdout[-1500:] if r.stdout else "")
    print(r.stderr[-500:] if r.stderr else "")
    print("pip exit:", r.returncode)

# verify
try:
    import edge_tts  # noqa: F401
    print("edge_tts import OK")
except Exception as e:
    print("edge_tts import FAILED:", e)
