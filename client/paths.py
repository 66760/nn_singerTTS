"""Filesystem locations and small helpers shared by the client."""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

if getattr(sys, "frozen", False):
    # PyInstaller onedir: outputs/logs are writable next to the exe; the model and UI assets
    # are bundled in the internal data directory (sys._MEIPASS).
    ROOT = Path(sys.executable).resolve().parent
    BUNDLE = Path(getattr(sys, "_MEIPASS", ROOT))
else:
    ROOT = Path(__file__).resolve().parents[1]
    BUNDLE = ROOT
SRC = ROOT / "src"
TOOLS = ROOT / "tools"
CLIENT = ROOT / "client"
MODEL_PATH = BUNDLE / "models" / "prosody_v2.pt"
DEFAULT_OUT_DIR = ROOT / "outputs"
LOG_DIR = ROOT / "logs"
ASSETS = BUNDLE / "client" / "assets"
SYNTHV_EXE = Path(r"C:\Program Files\Synthesizer V Studio 2 Pro\synthv-studio.exe")
APP_NAME = "nn_singerTTS"
APP_TITLE = "nn_singerTTS · 虚拟歌姬说话语调教"
VERSION = "1.6.1"

for _p in (str(SRC), str(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def ensure_runtime_dirs() -> None:
    for d in (DEFAULT_OUT_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def timestamp_name() -> str:
    return "speech_" + time.strftime("%Y%m%d_%H%M%S")


def sanitize_filename(name: str, fallback: str | None = None) -> str:
    """Produce a safe Windows file stem (without extension)."""
    s = (name or "").strip()
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", s)
    s = s.strip(" .")
    if len(s) > 72:
        s = s[:72].rstrip(" .")
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    if s.upper() in reserved:
        s = "_" + s
    return s or (fallback or timestamp_name())
