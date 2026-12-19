"""Mandarin G2P: Chinese characters -> pinyin (with tone) -> SynthV Mandarin phonemes.

Uses CC-CEDICT longest-word matching for polyphone disambiguation and word boundaries,
then maps the toneless pinyin through SynthV's `mandarin-dict.txt` (716 syllables).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from ..config import RESOURCE_DIR
from .zh_frontend import analyze_run, base_of, load_lexicon, tone_of

TONE_RE = re.compile(r"[1-5]$")
CEDICT_RE = re.compile(r"^(\S+)\s+(\S+)\s+\[([^\]]+)\]")
CJK_RE = re.compile(r"[\u3400-\u9fff]")


def strip_tone(py: str) -> str:
    py = py.lower().replace("u:", "v").replace("ü", "v")
    return TONE_RE.sub("", py)


def get_tone(py: str) -> int:
    m = TONE_RE.search(py.strip())
    return int(m.group()) if m else 5


@lru_cache(maxsize=1)
def _load_mandarin_dict() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    with open(RESOURCE_DIR / "mandarin-dict.txt", encoding="utf-8") as f:
        for line in f:
            t = line.split()
            if len(t) >= 2:
                out[t[0].lower()] = t[1:]
    return out


def syllable_phones(pinyin: str) -> list[str] | None:
    """Pinyin (with or without tone) -> SynthV phoneme list. Handles erhua (儿化)."""
    d = _load_mandarin_dict()
    base = strip_tone(pinyin)
    if base in d:
        return list(d[base])
    # BZNSYP / pypinyin write erhua as e.g. "huir", "dianr", "nar".
    if base.endswith("r") and len(base) > 1 and base[:-1] in d:
        return list(d[base[:-1]]) + ["-r"]
    # Sometimes pinyin has a trailing r after an n/ng final: "dianr" handled above.
    return None


@lru_cache(maxsize=1)
def _load_cedict():
    words: dict[str, list[str]] = {}
    chars: dict[str, list[str]] = {}
    with open(RESOURCE_DIR / "cedict.txt", encoding="utf-8", errors="replace") as f:
        for line in f:
            m = CEDICT_RE.match(line)
            if not m:
                continue
            simp = m.group(2)
            pys = [p.lower().replace("u:", "v") for p in m.group(3).split()]
            if not all(CJK_RE.match(c) for c in simp):
                continue
            if len(pys) != len(simp):
                continue
            if len(simp) == 1:
                chars.setdefault(simp, pys)
            else:
                words.setdefault(simp, pys)
    max_word = max((len(w) for w in words), default=1)
    return words, chars, max_word


@dataclass
class ZhToken:
    text: str
    pinyin: str
    tone: int
    phones: list[str]
    word_index: int
    word_pos: int
    word_len: int
    tone_base: int = 0
    prosody_after: int = 0


# Pinyin spellings for interjection syllables that pypinyin emits as bare nasals.
_SYLLABLE_ALIASES = {"n": "en", "ng": "en", "m": "mu", "hm": "hen", "hng": "hen"}


def _segment(text: str) -> tuple[list[str], list[tuple[int, int, int]]]:
    """Longest-match word segmentation (CC-CEDICT + curated lexicon) for model word features."""
    words, _chars, max_word = _load_cedict()
    lex, lex_max = load_lexicon()
    max_len = max(max_word, lex_max)
    pieces: list[str] = []
    info: list[tuple[int, int, int]] = []
    i = 0
    n = len(text)
    word_index = 0
    while i < n:
        if not CJK_RE.match(text[i]):
            i += 1
            continue
        hit = None
        for L in range(min(max_len, n - i), 1, -1):
            w = text[i : i + L]
            if not all(CJK_RE.match(c) for c in w):
                continue
            if w in lex or w in words:
                hit = w
                break
        if hit is None:
            hit = text[i]
        start = i
        i += len(hit)
        for pos, ch in enumerate(hit):
            pieces.append(ch)
            info.append((word_index, pos, len(hit)))
        word_index += 1
    return pieces, info


def text_to_tokens(text: str) -> list[ZhToken]:
    """Tokenize a pure-Chinese run (no punctuation) into syllables with word boundaries.

    Readings, tone sandhi, neutral tone and internal prosody boundaries come from
    :mod:`svspeak.text.zh_frontend`.  ``token.tone`` is the surface tone that the v2 model
    saw in training; ``token.tone_base`` keeps the lexical tone before sandhi.
    """
    pieces, info = _segment(text)
    if not pieces:
        return []
    run = "".join(pieces)
    word_starts = {idx for idx, (wi, pos, _wl) in enumerate(info) if pos == 0}
    analysis = analyze_run(run, word_starts)
    out: list[ZhToken] = []
    for idx, ch in enumerate(pieces):
        py = analysis.pinyin[idx]
        phones = syllable_phones(py)
        if phones is None:
            base = base_of(py)
            py2 = _SYLLABLE_ALIASES.get(base, base) + str(tone_of(py))
            phones = syllable_phones(py2)
            if phones is not None:
                py = py2
            else:
                try:
                    from pypinyin import lazy_pinyin, Style
                    py2 = lazy_pinyin(ch, style=Style.TONE3, neutral_tone_with_five=True, errors="ignore")[0]
                    py2 = _SYLLABLE_ALIASES.get(base_of(py2), py2)
                    phones = syllable_phones(py2)
                    if phones is not None:
                        py = py2
                except Exception:
                    pass
        if phones is None:
            raise KeyError(f"cannot map pinyin to SynthV phonemes: {ch} -> {py}")
        wi, wp, wl = info[idx]
        out.append(
            ZhToken(
                text=ch,
                pinyin=py,
                tone=tone_of(py),
                phones=phones,
                word_index=wi,
                word_pos=wp,
                word_len=wl,
                tone_base=int(analysis.tone_base[idx]),
                prosody_after=int(analysis.prosody[idx]),
            )
        )
    return out
