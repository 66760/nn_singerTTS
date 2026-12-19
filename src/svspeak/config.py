from __future__ import annotations

import os
import sys
from pathlib import Path

# Repository root: .../nn_singertts.  In a PyInstaller build the model/resources live next
# to the frozen executable (models) and inside the bundle (svspeak/resources).
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "svspeak" / "resources"
else:
    ROOT = Path(__file__).resolve().parents[2]
    RESOURCE_DIR = Path(__file__).resolve().parent / "resources"

# Dataset locations (override with environment variables if needed).
BZNSYP_DIR = Path(os.environ.get("SVSPEAK_BZNSYP", ROOT / "database" / "BZNSYP"))
LJSPEECH_DIR = Path(os.environ.get("SVSPEAK_LJSPEECH", ROOT / "database" / "LJSpeech_IPA"))
WORK_DIR = Path(os.environ.get("SVSPEAK_WORK", ROOT / "work"))
OUTPUT_DIR = Path(os.environ.get("SVSPEAK_OUTPUT", ROOT / "outputs"))

# Synthesizer V constants.
BLICKS_PER_QUARTER = 705_600_000
DEFAULT_BPM = 120.0
BLICKS_PER_SECOND = int(BLICKS_PER_QUARTER * DEFAULT_BPM / 60.0)  # 1_411_200_000
FRAME_PERIOD = 0.01  # 10 ms frame grid used by the prosody model

# Default voicebank reference written into the .svp (Synthesizer V 2.3.1).
# Explicit test/render voicebank (Shian AI 2).  NOT applied by default any more: generated
# projects leave the voicebank unassigned so each SynthV user can pick any installed bank.
DEFAULT_VOICE = {
    "name": "MEDIUM5·Shian AI 2",
    "language": "mandarin",
    "languageOverride": "",
    "backendType": "SVR3",
    "version": "205",
}

# Unassigned voicebank placeholder. SynthV opens this with "选择歌声…" (no default singer);
# the user picks whatever bank they own. Rendering requires a bank to be selected in SynthV.
NEUTRAL_VOICE = {
    "name": "",
    "language": "mandarin",
    "languageOverride": "",
    "backendType": "",
    "version": "-2",
}

# Pause length in seconds for pause levels 0..3 (minor / clause / sentence).
PAUSE_SECONDS = {0: 0.0, 1: 0.14, 2: 0.28, 3: 0.45}

# English LJSpeech subset cap in seconds (first N utterances by id). 0 = use the full dataset.
# Override with SVSPEAK_LJSPEECH_SECONDS for quick experiments.
LJSPEECH_SUBSET_SECONDS = float(os.environ.get("SVSPEAK_LJSPEECH_SECONDS", "0"))  # 0 = all (~24 h)

# Chinese subset size for feature extraction / training. 0 means all usable utterances.
ZH_FEATURE_LIMIT = int(os.environ.get("SVSPEAK_ZH_LIMIT", "0"))

# Default model checkpoint (expanded full-data v2 model). Older runs can still be selected explicitly.
DEFAULT_CHECKPOINT = Path(os.environ.get("SVSPEAK_CHECKPOINT", str(WORK_DIR / "checkpoints" / "prosody_v2.pt")))
