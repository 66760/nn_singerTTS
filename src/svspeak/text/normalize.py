"""Light text normalisation shared by the frontend (numbers, punctuation, mixed scripts)."""
from __future__ import annotations

import re

_ZH_DIGITS = "零一二三四五六七八九"
_EN_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
            "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
            "seventeen", "eighteen", "nineteen"]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def int_to_zh(n: int) -> str:
    if n == 0:
        return "零"
    if n < 0:
        return "负" + int_to_zh(-n)
    units = ["", "十", "百", "千"]
    big_units = ["", "万", "亿"]
    groups = []
    while n > 0:
        groups.append(n % 10000)
        n //= 10000
    parts = []
    zero_pending = False
    for gi in range(len(groups) - 1, -1, -1):
        g = groups[gi]
        if g == 0:
            zero_pending = bool(parts)
            continue
        s = ""
        gd = [g // 1000, g // 100 % 10, g // 10 % 10, g % 10]
        z = False
        for pos, d in enumerate(gd):
            if d == 0:
                if s:
                    z = True
                continue
            if z:
                s += "零"
                z = False
            s += _ZH_DIGITS[d] + units[3 - pos]
        if zero_pending:
            s = "零" + s
            zero_pending = False
        parts.append(s + big_units[gi])
    out = "".join(parts)
    # 一十 -> 十 at the start (natural reading)
    if out.startswith("一十"):
        out = out[1:]
    return out


def int_to_en(n: int) -> str:
    if n < 0:
        return "minus " + int_to_en(-n)
    if n < 20:
        return _EN_ONES[n]
    if n < 100:
        return _EN_TENS[n // 10] + (" " + _EN_ONES[n % 10] if n % 10 else "")
    if n < 1000:
        s = _EN_ONES[n // 100] + " hundred"
        if n % 100:
            s += " " + int_to_en(n % 100)
        return s
    for size, name in ((1_000_000_000, "billion"), (1_000_000, "million"), (1000, "thousand")):
        if n >= size:
            s = int_to_en(n // size) + " " + name
            if n % size:
                s += " " + int_to_en(n % size)
            return s
    return str(n)


def _zh_numberized(text: str) -> str:
    """Read Arabic numerals in a Chinese context the way a Mandarin speaker would."""

    def repl_year(m):
        return "".join(_ZH_DIGITS[int(c)] for c in m.group(0))

    # Years like 2026年 -> 二零二六年
    text = re.sub(r"(?<!\d)(\d{4})(?=年)", repl_year, text)

    def repl_num(m):
        num = m.group(0)
        if "." in num:
            a, b = num.split(".", 1)
            return int_to_zh(int(a)) + "点" + "".join(_ZH_DIGITS[int(c)] for c in b)
        if len(num) > 1 and num.startswith("0"):
            return "".join(_ZH_DIGITS[int(c)] for c in num)
        return int_to_zh(int(num))

    return re.sub(r"\d+(?:\.\d+)?", repl_num, text)


def _en_numberized(text: str) -> str:
    def repl(m):
        num = m.group(0)
        if "." in num:
            a, b = num.split(".", 1)
            return int_to_en(int(a)) + " point " + " ".join(_EN_ONES[int(c)] for c in b)
        if len(num) > 1 and num.startswith("0"):
            return " ".join(_EN_ONES[int(c)] for c in num)
        return int_to_en(int(num))

    return re.sub(r"\d+(?:\.\d+)?", repl, text)


_CJK = r"\u3400-\u9fff"
_PUNCT_ZH = {"，": ",", "。": ".", "！": "!", "？": "?", "；": ";", "：": ":", "、": ",", "—": ",", "…": ","}


def _has_cjk(s: str) -> bool:
    return re.search(f"[{_CJK}]", s) is not None


def normalize_text(text: str) -> str:
    """Normalise punctuation and convert numbers in the surrounding language.

    Mixed Chinese/English text is kept as-is; each numeric token is read in the language
    of its immediate context (the character before/after it).
    """
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    for k, v in _PUNCT_ZH.items():
        text = text.replace(k, v)
    text = re.sub(r"[ \t]+", " ", text)

    # replace numeric tokens with Chinese or English readings based on nearby CJK chars
    def repl(m):
        start, end = m.start(), m.end()
        ctx = text[max(0, start - 3):start] + text[end:end + 3]
        if _has_cjk(ctx):
            token = m.group(0)
            # Calendar years (e.g. 2026年) are read digit by digit.
            if "." not in token and len(token) == 4 and text[end:end + 1] == "年":
                return "".join(_ZH_DIGITS[int(c)] for c in token)
            return _zh_numberized(token)
        token = m.group(0)
        if "." not in token and len(token) == 4 and text[end:end + 1] == "年":
            return " ".join(_EN_ONES[int(c)] for c in token)
        return _en_numberized(token)

    # avoid converting digits that are part of Latin alphanumeric tokens? Keep simple.
    text = re.sub(r"\d+(?:\.\d+)?", repl, text)
    # strip quotation marks (no phonemes); turn into spaces
    text = text.replace('"', " ").replace("'", " ") if not re.search(r"[A-Za-z]'[A-Za-z]", text) else text
    return text.strip()
