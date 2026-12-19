"""Unified Chinese/English text frontend: text -> syllable units ready for the prosody model."""
from __future__ import annotations

import re

from .en_g2p import lookup_syllables
from .normalize import normalize_text
from .types import Unit, Utterance
from .zh_g2p import text_to_tokens as zh_text_to_tokens

_TOKEN_RE = re.compile(
    r"(?P<cjk>[\u3400-\u9fff]+)"
    r"|(?P<latin>[A-Za-z]+(?:['\-][A-Za-z]+)*)"
    r"|(?P<space>[ \t]+)"
    r"|(?P<punct>[.,;:!?]+|\n+)"
    r"|(?P<other>.)",
    re.S,
)

_PUNCT_LEVEL = {".": 3, "!": 3, "?": 3, "\n": 3, ";": 2, ":": 2, ",": 1}


def _pause_level(token: str) -> int:
    level = 0
    for ch in token:
        level = max(level, _PUNCT_LEVEL.get(ch, 0))
    return level


def plan_text(text: str, lang: str = "auto", uid: str = "utt") -> Utterance:
    """Convert raw input text into an Utterance of syllable units (timing filled later).

    Parameters
    ----------
    text: input text (Chinese, English, or a mixture).
    lang: "auto" (detect from units) | "zh" | "en". Explicit language is informational;
          tokenisation always follows the script of each character.
    """
    normalized = normalize_text(text)
    units: list[Unit] = []
    next_word = 0

    for m in _TOKEN_RE.finditer(normalized):
        if m.lastgroup == "cjk":
            toks = zh_text_to_tokens(m.group("cjk"))
            base = next_word
            for t in toks:
                units.append(
                    Unit(
                        text=t.text,
                        lyric=t.text,
                        lang="zh",
                        phones=list(t.phones),
                        word_index=base + t.word_index,
                        word_pos=t.word_pos,
                        word_len=t.word_len,
                        tone=t.tone,
                        pause_after=0,
                        pinyin=t.pinyin,
                        tone_base=t.tone_base,
                        prosody_level=t.prosody_after,
                    )
                )
            if toks:
                next_word = base + max(t.word_index for t in toks) + 1
        elif m.lastgroup == "latin":
            word = m.group("latin").lower().replace("’", "'")
            sylls = lookup_syllables(word)
            wi = next_word
            next_word += 1
            for pos, s in enumerate(sylls):
                units.append(
                    Unit(
                        text=word,
                        lyric=word,
                        lang="en",
                        phones=list(s.phones),
                        word_index=wi,
                        word_pos=pos,
                        word_len=len(sylls),
                        tone=int(s.stress),
                        pause_after=0,
                    )
                )
        elif m.lastgroup == "punct":
            level = _pause_level(m.group("punct"))
            if level and units:
                units[-1].pause_after = max(units[-1].pause_after, level)
                # punctuation also marks a prosodic boundary fed to the model; internal
                # phrase breaks are predicted separately and never create audible pauses.
                units[-1].prosody_level = max(units[-1].prosody_level, level)
        # spaces, quotes, brackets and other symbols do not create units

    if not units:
        raise ValueError("no speakable syllables found in input text")

    langs = {u.lang for u in units}
    if lang in ("zh", "en") and langs <= {lang}:
        utt_lang = lang
    elif langs == {"zh"}:
        utt_lang = "zh"
    elif langs == {"en"}:
        utt_lang = "en"
    else:
        utt_lang = "mixed"
    return Utterance(id=uid, lang=utt_lang, text=normalized, units=units)
