"""Full pitch transform: scale around a center and transpose, MIDI base + pitchDelta.

Unlike the per-curve ``pitchDelta`` scaling in :mod:`svspeak.curves` (which only multiplies
the relative cents values written into the .svp curve and leaves note pitches untouched),
this transform changes the **complete** pitch contour in MIDI/log-frequency space:

    full_pitch_midi = note.pitch + note.detune / 100 + pitchDelta / 100

1. Scale around ``center`` (MIDI note, 60 = C4, fractional allowed), in semitones:
       scaled = center + scale * (full_pitch_midi - center)
2. Then transpose up/down by ``shift`` semitones:
       new_full = scaled + shift

To keep fractional semitones while ``notes[].pitch`` stays an integer MIDI note, the new base
pitch is represented as ``round(base_new)`` plus ``notes[].detune`` in cents, and the
pitchDelta curve values are multiplied by ``scale``.  Held edge points outside notes are
scaled the same way.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

PITCH_CENTER_RANGE = (24.0, 96.0)   # MIDI note; C1..C7, default 60 = C4
PITCH_SCALE_RANGE = (0.50, 2.00)    # relative pitch interval multiplier around center
PITCH_SHIFT_RANGE = (-12.0, 12.0)   # semitones, applied after scaling

DEFAULT_PITCH_TRANSFORM = {"center": 60.0, "scale": 1.0, "shift": 0.0}

MIDI_MIN = 0
MIDI_MAX = 127


class PitchTransformError(ValueError):
    """Invalid pitch transform parameter."""


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _number(value: Any, name: str) -> float:
    try:
        f = float(value)
    except (TypeError, ValueError) as exc:
        raise PitchTransformError(f"音高变换参数 {name} 必须是数值。") from exc
    if not math.isfinite(f):
        raise PitchTransformError(f"音高变换参数 {name} 必须是有限数值。")
    return f


def normalize_pitch_transform(transform: Mapping[str, Any] | None = None) -> dict[str, float]:
    """Fill defaults and clamp center/scale/shift to supported ranges."""
    if transform is None:
        return dict(DEFAULT_PITCH_TRANSFORM)
    if not isinstance(transform, Mapping):
        raise PitchTransformError("音高变换参数必须是对象。")
    center = _number(transform.get("center", DEFAULT_PITCH_TRANSFORM["center"]), "center")
    scale = _number(transform.get("scale", DEFAULT_PITCH_TRANSFORM["scale"]), "scale")
    shift = _number(transform.get("shift", DEFAULT_PITCH_TRANSFORM["shift"]), "shift")
    return {
        "center": _clamp(center, *PITCH_CENTER_RANGE),
        "scale": _clamp(scale, *PITCH_SCALE_RANGE),
        "shift": _clamp(shift, *PITCH_SHIFT_RANGE),
    }


def apply_pitch_transform(plan: dict, *, center: float = 60.0, scale: float = 1.0,
                          shift: float = 0.0) -> dict:
    """Mutate + return plan: full-contour scaling around center, then semitone shift.

    ``plan["notes"]`` get new integer ``pitch`` + integer-cent ``detune``; the pitchDelta
    curve values are multiplied by ``scale``.  No-op for scale=1 and shift=0.  Extremely
    wide transforms are clamped to valid MIDI note range 0..127.
    """
    vals = normalize_pitch_transform({"center": center, "scale": scale, "shift": shift})
    center, scale, shift = vals["center"], vals["scale"], vals["shift"]
    if scale == 1.0 and shift == 0.0:
        return plan
    for note in plan.get("notes", []):
        old_base = float(note.get("pitch", 60)) + float(note.get("detune", 0) or 0) / 100.0
        target = center + scale * (old_base - center) + shift
        clipped = _clamp(target, MIDI_MIN, MIDI_MAX)
        new_pitch = int(math.floor(clipped + 0.5))
        new_pitch = max(MIDI_MIN, min(MIDI_MAX, new_pitch))
        residual_cents = (clipped - new_pitch) * 100.0
        # Keep the represented base inside 0..127 (avoid 127 + positive cents etc.).
        if new_pitch == MIDI_MIN and residual_cents < 0:
            residual_cents = 0.0
        if new_pitch == MIDI_MAX and residual_cents > 0:
            residual_cents = 0.0
        note["pitch"] = new_pitch
        note["detune"] = int(round(residual_cents))
    curves = plan.get("curves")
    if isinstance(curves, dict) and curves.get("pitchDelta"):
        curves["pitchDelta"] = [(float(t), float(v) * scale) for t, v in curves["pitchDelta"]]
    return plan


# Synthesizer V's Rap mode mixes its own speaking-tone model with the written pitchDelta.
# For Shian AI 2 (mandarin, SVR3 205) the rendered F0 was measured to sit systematically
# below the model target; a constant bias added to the in-note pitchDelta points centres the
# render on the target.  Calibrated on this machine with SynthV 2.3.1 (see docs/model.md §6.5):
#   bias +60 c: MAE 107.0 -> 77.4 c, median 82.0 -> 39.8 c, RMSE 135.8 -> 128.9 c
#   bias +30 c: MAE 107.0 -> 84.9 c, median 82.0 -> 57.9 c, RMSE 135.8 -> 120.5 c
# The value is voice/mode specific; it is opt-in and never applied to other voicebanks
# unless the caller asks for it.
SHIAN_RAP_PITCH_BIAS_CENTS = 55.0


def apply_rap_pitch_bias(plan: dict, cents: float = 0.0) -> dict:
    """Add a constant cents bias to the whole ``pitchDelta`` curve (Rap-mode calibration).

    v1.5.3 removed forced neutral gap points; curve points before the first note, in pauses
    and after the last note hold real predicted values, so every point represents voice
    pitch and gets the same bias.  Values are clamped to SynthV's [-1200, 1200].
    """
    cents = float(cents or 0.0)
    if cents == 0.0 or not math.isfinite(cents):
        return plan
    curves = plan.get("curves")
    if not isinstance(curves, dict) or not curves.get("pitchDelta"):
        return plan
    curves["pitchDelta"] = [(float(t), _clamp(float(v) + cents, -1200.0, 1200.0))
                            for t, v in curves["pitchDelta"]]
    return plan
