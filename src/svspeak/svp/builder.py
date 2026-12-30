"""Synthesizer V Studio 2 Pro .svp (version 204) project writer.

Reverse-engineered/validated against .svp files saved by Synthesizer V Studio 2 Pro 2.3.1
and against the official scripting manual (Automation.getDefinition()):

* time unit inside projects is the "blick": 705,600,000 blicks per quarter note.
  With tempo 120 BPM one second is 1,411,200,000 blicks.
* a NoteGroup (notes + parameter curves) lives in top-level `library`; `tracks[i].groups[]`
  and `tracks[i].mainRef` reference it by UUID (groupID).
* parameter curves are flat [blick, value, blick, value, ...] arrays with mode "cubic".
  Ranges: pitchDelta -1200..1200 cents, vibratoEnv 0..2, loudness -48..12 dB,
  breathiness -1..1, tension -1..1, voicing 0..1, gender -1..1.
"""
from __future__ import annotations

import json
import math
import time
import uuid
from pathlib import Path

from ..config import BLICKS_PER_QUARTER, DEFAULT_BPM, NEUTRAL_VOICE
from ..phoneme_advance import predict_note_advance_seconds
from ..text.phonemes import LANG_TO_SV_LANGUAGE, to_xsampa

PARAM_NAMES = ["pitchDelta", "vibratoEnv", "loudness", "tension", "breathiness", "voicing", "gender", "toneShift", "mouthOpening"]
PARAM_RANGES = {
    "pitchDelta": (-1200.0, 1200.0),
    "vibratoEnv": (0.0, 2.0),
    "loudness": (-48.0, 12.0),
    "tension": (-1.0, 1.0),
    "breathiness": (-1.0, 1.0),
    "voicing": (0.0, 1.0),
    "gender": (-1.0, 1.0),
    "toneShift": (-1.0, 1.0),
    "mouthOpening": (0.0, 1.0),
}


def blicks_per_second(bpm: float = DEFAULT_BPM) -> int:
    return int(round(BLICKS_PER_QUARTER * bpm / 60.0))


def blick_from_seconds(seconds: float, bpm: float = DEFAULT_BPM) -> int:
    return int(round(float(seconds) * blicks_per_second(bpm)))


def _new_uuid() -> str:
    return str(uuid.uuid4())


def _note_uuid() -> str:
    return uuid.uuid4().hex


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _clean_curve(points: list[tuple[float, float]], param: str, bpm: float) -> list[float]:
    """Convert [(seconds, value), ...] sorted by time into a deduplicated flat blick array."""
    lo, hi = PARAM_RANGES[param]
    out: list[float] = []
    last_b = None
    for t, v in sorted(points, key=lambda x: x[0]):
        if not (math.isfinite(t) and math.isfinite(v)):
            continue
        b = blick_from_seconds(t, bpm)
        if b < 0:
            continue
        if last_b is not None and b <= last_b:
            # keep strictly increasing positions: overwrite the previous point at the same blick
            if b == last_b:
                out[-1] = round(_clamp(v, lo, hi), 5)
                continue
            b = last_b + 1  # 1 blick apart is sub-nanosecond; pushes later points only microscopically
        out.append(int(b))
        out.append(round(_clamp(v, lo, hi), 5))
        last_b = b
    return out


def _default_params() -> dict:
    return {k: {"mode": "cubic", "points": []} for k in PARAM_NAMES}


def _mixer_default() -> dict:
    return {
        "gainDecibel": 0.0,
        "pan": 0.0,
        "mute": False,
        "solo": False,
        "display": True,
        "fxPresetName": "",
        "fxParams": {
            "room": {"enabled": False, "positionX": 0.0, "positionY": 0.0, "size": 15.0, "reflectionGain": 0.0},
            "postRoomEq": {
                "enabled": False,
                "filters": [
                    {"freq": 117.69999694824219, "gain": 0.0, "q": 0.709999978542328},
                    {"freq": 692.7999877929688, "gain": 0.0, "q": 0.709999978542328},
                    {"freq": 4077.699951171875, "gain": 0.0, "q": 0.709999978542328},
                ],
                "lowShelf": {"freq": 25.0, "gain": 0.0},
            },
            "compressor": {"enabled": False, "attack": 0.0, "ratio": 4.0, "threshold": -10.0},
            "reverb": {"enabled": False, "type": "clean", "preDelay": 0.050000000745058, "decay": 1.0, "dryWetRatio": 0.5},
        },
    }


def _takes() -> dict:
    return {"activeTakeId": 0, "takes": [{"id": 0, "seedDuration": 0, "seedPitch": 0, "seedTimbre": 0, "liked": False}]}


def _make_note(lyric: str, phonemes: str, onset_b: int, duration_b: int, pitch: int, detune: int = 0,
               musical_type: str = "rap", extra_attributes: dict | None = None) -> dict:
    attributes = {"muted": False, "evenSyllableDuration": True}
    if extra_attributes:
        attributes.update(extra_attributes)
    return {
        "uuid": _note_uuid(),
        "musicalType": musical_type,
        "lyrics": lyric,
        "phonemes": phonemes,
        "accent": "",
        "onset": int(onset_b),
        "duration": int(duration_b),
        "pitch": int(pitch),
        "detune": int(detune),
        "attributes": attributes,
        "takes": _takes(),
    }


def build_svp(notes: list[dict], curves: dict[str, list[tuple[float, float]]] | None = None, *, name: str = "speech",
              language_override: str = "mandarin", voice: dict | None = None, bpm: float = DEFAULT_BPM,
              project_uuid: str | None = None, bit_depth: int = 16, sample_rate: int = 48000,
              musical_type: str = "rap", repair_note_gaps: bool = True,
              compensate_phoneme_advance: bool = True) -> dict:
    """Build a complete single-track .svp v204 project.

    notes: list of {lyric, phonemes, onset (s), duration (s), pitch (MIDI int),
                    detune (cents int, optional), lang ("zh"/"en", optional),
                    pinyin (optional, used for initial-phoneme advance compensation)}
    curves: {param_name: [(seconds, value), ...]} with any of pitchDelta/vibratoEnv/loudness/breathiness/...

    compensate_phoneme_advance (default True): SynthV 2 Pro shifts the vowel to the note
    onset and pulls a Mandarin multi-phoneme syllable's initial consonant before it.  For
    those notes, move the note onset later by the estimated lead and shorten its duration
    by the same amount so the consonant starts at the original onset.  If the raw notes
    were contiguous, extend each preceding note up to the next shifted onset so SV's piano
    roll stays one continuous block instead of showing a consonant-sized gap; the last note
    keeps the raw end.  Curves keep their original absolute timeline.  Set False for raw
    model timing.

    musical_type="rap" (default): SynthV's rap/speech-like note type. Notes get
    attributes.phoneset="xsampa" and their phonemes are converted from the system table to
    X-SAMPA (validated against a SynthV-saved reference). Notes whose language differs from
    the project's default language get attributes.languageOverride ("english"/"mandarin"),
    which is how SynthV stores a multilingual track (one track, no per-language track split).
    musical_type="singing" keeps the original system phonemes and musicalType.
    """
    # No voicebank is selected by default: SynthV opens the project with "选择歌声…" so each
    # user can choose any voicebank installed/purchased on their own machine.  Tests that
    # need Shian explicitly pass ``voice=DEFAULT_VOICE``.
    voice = dict(NEUTRAL_VOICE if voice is None else voice)
    curves = curves or {}
    if musical_type not in ("rap", "singing"):
        raise ValueError(f"unsupported musical_type: {musical_type!r}")
    default_lang = "en" if language_override == "english" else "zh"
    bps = blicks_per_second(bpm)
    lib_uuid = _new_uuid()
    main_group_uuid = _new_uuid()
    track_uuid = _new_uuid()
    main_ref_uuid = _new_uuid()
    group_ref_uuid = _new_uuid()

    note_objs = []
    max_end_b = 0
    prev_end_b = 0
    prev_end_s = None
    base_onsets_b: list[int] = []
    base_ends_b: list[int] = []
    note_shifts_b: list[int] = []
    for n in sorted(notes, key=lambda x: x["onset"]):
        onset_b = blick_from_seconds(n["onset"], bpm)
        dur_b = max(1, blick_from_seconds(n["duration"], bpm))
        # Rounding seconds to integer blicks can turn a contiguous pair into a 1-blick overlap
        # or gap. SynthV's importer treats such fragments as broken timing, so snap sub-50 ms
        # gaps/overlaps to exact contiguity. Can be disabled with repair_note_gaps=False.
        if (repair_note_gaps and prev_end_s is not None
                and abs(float(n["onset"]) - prev_end_s) < 0.05):
            onset_b = prev_end_b
        note_lang = n.get("lang") or default_lang
        base_onset_b = onset_b
        base_end_b = onset_b + dur_b
        shift_b = 0
        if compensate_phoneme_advance and note_lang in ("zh", "mandarin"):
            lead_s = predict_note_advance_seconds(n, note_lang)
            shift_b = int(round(lead_s * bps))
            if shift_b > 0:
                # Leave at least 25% of the note for the vowel/remaining phonemes.
                # Moving the onset and reducing duration keeps the note end unchanged
                # until the contiguous-note bridge step below fills the consonant gap.
                shift_b = min(shift_b, max(0, int(dur_b * 0.75)))
                onset_b += shift_b
                dur_b -= shift_b
        base_onsets_b.append(base_onset_b)
        base_ends_b.append(base_end_b)
        note_shifts_b.append(shift_b)
        phones = str(n.get("phonemes", ""))
        extra_attr: dict = {}
        if musical_type == "rap":
            phones = " ".join(to_xsampa(phones.split(), note_lang))
            extra_attr["phoneset"] = "xsampa"
        if note_lang != default_lang and note_lang in LANG_TO_SV_LANGUAGE:
            # Same representation SynthV writes when the track language is set to "multi-language".
            extra_attr["languageOverride"] = LANG_TO_SV_LANGUAGE[note_lang]
        note_objs.append(_make_note(n.get("lyric", "a"), phones, onset_b, dur_b, int(n["pitch"]), int(n.get("detune", 0)),
                                    musical_type=musical_type, extra_attributes=extra_attr))
        prev_end_b = onset_b + dur_b
        prev_end_s = prev_end_b / bps
        max_end_b = max(max_end_b, prev_end_b)

    # Phoneme-advance compensation deliberately creates a small gap before each shifted
    # note so its consonant has room before the vowel.  If the model's notes were contiguous,
    # fill that visual gap by extending the preceding note up to the shifted next onset.
    # The engine still starts the next consonant at its original onset, but SV's piano roll
    # shows one continuous block instead of "note [gap] note".  Real pauses (base gap > 0) are
    # untouched, and the last note keeps its original end.
    if compensate_phoneme_advance:
        for i in range(len(note_objs) - 1):
            if base_ends_b[i] == base_onsets_b[i + 1] and note_shifts_b[i + 1] > 0:
                note_objs[i]["duration"] += note_shifts_b[i + 1]

    params = _default_params()
    for param, pts in curves.items():
        if param not in params:
            continue
        params[param] = {"mode": "cubic", "points": _clean_curve(list(pts), param, bpm)}
    total_end_b = max(max_end_b, max((pts[-2] for pts in [p["points"] for p in params.values()] if pts), default=0))
    group_end_b = total_end_b + int(0.25 * bps)

    library = [{
        "name": name,
        "uuid": lib_uuid,
        "parameters": params,
        "vocalModes": {},
        "pitchControls": [],
        "notes": note_objs,
        "musicalScale": {"type": "Major", "root": "C"},
    }]

    # SynthV resolves each NoteGroup's voice/language from this database.  Leaving it as the
    # old placeholder (name/language/backend/version empty) makes the "音符"/Note inspector show
    # a blank language and disables its 模式/演绎 controls; mainRef.database is not enough.
    group_voice = dict(voice)
    group_voice["languageOverride"] = language_override
    group_ref = {
        "uuid": group_ref_uuid,
        "groupID": lib_uuid,
        "blickAbsoluteBegin": 0,
        "blickAbsoluteEnd": group_end_b,
        "blickOffset": 0,
        "pitchOffset": 0,
        "mute": False,
        "isInstrumental": False,
        "database": group_voice,
        "dictionary": "",
        "voice": {
            "paramGender": 0.0,
            "vocalModeInherited": False,
            "vocalModePreset": "",
            "vocalModeParams": {
                "Cool": {"pitch": 0.0, "timbre": 0.0, "pronunciation": 0.0},
                "Whisper": {"pitch": 0.0, "timbre": 0.0, "pronunciation": 0.0},
                "Open": {"pitch": 0.0, "timbre": 0.0, "pronunciation": 0.0},
            },
            "choirSeatingSeparation": 0.699999988079071,
        },
        "voicePresetName": "",
        "takes": _takes(),
        "timestampLMR": int(time.time() * 1000),
        "timestampLRSR": int(time.time() * 1000),
    }
    track = {
        "name": name,
        "dispColor": "ff7db235",
        "dispOrder": 0,
        "renderEnabled": False,
        "mixer": _mixer_default(),
        "mainGroup": {
            "name": "main",
            "uuid": main_group_uuid,
            "parameters": _default_params(),
            "vocalModes": {},
            "pitchControls": [],
            "notes": [],
            "musicalScale": {"type": "Major", "root": "C"},
        },
        "mainRef": {
            "uuid": main_ref_uuid,
            "groupID": main_group_uuid,
            "blickAbsoluteBegin": 0,
            "blickAbsoluteEnd": -1,
            "blickOffset": 0,
            "pitchOffset": 0,
            "mute": False,
            "isInstrumental": False,
            "database": voice,
            "dictionary": "",
            "voice": {"vocalModeInherited": True, "vocalModePreset": "", "vocalModeParams": {}, "choirSeatingSeparation": 0.699999988079071},
            "voicePresetName": "",
            "takes": _takes(),
            "timestampLMR": 0,
            "timestampLRSR": 0,
        },
        "groups": [group_ref],
    }
    return {
        "version": 204,
        "uuid": project_uuid or _new_uuid(),
        "time": {"meter": [{"index": 0, "numerator": 4, "denominator": 4}], "tempo": [{"position": 0, "bpm": float(bpm)}], "startTimeSeconds": 0.0},
        "library": library,
        "tracks": [track],
        "renderConfig": {
            "destination": "",
            "filename": name,
            "numChannels": 1,
            "aspirationFormat": "noAspiration",
            "bitDepth": int(bit_depth),
            "sampleRate": int(sample_rate),
            "exportMixDown": True,
            "exportPitch": False,
            "bypassPan": False,
            "bypassGain": False,
            "bypassEffects": False,
        },
        "projectMixer": {"linkRoomSettings": True},
        "loopBegin": 0,
        "loopEnd": 0,
        "loopEnabled": False,
    }


# ---------------------------------------------------------------------------
# Synthesizer V Studio 1 (project format 134, validated with SynthV 1.9.0b2).
#
# SV1 stores the note group inline in tracks[i].mainGroup and leaves the top-level
# `library` empty.  Its note schema also differs from SV2:
#   * note lyrics field is plural ("lyrics"), no uuid, and no "takes" object
#   * separate pitchTakes / timbreTakes objects and systemAttributes
#   * mainRef.database carries the voicebank and language (there is no group database)
#   * the parameter set has no mouthOpening
# The musical type is always "singing": SV1 does not have SV2's rap notes.
# ---------------------------------------------------------------------------
SV1_VERSION = 134
SV1_PARAM_NAMES = [k for k in PARAM_NAMES if k != "mouthOpening"]


def _takes_v1() -> dict:
    return {"activeTakeId": 0, "takes": [{"id": 0, "expr": 1.0, "liked": False}]}


def _make_note_v1(lyric: str, phonemes: str, onset_b: int, duration_b: int, pitch: int,
                  detune: int = 0) -> dict:
    return {
        "musicalType": "singing",
        "onset": int(onset_b),
        "duration": int(duration_b),
        "lyrics": lyric,
        "phonemes": phonemes,
        "accent": "",
        "pitch": int(pitch),
        "detune": int(detune),
        "instantMode": False,
        "attributes": {},
        "systemAttributes": {
            "tF0Offset": -0.0,
            "tF0Left": 0.1,
            "tF0Right": 0.1,
            "dF0Left": 0.0,
            "dF0Right": 0.0,
            "dF0Vbr": 0.0,
        },
        "pitchTakes": _takes_v1(),
        "timbreTakes": _takes_v1(),
    }


def _database_v1(voice: dict | None, language_override: str) -> dict:
    voice = dict(NEUTRAL_VOICE if voice is None else voice)
    # An unassigned voicebank keeps the project's language so SV1 can pick a suitable
    # installed voice; an explicit test voice keeps its own language/backend fields.
    language = (voice.get("language") or language_override) if voice.get("name") else language_override
    return {
        "name": str(voice.get("name", "")),
        "language": str(language or ""),
        "phoneset": str(voice.get("phoneset", "")),
        "languageOverride": str(voice.get("languageOverride", "")),
        "phonesetOverride": str(voice.get("phonesetOverride", "")),
        "backendType": str(voice.get("backendType", "")),
        "version": str(voice.get("version", "-2")),
    }


def build_svp_v1(notes: list[dict], curves: dict[str, list[tuple[float, float]]] | None = None, *,
                 name: str = "speech", language_override: str = "mandarin", voice: dict | None = None,
                 bpm: float = DEFAULT_BPM, bit_depth: int = 16, sample_rate: int = 44100,
                 repair_note_gaps: bool = True) -> dict:
    """Build a single-track Synthesizer V Studio 1 project (format version 134).

    Notes use the same input schema as :func:`build_svp`.  SV1 has no rap note type,
    so every note is exported as ``musicalType="singing"`` with its original lyric;
    empty phonemes let SV1's own G2P fill them in.  All notes/curves use absolute
    blick positions, so the C4 note base and complete pitchDelta contour are kept.
    """
    curves = curves or {}
    bps = blicks_per_second(bpm)
    group_uuid = _new_uuid()

    note_objs = []
    prev_end_b = 0
    prev_end_s = None
    for n in sorted(notes, key=lambda x: x["onset"]):
        onset_b = blick_from_seconds(n["onset"], bpm)
        dur_b = max(1, blick_from_seconds(n["duration"], bpm))
        if (repair_note_gaps and prev_end_s is not None
                and abs(float(n["onset"]) - prev_end_s) < 0.05):
            onset_b = prev_end_b
        lyric = str(n.get("lyric", "a")) or "a"
        # Leave phonemes empty: SV1 then derives them from lyrics using the selected voice.
        note_objs.append(_make_note_v1(lyric, "", onset_b, dur_b, int(n["pitch"]), int(n.get("detune", 0))))
        prev_end_b = onset_b + dur_b
        prev_end_s = prev_end_b / bps

    params = {k: {"mode": "cubic", "points": []} for k in SV1_PARAM_NAMES}
    for param, pts in curves.items():
        if param not in params:
            continue
        params[param]["points"] = _clean_curve(pts, param, bpm)

    main_group = {
        "name": "main",
        "uuid": group_uuid,
        "parameters": params,
        "vocalModes": {},
        "notes": note_objs,
    }
    main_ref = {
        "groupID": group_uuid,
        "blickOffset": 0,
        "pitchOffset": 0,
        "isInstrumental": False,
        "systemPitchDelta": {"mode": "cubic", "points": []},
        "database": _database_v1(voice, language_override),
        "dictionary": "",
        "voice": {"vocalModeInherited": True, "vocalModePreset": "", "vocalModeParams": {}},
        "pitchTakes": _takes_v1(),
        "timbreTakes": _takes_v1(),
    }
    track = {
        "name": "main",
        "dispColor": "ff7db235",
        "dispOrder": -1,
        "renderEnabled": False,
        "mixer": {"gainDecibel": 0.0, "pan": 0.0, "mute": False, "solo": False, "display": True},
        "mainGroup": main_group,
        "mainRef": main_ref,
        "groups": [],
    }
    return {
        "version": SV1_VERSION,
        "time": {
            "meter": [{"index": 0, "numerator": 4, "denominator": 4}],
            "tempo": [{"position": 0, "bpm": float(bpm)}],
        },
        "library": [],
        "tracks": [track],
        "renderConfig": {
            "destination": "",
            "filename": name,
            "numChannels": 1,
            "aspirationFormat": "noAspiration",
            "bitDepth": int(bit_depth),
            "sampleRate": int(sample_rate),
            "exportMixDown": True,
            "exportPitch": False,
        },
    }


def save_svp(project: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Synthesizer V stores project JSON in UTF-8; ensure_ascii=False keeps lyrics readable.
    path.write_text(json.dumps(project, ensure_ascii=False, separators=(", ", ": ")), encoding="utf-8")
    return path
