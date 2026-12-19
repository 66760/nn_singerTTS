"""SynthV phoneme inventory shared by training and inference."""
from __future__ import annotations

import csv
from functools import lru_cache

from ..config import RESOURCE_DIR

VOWEL_CATEGORIES = {"vowel", "diphthong"}

# Phones that may carry voicing in our frame-level F0 supervision (shared by inference
# and feature extraction; kept here so the runtime package needs no training-data code).
VOICED_PHONES = {
    "a", "o", "e", "i", "u", "v", "er", "aa", "ae", "ah", "ao", "aw", "ax", "ay", "eh", "ey",
    "ih", "iy", "ow", "oy", "uh", "uw", "ia", "ie", "iao", "iu", "in", "ian", "iang", "ing",
    "iong", "ua", "uo", "uai", "ue", "ui", "uan", "un", "uang", "ue/", "io", "va", "ve", "uee",
    "a", "-r", "-n", "ng", "m", "n", "l", "r", "w", "y", "b", "d", "g", "v", "dh", "z", "zh",
    "jh", "dx", "ll", "-i", "-n", "ng",
}


@lru_cache(maxsize=1)
def load_table() -> dict:
    """Return phoneme table information from SynthV's clf-data2 table."""
    rows = []
    with open(RESOURCE_DIR / "phoneme-table.tsv", encoding="utf-8") as f:
        for r in csv.reader(f, delimiter="\t"):
            if len(r) >= 5 and r[0] in ("Common", "English", "Mandarin") and r[1]:
                rows.append({"lang": r[0], "phone": r[1], "xsampa": r[2], "category": r[3], "example": r[4]})
    seen: set[str] = set()
    phones: list[str] = []
    for r in rows:
        if r["phone"] not in seen:
            seen.add(r["phone"])
            phones.append(r["phone"])
    languages = sorted({r["lang"] for r in rows}, key=lambda x: {"Common": 0, "Mandarin": 1, "English": 2}.get(x, 9))
    vowels = {r["phone"] for r in rows if r["category"] in VOWEL_CATEGORIES}
    categories = {r["phone"]: r["category"] for r in rows}
    lang_phones = {lang: sorted({r["phone"] for r in rows if r["lang"] == lang}) for lang in languages}
    # Extra symbols that appear in our Mandarin pinyin dictionary or our English ARPAbet mapping.
    extra = ["sil", "sp", "pau", "br", "cl", "vf", "ax", "dx", "q", "ll"]
    for p in extra:
        if p not in seen:
            seen.add(p)
            phones.append(p)
    return {"rows": rows, "phones": phones, "vowels": vowels, "categories": categories, "lang_phones": lang_phones}


@lru_cache(maxsize=1)
def phone_to_id() -> dict[str, int]:
    tab = load_table()
    return {p: i + 1 for i, p in enumerate(tab["phones"])}  # 0 is <pad>


def phone_id(phone: str) -> int:
    return phone_to_id().get(phone, phone_to_id().get("<unk>", len(phone_to_id()) + 1))


def is_vowel(phone: str) -> bool:
    return phone in load_table()["vowels"]


def vocab_size() -> int:
    return len(phone_to_id()) + 2  # pad + unk


def nucleus_index(phones: list[str]) -> int:
    """Index of the first vowel-like phone in a syllable, or 0 if none."""
    for i, p in enumerate(phones):
        if is_vowel(p):
            return i
    return 0


LANG_TO_SV_LANGUAGE = {"zh": "mandarin", "en": "english"}


@lru_cache(maxsize=1)
def xsampa_maps() -> dict[str, dict[str, str]]:
    """System phoneme -> X-SAMPA token, per language, from SynthV's phoneme table."""
    tab = load_table()
    maps: dict[str, dict[str, str]] = {"zh": {}, "en": {}, "common": {}}
    for r in tab["rows"]:
        key = {"Mandarin": "zh", "English": "en", "Common": "common"}.get(r["lang"])
        if key and r["phone"] and r["xsampa"]:
            maps[key][r["phone"]] = r["xsampa"]
    return maps


def to_xsampa(phones: list[str] | tuple[str, ...], lang: str) -> list[str]:
    """Convert our SynthV system phonemes into the X-SAMPA phoneset used by rap notes.

    SynthV's Rap mode stores notes with ``attributes.phoneset = "xsampa"``. The mapping comes
    from the installed ``phoneme-table.tsv`` (Phoneme (System) -> Phoneme (XSAMPA)); unknown
    tokens are passed through unchanged so the frontend's small OOV fallback still works.
    """
    maps = xsampa_maps()
    key = "zh" if lang in ("zh", "mandarin", "Mandarin") else "en"
    primary = maps[key]
    common = maps["common"]
    return [primary.get(p, common.get(p, p)) for p in phones]
