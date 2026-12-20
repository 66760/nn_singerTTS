"""TTS project file (.ttsproj.json): inputs/settings only, for repeated editing.

A TTS project stores *how* the user wants the speech generated (text, rate, model options,
per-curve switches and scales) rather than the generated notes.  Re-generating from the same
project later recomputes durations/F0 and rewrites the .svp/.plan.json/WAV, which keeps the
project small and lets the user iterate on any setting.  The desktop client writes
``<name>.ttsproj.json`` next to every generated ``<name>.svp`` and can reopen it.
"""
from __future__ import annotations

import json
import math
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from .curves import EXPORT_CURVE_KEYS
from .pitch import PitchTransformError, normalize_pitch_transform

TTS_PROJECT_FORMAT = "nn-singer-tts-project"
TTS_PROJECT_VERSION = 1
TTS_PROJECT_APP = "nn_singerTTS"
TTS_PROJECT_SUFFIX = ".ttsproj.json"

DEFAULT_RATE = 1.0
DEFAULT_ADVANCED = {
    "musical_type": "rap",
    "breath_gain": 1.25,
    "breath_center": 0.30,
    "pitch_shift": 0.0,
    "pitch_center": 60.0,
    "pitch_scale": 1.0,
    "rap_pitch_bias_cents": 0.0,
    "repair_note_gaps": True,
}
# Client defaults: loudness is opt-in because SynthV already calculates its own dynamics.
DEFAULT_CURVE_OPTIONS = {
    "pitchDelta": {"enabled": True, "scale": 1.0},
    "breathiness": {"enabled": True, "scale": 1.0},
    "loudness": {"enabled": False, "scale": 1.0},
    "vibratoEnv": {"enabled": True, "scale": 1.0},
}


class TTSProjectError(ValueError):
    """Invalid or unsupported .ttsproj.json file."""


def tts_project_path(out_dir: str | Path, name: str) -> Path:
    return Path(out_dir) / f"{name}{TTS_PROJECT_SUFFIX}"


def project_name_from_path(path: str | Path) -> str:
    p = Path(path)
    if p.name.lower().endswith(TTS_PROJECT_SUFFIX):
        return p.name[: -len(TTS_PROJECT_SUFFIX)]
    return p.stem


def default_curve_options() -> dict[str, dict]:
    return deepcopy(DEFAULT_CURVE_OPTIONS)


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _as_bool(value: Any, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        s = value.strip().lower()
        if s in ("1", "true", "yes", "on"):
            return True
        if s in ("0", "false", "no", "off", ""):
            return False
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def _normalize_curve_options(options: Mapping[str, Any] | None) -> dict[str, dict]:
    base = default_curve_options()
    if not options:
        return base
    for key in EXPORT_CURVE_KEYS:
        cfg = options.get(key)
        if isinstance(cfg, Mapping):
            if "enabled" in cfg:
                base[key]["enabled"] = bool(cfg["enabled"])
            if "scale" in cfg:
                try:
                    scale = float(cfg["scale"])
                except (TypeError, ValueError):
                    scale = 1.0
                if math.isfinite(scale):
                    base[key]["scale"] = _clamp(scale, 0.0, 10.0)
    return base


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def make_tts_project(*, text: str, rate: float, name: str = "", musical_type: str = "rap",
                     breath_gain: float = 1.25, breath_center: float = 0.30, pitch_shift: float = 0.0,
                     pitch_center: float = 60.0, pitch_scale: float = 1.0,
                     rap_pitch_bias_cents: float = 0.0, repair_note_gaps: bool = True,
                     curve_options: Mapping[str, Any] | None = None, app_version: str = "",
                     updated_at: str | None = None) -> dict:
    """Build a JSON-serializable project document from current UI/API settings."""
    text = str(text or "").strip()
    if not text:
        raise TTSProjectError("TTS 工程文本不能为空。")
    try:
        rate_f = float(rate)
    except (TypeError, ValueError) as exc:
        raise TTSProjectError("语速必须是数值。") from exc
    if not math.isfinite(rate_f):
        raise TTSProjectError("语速必须是有限数值。")
    try:
        bg, bc = float(breath_gain), float(breath_center)
        bias_f = float(rap_pitch_bias_cents)
    except (TypeError, ValueError) as exc:
        raise TTSProjectError("高级参数必须是数值。") from exc
    if not all(math.isfinite(v) for v in (bg, bc, bias_f)):
        raise TTSProjectError("高级参数必须是有限数值。")
    try:
        pitch = normalize_pitch_transform({"center": pitch_center, "scale": pitch_scale, "shift": pitch_shift})
    except PitchTransformError as exc:
        raise TTSProjectError(f"音高变换参数无效：{exc}") from exc
    return {
        "format": TTS_PROJECT_FORMAT,
        "version": TTS_PROJECT_VERSION,
        "app": TTS_PROJECT_APP,
        "app_version": str(app_version or ""),
        "name": str(name or ""),
        "updated_at": updated_at or _now_iso(),
        "text": text,
        "rate": rate_f,
        "options": {
            "musical_type": "rap" if str(musical_type or "rap") != "singing" else "singing",
            "breath_gain": bg,
            "breath_center": bc,
            "pitch_center": pitch["center"],
            "pitch_scale": pitch["scale"],
            "pitch_shift": pitch["shift"],
            "rap_pitch_bias_cents": _clamp(bias_f, -1200.0, 1200.0),
            "repair_note_gaps": bool(repair_note_gaps),
            "curve_options": _normalize_curve_options(curve_options),
        },
    }


def normalize_tts_project(doc: Mapping[str, Any]) -> dict:
    """Validate and fill defaults for a loaded project document."""
    if not isinstance(doc, Mapping):
        raise TTSProjectError("TTS 工程文件内容不是 JSON 对象。")
    if doc.get("format") != TTS_PROJECT_FORMAT:
        raise TTSProjectError("不是 nn_singerTTS 的 TTS 工程文件（format 字段不匹配）。")
    try:
        version = int(doc.get("version", 1))
    except (TypeError, ValueError) as exc:
        raise TTSProjectError("TTS 工程 version 字段无效。") from exc
    if version < 1 or version > TTS_PROJECT_VERSION:
        raise TTSProjectError(f"不支持的 TTS 工程版本：{version}（当前支持 1）。")
    text = str(doc.get("text", "") or "").strip()
    if not text:
        raise TTSProjectError("TTS 工程缺少文本内容。")
    try:
        rate = float(doc.get("rate", DEFAULT_RATE))
    except (TypeError, ValueError) as exc:
        raise TTSProjectError("TTS 工程语速无效。") from exc
    if not math.isfinite(rate):
        raise TTSProjectError("TTS 工程语速无效。")
    opts = doc.get("options") if isinstance(doc.get("options"), Mapping) else {}
    try:
        bg = float(opts.get("breath_gain", DEFAULT_ADVANCED["breath_gain"]))
        bc = float(opts.get("breath_center", DEFAULT_ADVANCED["breath_center"]))
        bias_f = float(opts.get("rap_pitch_bias_cents", DEFAULT_ADVANCED["rap_pitch_bias_cents"]))
    except (TypeError, ValueError) as exc:
        raise TTSProjectError("TTS 工程高级参数无效。") from exc
    if not all(math.isfinite(v) for v in (bg, bc, bias_f)):
        raise TTSProjectError("TTS 工程高级参数无效。")
    try:
        pitch = normalize_pitch_transform({
            "center": opts.get("pitch_center", DEFAULT_ADVANCED["pitch_center"]),
            "scale": opts.get("pitch_scale", DEFAULT_ADVANCED["pitch_scale"]),
            "shift": opts.get("pitch_shift", DEFAULT_ADVANCED["pitch_shift"]),
        })
    except PitchTransformError as exc:
        raise TTSProjectError("TTS 工程音高变换参数无效。") from exc
    normalized = dict(doc)
    normalized["format"] = TTS_PROJECT_FORMAT
    normalized["version"] = TTS_PROJECT_VERSION
    normalized["app"] = TTS_PROJECT_APP
    normalized["app_version"] = str(doc.get("app_version", "") or "")
    normalized["name"] = str(doc.get("name", "") or "")
    normalized["text"] = text
    normalized["rate"] = _clamp(rate, 0.25, 4.0)
    normalized["options"] = {
        "musical_type": "singing" if str(opts.get("musical_type", "rap")) == "singing" else "rap",
        "breath_gain": _clamp(bg, 0.0, 4.0),
        "breath_center": _clamp(bc, 0.0, 1.0),
        "pitch_center": pitch["center"],
        "pitch_scale": pitch["scale"],
        "pitch_shift": pitch["shift"],
        "rap_pitch_bias_cents": _clamp(bias_f, -1200.0, 1200.0),
        "repair_note_gaps": _as_bool(opts.get("repair_note_gaps", DEFAULT_ADVANCED["repair_note_gaps"]),
                                     bool(DEFAULT_ADVANCED["repair_note_gaps"])),
        "curve_options": _normalize_curve_options(opts.get("curve_options")),
    }
    normalized.setdefault("updated_at", "")
    return normalized


def save_tts_project(path: str | Path, doc: Mapping[str, Any]) -> Path:
    """Validate + write a project document as pretty UTF-8 JSON.  Returns the path."""
    normalized = normalize_tts_project(doc)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_tts_project(path: str | Path) -> dict:
    """Read + validate a .ttsproj.json; raises TTSProjectError with a user-facing message."""
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise TTSProjectError(f"无法读取 TTS 工程文件：{exc}") from exc
    try:
        doc = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise TTSProjectError(f"TTS 工程不是有效的 JSON：第 {exc.lineno} 行第 {exc.colno} 列") from exc
    try:
        return normalize_tts_project(doc)
    except TTSProjectError:
        raise
    except Exception as exc:  # noqa: BLE001 - defensive for hand-edited files
        raise TTSProjectError(f"TTS 工程格式无效：{exc}") from exc
