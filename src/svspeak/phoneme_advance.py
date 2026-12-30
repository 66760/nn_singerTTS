"""Estimate Synthesizer V 2 Pro initial-phoneme advance for Mandarin note timing.

SynthV aligns the vowel with the note onset and pulls the leading consonant
before the note.  This module estimates that lead from the syllable initial,
note duration, pitch and consonant-duration settings so SV2 projects can offset
note onsets when needed.  Japanese and voicebank-specific cases are not modeled
separately.
"""
from __future__ import annotations

# Base values in ms at 0.6 s / C4 / consonantDuration 0.
MANDARIN_BASE = {
    "b": 13, "p": 91, "m": 50, "f": 163,
    "d": 22, "t": 101, "n": 89, "l": 78,
    "g": 37, "k": 115, "h": 134,
    "j": 134, "q": 198, "x": 216,
    "zh": 102, "ch": 171, "sh": 171, "r": 70,
    "z": 125, "c": 163, "s": 177,
}
OBSTRUENTS = set("b p t d k g f h s sh x z c zh ch j q".split())
DUR_FACTOR = [(0.15, 0.72), (0.30, 0.85), (0.60, 1.00), (1.20, 1.07), (2.40, 1.05)]
PITCH_FACTOR = [(48.0, 1.09), (60.0, 1.00), (72.0, 0.87)]
S_VOWEL = {"a": 1.00, "e": 1.12, "i": 1.39, "u": 1.24, "o": 0.93}
CD_FACTOR_NEG = [(-0.5, 0.59), (0.0, 1.0)]
CD_FACTOR_POS = [(0.0, 1.0), (0.5, 1.30)]


def _interp(table: list[tuple[float, float]], x: float) -> float:
    if x <= table[0][0]:
        return table[0][1]
    if x >= table[-1][0]:
        return table[-1][1]
    for (x0, y0), (x1, y1) in zip(table, table[1:]):
        if x0 <= x <= x1:
            t = (x - x0) / (x1 - x0) if x1 > x0 else 0.0
            return y0 + (y1 - y0) * t
    return table[-1][1]


def mandarin_initial(syllable: str) -> str:
    """Return the pinyin initial (b/p/m/f/d/t/n/l/g/k/h/j/q/x/zh/ch/sh/r/z/c/s) or ''."""
    s = (syllable or "").strip().lower()
    for ini in ("zh", "ch", "sh"):
        if s.startswith(ini):
            return ini
    if s and s[0] in "bpmfdtnlgkhjqxzcsr":
        return s[0]
    return ""


def _consonant_duration_factor(initial: str, consonant_duration: float) -> float:
    if initial not in OBSTRUENTS or not consonant_duration:
        return 1.0
    cd = max(-0.5, min(0.5, float(consonant_duration)))
    return _interp(CD_FACTOR_NEG if cd < 0 else CD_FACTOR_POS, cd)


def predict_mandarin_advance_seconds(pinyin: str, duration: float, pitch: float = 60.0,
                                     consonant_duration: float = 0.0) -> float:
    """Estimated lead in seconds for a Mandarin initial consonant (0 for zero initial)."""
    ini = mandarin_initial(pinyin)
    base = float(MANDARIN_BASE.get(ini, 0.0))
    if base <= 0.0:
        return 0.0
    rest = (pinyin or "").strip().lower()[len(ini):]
    vowel = next((ch for ch in rest if ch in "aoeiuü"), "")
    if ini == "s" and vowel in S_VOWEL:
        base *= S_VOWEL[vowel]
    lead_ms = (
        base
        * _interp(DUR_FACTOR, max(0.0, float(duration)))
        * _interp(PITCH_FACTOR, float(pitch))
        * _consonant_duration_factor(ini, float(consonant_duration or 0.0))
    )
    return max(0.0, lead_ms) / 1000.0


def predict_note_advance_seconds(note: dict, note_lang: str) -> float:
    """Estimate lead for a single note dict (needs at least 2 system phonemes).

    Uses ``note["pinyin"]`` when present.  If a caller did not supply pinyin,
    falls back to a Mandarin system-phoneme initial (for our pipeline every
    Chinese note has pinyin attached by ``ProsodyModel.predict``).
    """
    if note_lang not in ("zh", "mandarin"):
        return 0.0
    phones = str(note.get("phonemes", "")).split()
    if len(phones) < 2:
        return 0.0
    pinyin = str(note.get("pinyin", "") or "").strip()
    initial = mandarin_initial(pinyin)
    if not initial and phones and phones[0] in MANDARIN_BASE:
        initial = phones[0]
    if not initial:
        return 0.0
    # Without pinyin, assume a neutral vowel for the s+final factor.
    syllable = pinyin or (initial + "a")
    return predict_mandarin_advance_seconds(
        syllable, float(note.get("duration", 0.0)), float(note.get("pitch", 60.0)),
    )
