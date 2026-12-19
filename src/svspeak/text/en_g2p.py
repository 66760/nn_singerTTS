"""English G2P and syllabification for SynthV English phonemes.

CMUdict (from Synthesizer V's installed clf-data2, BSD-licensed CMUdict 0.07b)
gives ARPAbet pronunciations; ARPAbet is mapped to SynthV's English phoneme names.
A phonotactic maximal-onset splitter turns each word's phones into syllables.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from ..config import RESOURCE_DIR
from .phonemes import is_vowel

ARPA_TO_SV = {
    # vowels
    "AA": "aa", "AE": "ae", "AH": "ah", "AO": "ao", "AW": "aw", "AY": "ay",
    "EH": "eh", "ER": "er", "EY": "ey", "IH": "ih", "IY": "iy", "OW": "ow",
    "OY": "oy", "UH": "uh", "UW": "uw",
    # consonants
    "B": "b", "CH": "ch", "D": "d", "DH": "dh", "F": "f", "G": "g", "HH": "hh",
    "JH": "jh", "K": "k", "L": "l", "M": "m", "N": "n", "NG": "ng", "P": "p",
    "R": "r", "S": "s", "SH": "sh", "T": "t", "TH": "th", "V": "v", "W": "w",
    "Y": "y", "Z": "z", "ZH": "zh",
}

# Letter-name fallback for OOV words (each letter -> ARPAbet phones)
_LETTER_NAMES = {
    "a": "EY", "b": "B IY", "c": "S IY", "d": "D IY", "e": "IY", "f": "EH F",
    "g": "JH IY", "h": "EY CH", "i": "AY", "j": "JH EY", "k": "K EY", "l": "EH L",
    "m": "EH M", "n": "EH N", "o": "OW", "p": "P IY", "q": "K Y UW", "r": "AA R",
    "s": "EH S", "t": "T IY", "u": "Y UW", "v": "V IY", "w": "D AH B AH L Y UW",
    "x": "EH K S", "y": "W AY", "z": "Z IY",
}

# Valid English onsets, expressed with SynthV phoneme names.
_SINGLE_ONSETS = {"b", "ch", "d", "dh", "dx", "f", "g", "hh", "jh", "k", "l", "m", "n", "p", "r", "s", "sh", "t", "th", "v", "w", "y", "z", "zh"}
_CLUSTER_ONSETS = {
    "bl", "br", "by", "ch r", "dr", "dw", "dy", "fl", "fr", "fy", "gl", "gr", "gw", "gy",
    "kl", "kr", "kw", "ky", "pl", "pr", "py", "sf", "sk", "sl", "sm", "sn", "sp", "st", "sw",
    "shr", "tr", "tw", "ty", "thr", "vr", "vy", "zw", "skr", "skw", "spl", "spr", "str",
    "sky", "spy", "sty", "skl",
}
ONSETS = {p for p in _SINGLE_ONSETS} | _CLUSTER_ONSETS
VOWELS = {
    "aa", "ae", "ah", "ao", "aw", "ax", "ay", "eh", "er", "ey", "ih", "iy", "ow", "oy", "uh", "uw",
}


@dataclass
class UnitPhones:
    phones: list[str]
    nucleus: int
    stress: int  # 0 unstressed, 1 primary, 2 secondary


def _valid_onset(cluster: list[str]) -> bool:
    if not cluster:
        return True
    if len(cluster) == 1:
        return cluster[0] in ONSETS
    return " ".join(cluster) in _CLUSTER_ONSETS


def syllabify_phones(phones: list[str], stresses: list[int] | None = None) -> list[UnitPhones]:
    """Split a word's SynthV phone list into syllables (maximal onset principle)."""
    n = len(phones)
    vowels = [i for i, p in enumerate(phones) if p in VOWELS]
    if not vowels:
        # A word without a vowel (rare): treat as one consonant-only unit.
        return [UnitPhones(phones=list(phones), nucleus=0, stress=0)]
    if stresses is None:
        stresses = [0] * n
    sylls: list[UnitPhones] = []
    starts = [0] + [0] * (len(vowels) - 1)
    for k in range(len(vowels) - 1):
        vi, vj = vowels[k], vowels[k + 1]
        cluster = phones[vi + 1 : vj]
        split = len(cluster)  # all coda when no valid onset suffix
        for s in range(0, len(cluster)):
            if _valid_onset(cluster[s:]):
                split = s
                break
        starts[k + 1] = vi + 1 + split
    ends = starts[1:] + [n]
    for k, (vi, a, b) in enumerate(zip(vowels, starts, ends)):
        syll_phones = phones[a:b]
        sylls.append(UnitPhones(phones=syll_phones, nucleus=vi - a, stress=stresses[vi]))
    return sylls


@lru_cache(maxsize=1)
def _load_cmudict() -> dict[str, list[list[str]]]:
    """word -> list of ARPAbet phone lists (stress digits kept)."""
    out: dict[str, list[list[str]]] = {}
    with open(RESOURCE_DIR / "cmudict-07b.txt", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith(";;;") or not line.strip():
                continue
            line = line.rstrip("\n")
            # format: word<2 spaces>phones
            parts = line.split()
            if len(parts) < 2:
                continue
            w = parts[0].lower()
            base = re.sub(r"\(\d+\)$", "", w)
            # clf-data2's cmudict-07b.txt stores ARPAbet tokens in lower case.
            phones = [p.upper() for p in parts[1:]]
            # CMUdict may include stress digits on vowels; ignore weird tokens like '#'
            if not all(re.match(r"^[A-Z]+[0-2]?$", p) for p in phones):
                continue
            out.setdefault(base, []).append(phones)
    return out


def _arpabet_to_sv(tokens: list[str]) -> tuple[list[str], list[int]]:
    phones: list[str] = []
    stresses: list[int] = []
    for tok in tokens:
        m = re.match(r"^([A-Z]+)([0-2]?)$", tok)
        if not m:
            continue
        base, stress = m.group(1), int(m.group(2)) if m.group(2) else 0
        sv = ARPA_TO_SV.get(base)
        if sv is None:
            continue
        phones.append(sv)
        stresses.append(stress)
    return phones, stresses


def lookup_arpabet(word: str) -> list[str]:
    """Look up a word and return ARPAbet tokens; falls back to letter names."""
    d = _load_cmudict()
    w = word.lower().replace("’", "'").strip()
    w_clean = re.sub(r"^[^a-z']+|[^a-z']+$", "", w)
    for cand in (w, w_clean):
        if cand in d:
            return d[cand][0]
        # possessive / plural fallbacks
        if cand.endswith("'s") and cand[:-2] in d:
            return d[cand[:-2]][0] + ["Z"] if d[cand[:-2]][0][-1] not in "PTKFS" else d[cand[:-2]][0] + ["S"]
        if cand.endswith("s'") and cand[:-2] in d:
            return d[cand[:-2]][0] + ["Z"]
    # hyphenated word: concatenate pieces if every piece is known
    if "-" in w_clean and all(p and p in d for p in w_clean.split("-")):
        out: list[str] = []
        for p in w_clean.split("-"):
            out += d[p][0]
        return out
    # letter-name fallback
    letters = [c for c in w_clean if c.isalpha()]
    out = []
    for c in letters:
        out += _LETTER_NAMES.get(c, "AH").split()
    return out or ["AH"]


def lookup_syllables(word: str) -> list[UnitPhones]:
    tokens = lookup_arpabet(word)
    phones, stresses = _arpabet_to_sv(tokens)
    if not phones:
        phones, stresses = ["ax"], [0]
    return syllabify_phones(phones, stresses)


# ---------------------------------------------------------------------------
# IPA (LJSpeech Aligned IPA TextGrids) -> SynthV phones
# ---------------------------------------------------------------------------
_IPA_MULTI = {
    # vowels / diphthongs (base form after stripping stress and length marks)
    "i": "iy", "ɪ": "ih", "e": "eh", "ɛ": "eh", "æ": "ae", "ɑ": "aa", "ɒ": "aa",
    "ɔ": "ao", "ʌ": "ah", "ə": "ax", "ɜ": "er", "ɚ": "er", "ɝ": "er", "ʊ": "uh",
    "u": "uw", "eɪ": "ey", "aɪ": "ay", "ɔɪ": "oy", "oʊ": "ow", "aʊ": "aw",
    # consonants
    "p": "p", "b": "b", "t": "t", "d": "d", "k": "k", "ɡ": "g", "g": "g",
    "f": "f", "v": "v", "θ": "th", "ð": "dh", "s": "s", "z": "z", "ʃ": "sh",
    "ʒ": "zh", "h": "hh", "tʃ": "ch", "dʒ": "jh", "m": "m", "n": "n", "ŋ": "ng",
    "l": "l", "ɫ": "l", "r": "r", "ɹ": "r", "j": "y", "w": "w", "ʔ": "q",
    "ɾ": "dx", "ɻ": "r",
}
_IPA_STRESS_MARKS = {"ˈ": 1, "ˌ": 2}
_IPA_LENGTH_MARKS = {"ː", "˘", "ˑ", "͡", "͜", "ʰ", "ʲ", "ʷ", "ˠ", "ˤ", "̩", "̯"}


def ipa_token_to_sv(token: str) -> tuple[list[str], int]:
    """Convert one TextGrid `phonemes` token to SynthV phones + stress.

    Examples: 'ˈɔrˑ' -> (['ao','r'], 1); 'ər' -> (['er'], 0); 'tʃ' -> (['ch'], 0).
    """
    tok = token.strip()
    stress = 0
    chars: list[str] = []
    for ch in tok:
        if ch in _IPA_STRESS_MARKS:
            stress = max(stress, _IPA_STRESS_MARKS[ch])
        elif ch in _IPA_LENGTH_MARKS:
            continue
        else:
            chars.append(ch)
    base = "".join(chars)
    if not base or base in ("—", "-", "–"):
        return [], 0
    if base in _IPA_MULTI:
        return [_IPA_MULTI[base]], stress
    # Rhotic central vowels are a single SynthV phoneme `er`.
    if base in ("ər", "ɚ", "ɝ", "ɜr", "ɜːr", "ɜr"):
        return ["er"], stress
    # Other rhotic vowel + r written as a unit, e.g. ɔr, ɛr, ɪr, ʊr, ʌr
    if len(base) >= 2 and base.endswith("r") and base[:-1] in _IPA_MULTI:
        v = _IPA_MULTI[base[:-1]]
        if v in VOWELS and v != "ax":
            return [v, "r"], stress
    # Try splitting diphthongs written with combining length or tie marks removed above.
    if len(base) == 2 and base in _IPA_MULTI:
        return [_IPA_MULTI[base]], stress
    raise KeyError(f"unknown IPA token: {token!r} (base {base!r})")
