"""Per-curve export switches and value scaling for .svp automation curves.

The prosody model produces pitchDelta / breathiness / (optional) loudness curves and a
vibratoEnv=0 curve that disables SynthV's automatic vibrato.  Callers can control what is
exported per curve::

    {"pitchDelta": {"enabled": True, "scale": 0.8},
     "breathiness": {"enabled": False},
     "loudness": {"enabled": True, "scale": 1.5}}

``scale`` multiplies the curve's *values* (cents for pitchDelta, [0,1] for breathiness,
dB for loudness).  Disabling a curve removes its control points completely so SynthV falls
back to its own default for that parameter (for example, auto vibrato for vibratoEnv).
The core generator treats missing entries as "leave untouched"; UI/project defaults live in
``svspeak.project``.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from .svp.builder import PARAM_RANGES

# Curves our pipeline knows how to produce and that the desktop client exposes switches for.
EXPORT_CURVE_KEYS = ("pitchDelta", "breathiness", "loudness", "vibratoEnv")

_MIN_SCALE = 0.0
_MAX_SCALE = 10.0


def normalize_curve_options(options: Mapping[str, Any] | None, *, include_unknown: bool = False) -> dict[str, dict]:
    """Coerce ``{name: {enabled, scale}}`` into safe booleans/floats.

    Any parameter name known to SynthV (``PARAM_RANGES``) is accepted, so callers can also
    disable half-supported future curves.  Malformed entries are ignored; missing ``enabled``
    means True and a missing/invalid scale means 1.0.  ``include_unknown=True`` preserves
    unknown keys as disabled no-ops (used by the project loader to stay forward-compatible).
    """
    out: dict[str, dict] = {}
    if not options:
        return out
    for key, cfg in options.items():
        if not isinstance(key, str):
            continue
        if key not in PARAM_RANGES:
            if include_unknown:
                out[key] = {"enabled": False, "scale": 1.0}
            continue
        if isinstance(cfg, bool):
            cfg = {"enabled": cfg}
        if not isinstance(cfg, Mapping):
            cfg = {}
        enabled = bool(cfg.get("enabled", True))
        try:
            scale = float(cfg.get("scale", 1.0))
        except (TypeError, ValueError):
            scale = 1.0
        if not math.isfinite(scale):
            scale = 1.0
        scale = max(_MIN_SCALE, min(_MAX_SCALE, scale))
        out[key] = {"enabled": enabled, "scale": scale}
    return out


def apply_curve_options(curves: Mapping[str, list[tuple[float, float]]],
                        options: Mapping[str, Any] | None) -> dict[str, list[tuple[float, float]]]:
    """Return a copy of ``curves`` with disabled keys removed and enabled values scaled.

    ``options=None`` (or no matching entries) leaves all curves untouched.  Values are not
    clamped here: :func:`svspeak.svp.builder.build_svp` applies SynthV's parameter ranges.
    """
    out: dict[str, list[tuple[float, float]]] = {k: list(v) for k, v in curves.items()}
    opts = normalize_curve_options(options)
    for key, cfg in opts.items():
        if key not in out:
            continue
        if not cfg["enabled"]:
            out.pop(key, None)
            continue
        scale = cfg["scale"]
        if scale != 1.0:
            out[key] = [(float(t), float(v) * scale) for t, v in out[key]]
    return out
