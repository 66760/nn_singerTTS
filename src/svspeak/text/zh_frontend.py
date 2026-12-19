"""Rule-based Mandarin reading frontend: pinyin, tone sandhi, neutral tone and prosody.

The v2 prosody model was trained on BZNSYP labels where the pinyin line already contains
natural tone sandhi (third-tone, 一/不), neutral tones and phrase-internal prosody breaks.
The original frontend only fed CC-CEDICT citation readings and punctuation, so inference
saw a different distribution from training.  This module closes that gap **without
retraining the model**:

* base readings: pypinyin phrase dictionary (larger polyphone coverage than CC-CEDICT);
* a small curated lexicon (``resources/mandarin-lexicon.tsv``) for common neutral-tone
  words and non-neutral 子-words;
* contextual polyphone rules (为 / 倒 / 只 / 长 / 得 / 地 / 个;
* 一 / 不 sandhi and third-tone sandhi (right-to-left, structure aware);
* rule-based phrase-internal prosody boundaries (levels 1/2 mirror BZNSYP #2/#3).

``predict_prosody`` returns *boundary levels* (0 = none, 1 = minor phrase break, 2 = major
phrase break).  These are model inputs only; they must not be turned into silence in the
.svp timing (punctuation still controls audible pauses, see ``Unit.pause_after``).
"""
from __future__ import annotations

import json
import math
import re
import zlib
from dataclasses import dataclass
from functools import lru_cache

from pypinyin import lazy_pinyin, Style, pinyin as pypinyin_syllables

from ..config import RESOURCE_DIR

TONE_RE = re.compile(r"[1-5]$")
CJK_RE = re.compile(r"[\u3400-\u9fff]")
NEUTRAL = 5

# 一 / 不 / 三声 rules ---------------------------------------------------------
_NUMERALS = set("零一二三四五六七八九")
_NUMBER_UNITS = set("十百千万亿几两")
_YI_LEXICAL = {"之一", "唯一", "统一", "第一", "十一", "万一", "不一", "一一", "甫一", "划一",
               "归一", "纯一", "专一", "单一", "同一", "初一"}

# Adverb / adjective-like syllables which commonly precede the structural particle 地.
_DI_NEUTRAL_PREV = set(
    "很太最更真非常特别十分分外格外极其颇为相当比较慢慢悄悄静静轻轻紧紧狠狠渐渐纷纷陆续"
    "仔细认真高兴气愤得意开心满意温柔用力拼命飞速缓缓微微偷偷暗暗默默呆呆傻傻快快好好多多"
    "早早远远高高大大大小小深深牢牢徐徐匆匆急忙连忙赶紧飞快迅速缓慢轻微重重死死柔柔甜甜美美"
    "香香热热冷冷整箱一动不动不停不停齐刷刷气呼呼兴冲冲笑眯眯然寞单楚晰"
)
# Words where 地 is the noun/place morpheme (di4) and must not become neutral.
_DI_WORDS = set(
    "地方 地区 地面 地球 地址 地铁 地位 地下 土地 当地 各地 本地 外地 基地 草地 场地 工地 阵地 "
    "领地 产地 原地 实地 目的地 地图 地雷 地震 地质 地主 地租 地盘 地皮 地毯 地摊 地平线 地中海 "
    "地狱 地道 地洞 地窖 地表 地层 地带 地点 地步 境地 见地 心地 阵地 高地 低地 盆地 山地 林地 "
    "耕地 湿地 荒地 沙地 雪地 菜地 麦地 田地 园地 墓地 圣地 禁地 重地 要地 宝地 福地 天地 大地 "
    "陆地 水地 地基 地价 地界 地缘 地脉 地利 地缘 地政 地税 地产 地貌 地势 地形 地块 地段 地标 "
    "地壳 地幔 地核 地温 地磁 地电 地动 地陷 地裂 地衣 地钱 地锦 地榆 地龙 地鳖 地黄 地丁 "
    "地瓜 地蛋 地梨 地栗 地软 地菜 地米 地笋 地参 地蚕 地牯 地老虎 地头蛇 地头 地边 地角 地界 "
    "地头 地脚 地窨 地窖 地炉 地灶 地炕 地铺 地席 地毡 地秤 地磅 地漏 地沟 地洞 地穴 地牢 "
    "地堡 地道 地雷 地炮 地枪 地网 地线 地桩 地锚 地纽 地标 地景 地貌 地物 地相 地理 地志 "
    "地记 地学 地史 地质 地层 地籍 地权 地契 地租 地税 地价 地政 地产 地主 地富 地痞 地棍 "
    "地霸 地头蛇 地头 地界 地段 地块 地片 地垄 地埂 地堰 地坝 地堤 地闸 地渠 地沟 地洞".split()
)
# Classifiers / numerals that make 个 a neutral-tone classifier.
_GE_CLASSIFIER_PREV = set("一二两三四五六七八九十几半整每某哪这哪有另多好大小第")


@dataclass
class RunAnalysis:
    """Result of analysing one pure-Hanzi run."""

    chars: str
    pinyin: list[str]          # surface pinyin with tone digit (e.g. "ni2")
    tone_base: list[int]       # citation/lexical tone before sandhi & neutral reduction
    tone: list[int]            # surface tone fed to the model (1..5)
    prosody: list[int]         # predicted model boundary level after each char (0..3)


def tone_of(py: str) -> int:
    m = TONE_RE.search(py.strip())
    return int(m.group()) if m else NEUTRAL


def base_of(py: str) -> str:
    return TONE_RE.sub("", py.strip()).lower().replace("u:", "v").replace("ü", "v")


@lru_cache(maxsize=1)
def load_lexicon() -> tuple[dict[str, list[str]], int]:
    """Return {word: [pinyin-with-tone, ...]} and the maximum word length."""
    path = RESOURCE_DIR / "mandarin-lexicon.tsv"
    lex: dict[str, list[str]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("#") or "\t" not in line:
                continue
            word, pys = line.split("\t", 1)
            toks = pys.split()
            if len(toks) == len(word) and all(CJK_RE.match(c) for c in word):
                lex[word] = toks
    return lex, max((len(w) for w in lex), default=1)


@lru_cache(maxsize=None)
def citation_tone(ch: str) -> int:
    """Most common single-character citation tone (fallback for sandhi context)."""
    try:
        res = pypinyin_syllables(ch, style=Style.TONE3, heteronym=True, errors="ignore")
    except Exception:
        res = []
    if res and res[0]:
        # first listed reading is pypinyin's preferred reading
        return tone_of(res[0][0])
    return 0


# ---------------------------------------------------------------------------
# Reading of a pure-Hanzi run
# ---------------------------------------------------------------------------
def _base_readings(text: str) -> list[list]:
    pys = lazy_pinyin(text, style=Style.TONE3, neutral_tone_with_five=True, errors=lambda x: list(x))
    if len(pys) != len(text):
        pys = []
        for ch in text:
            r = pypinyin_syllables(ch, style=Style.TONE3, neutral_tone_with_five=True, errors="ignore")
            pys.append(r[0][0] if r and r[0] else ch)
    out: list[list] = []
    for py in pys:
        py = str(py).strip().lower().replace("u:", "v").replace("ü", "v")
        if not TONE_RE.search(py):
            py += "5"
        out.append([base_of(py), tone_of(py), False])  # base, tone, locked
    return out


def _set(readings: list[list], i: int, base: str, tone: int, lock: bool = True) -> None:
    readings[i] = [base, int(tone), lock]


def _apply_lexicon(chars: str, readings: list[list]) -> None:
    lex, max_len = load_lexicon()
    n = len(chars)
    i = 0
    while i < n:
        hit = None
        for L in range(min(max_len, n - i), 1, -1):
            w = chars[i:i + L]
            if w in lex:
                hit = (L, lex[w])
                break
        if hit is None:
            i += 1
            continue
        L, pys = hit
        for k, py in enumerate(pys):
            _set(readings, i + k, base_of(py), tone_of(py), True)
        i += L


# ---- contextual polyphones -------------------------------------------------
_WEI2_PREV = set(
    "图最列皆颇沦名所称身额码视话下尤料民拔大现化行实者之力选其据意格量查率性命员国场样域令书终"
    "前基以认成作视称选评列定引看当示显表布告映现为行变转改升降低沦誉博封尊推奉追赴充扮"
    "算共计约折合换等同似像如比照按依凭靠称誉谓曰"
)
_WEI2_NEXT = set("一二三四五六七八九十百千万亿零六两半")

# 倒: dǎo (fall / resultative) vs dào (pour / adverb "instead / on the contrary")
_DAO4_PREV = set("反倒就也还又却可总")
_DAO4_NEXT = set("是也挺很真不倒有想要会能才更最太可算像成没别退立叙数车逼进给豆悬转卖腾空屋台")
_DAO3_PREV = set(
    "摁推踢摔跌晕昏躺按弄吹砍累剐甩扳掀搬拉放冲刮撞绊拌气吓难打蹬踹踩压带翻震割锯伐滑扑栽撂丢扔抛砸击射拖拽扯拗绊"
)
_DAO3_NEXT = set("在下了的地于毙塌闭霉胃口蛋台")

_ZHI1_PREV = set("一二两三四五六七八九十几半整每某哪这那有另第")
_ZHI1_NOUNS = set("船舰犬鸟羊鸡鸭鹅猫狗猪牛马兔鱼只")


def _apply_context_polyphones(chars: str, readings: list[list]) -> None:
    n = len(chars)
    for i, ch in enumerate(chars):
        if readings[i][2]:  # explicit lexicon word, keep
            continue
        prev = chars[i - 1] if i > 0 else ""
        nxt = chars[i + 1] if i + 1 < n else ""
        base, tone = readings[i][0], readings[i][1]

        if ch == "为":
            if prev == "因" or nxt in {"了", "什", "何", "此", "啥", "么", "我", "你", "他", "她", "它", "您", "咱"}:
                _set(readings, i, "wei", 4)
            elif (prev in _WEI2_PREV or nxt in _WEI2_NEXT or nxt in _NUMERALS
                  or (prev in {"以", "作", "成", "认", "视", "称", "选", "评", "列", "定", "引", "看", "当", "图", "示", "显", "为"})
                  or ("以" in chars[max(0, i - 4):i] and i >= 1)):
                _set(readings, i, "wei", 2)
            elif prev and prev not in _FUNCTION_WORDS and nxt not in {"避", "报", "何", "此", "啥"} and nxt:
                # copula "X 为 Y" after a content word (图为 / 岸为 / 己为 ...)
                _set(readings, i, "wei", 2)
            # otherwise keep pypinyin (usually wei4 when no wéi trigger)
        elif ch == "倒":
            if prev in _DAO4_PREV:
                _set(readings, i, "dao", 4)
            elif nxt in _DAO3_NEXT or prev in _DAO3_PREV or prev == "不":
                _set(readings, i, "dao", 3)
            elif nxt in _DAO4_NEXT:
                _set(readings, i, "dao", 4)
        elif ch == "只":
            if prev in _ZHI1_PREV or prev in _ZHI1_NOUNS or (prev and chars[i - 1:i + 1] in {"船只", "舰只", "犬只"}):
                _set(readings, i, "zhi", 1)
        elif ch == "片":
            # 片 is piān only in 片子 (film reel) / 相片儿; otherwise piàn (BZNSYP agrees)
            if tone == 1 and nxt != "子":
                _set(readings, i, "pian", 4)
        elif ch == "长":
            if tone == 3:
                # pypinyin often guesses zhǎng for 长女/长竿/长尾 etc. BZNSYP (and literal
                # length/elder readings) overwhelmingly use cháng unless it is a zhǎng word.
                zh_words = (
                    "长大", "成长", "生长", "增长", "滋长", "助长", "疯长", "猛长", "长高", "长胖",
                    "长进", "长出", "长着", "长成", "长得", "长辈", "长者", "长老", "长官", "首长",
                    "校长", "院长", "部长", "市长", "省长", "县长", "队长", "班长", "局长", "处长",
                    "科长", "所长", "站长", "馆长", "社长", "行长", "家长", "船长", "会长", "董事长",
                    "秘书长", "委员长", "审判长", "参谋长", "排长", "连长", "营长", "团长", "师长",
                    "军长", "长子", "长兄", "长房", "长孙", "长势", "长相", "长女", "长男", "长老",
                    "长者", "长子", "长孙", "长亲", "族长", "里长", "村长", "镇长", "乡长", "署长",
                    "厅长", "司长", "处长", "科长", "股长", "组长", "班长", "排长", "连长", "营长",
                )
                in_zhang = any(chars[max(0, i - 1):i + 2] == w or chars[max(0, i - 1):i + 2].find(w) >= 0 for w in zh_words)
                # keep zhǎng only in the lexicon-like zhǎng words; 长女/长竿/长尾 etc. -> cháng
                if not in_zhang:
                    _set(readings, i, "chang", 2)
                    continue
                # certain words where BZNSYP uses cháng despite 长女/长男
                if any(w in chars[max(0, i - 2):i + 3] for w in ("长女", "长男", "长竿", "长尾", "长线")):
                    _set(readings, i, "chang", 2)
                else:
                    _set(readings, i, "zhang", 3)
        elif ch == "得":
            _decide_de(chars, i, readings)


_DE_NEUTRAL_WORDS = None


def _de_words():
    global _DE_NEUTRAL_WORDS
    if _DE_NEUTRAL_WORDS is None:
        lex, _ = load_lexicon()
        _DE_NEUTRAL_WORDS = {w for w in lex if w.endswith("得") and len(w) >= 2}
    return _DE_NEUTRAL_WORDS


_DE_DÉ = set(
    "得到 获得 取得 赢得 夺得 所得 应得 分得 拔得 得罪 得知 得悉 得病 得手 得意 得逞 得救 得奖 得分 "
    "得胜 得益 得志 得宠 得空 得闲 得便 得法 得体 得当 得劲 不得 难得 不得已 不得不 得克萨斯 "
    "必得 应得 该得 能得 可得 求得 取得 博得 获 所得".split()
)
_DE_MUST_PREV = set("就都还只可也总你您我他她它咱谁人事饭后前时每凡必要须们得刚又再")


def _decide_de(chars: str, i: int, readings: list[list]) -> None:
    n = len(chars)
    prev = chars[i - 1] if i > 0 else ""
    nxt = chars[i + 1] if i + 1 < n else ""
    # explicit neutral/dé words in the lexicon (觉得, 记得, 得到, 获得 ...) are locked earlier
    context3 = chars[max(0, i - 1):i + 2]
    if any(w in context3 for w in _DE_DÉ):
        if readings[i][1] == 5:
            _set(readings, i, "de", 2)
        return
    if prev in _DE_MUST_PREV or (i == 0 and nxt):
        _set(readings, i, "dei", 3)
        return
    # default: V/A + 得 + complement -> neutral structural particle
    if readings[i][1] != 5:
        _set(readings, i, "de", 5)


# ---- neutral-tone particles & suffixes -------------------------------------
_FINAL_NEUTRAL = {"哦", "哟", "喽", "咯", "嘞", "呐", "呗"}


def _apply_neutral_rules(chars: str, readings: list[list]) -> None:
    n = len(chars)
    for i, ch in enumerate(chars):
        if readings[i][2]:
            continue
        if ch in _FINAL_NEUTRAL:
            if ch == "哦" and i > 0 and chars[i - 1] == "吟":
                continue
            _set(readings, i, base_of(readings[i][0]), NEUTRAL)
        elif ch == "个":
            prev = chars[i - 1] if i > 0 else ""
            if prev in _GE_CLASSIFIER_PREV:
                _set(readings, i, "ge", NEUTRAL)
        elif ch == "地":
            base, tone = readings[i][0], readings[i][1]
            if tone == NEUTRAL:
                continue
            prev = chars[i - 1] if i > 0 else ""
            nxt = chars[i + 1] if i + 1 < n else ""
            if not prev or not nxt:
                continue
            # lexical 地 words: avoid neutralizing if the surrounding 2-3 chars form one
            window = chars[max(0, i - 1):min(n, i + 2)]
            if any(w in window for w in _DI_WORDS):
                continue
            redup = (i >= 2 and chars[i - 1] == chars[i - 2]) or (
                i >= 4 and chars[i - 1] == chars[i - 3] and chars[i - 2] == chars[i - 4]
            )
            if redup or prev in _DI_NEUTRAL_PREV:
                _set(readings, i, "de", NEUTRAL)


# ---- tone sandhi -----------------------------------------------------------
def _yi_exception(chars: str, i: int) -> bool:
    n = len(chars)
    prev = chars[i - 1] if i > 0 else ""
    nxt = chars[i + 1] if i + 1 < n else ""
    if prev == "第":
        return True
    if i + 1 >= n:
        return True
    if nxt in _NUMERALS:  # digit-by-digit reading: 一一, 一九九八, 一七 ...
        return True
    if prev in _NUMERALS and nxt in _NUMERALS:
        return True
    # 之一 / 唯一 / 统一 / 万一 / 不一 / 一一 / 甫一 ...
    if prev in {"之", "唯", "统", "万", "不", "甫", "划", "归", "纯", "专", "单", "同", "初"}:
        return True
    if i + 1 < n and chars[i:i + 2] == "一一":
        return True
    return False


def _apply_yi_bu(chars: str, readings: list[list], tone_base: list[int]) -> None:
    """Apply 一 / 不 tone sandhi from the *underlying* tone of the following syllable.

    ``tone_base`` is the lexical tone captured before neutral-tone reduction, so
    一个 (ge4 -> neutral ge) still gives yí ge, and 不是 (shì4) gives bú shì.
    """
    n = len(chars)
    for i, ch in enumerate(chars):
        if ch not in ("一", "不"):
            continue
        nt = 0
        if i + 1 < n:
            nt = tone_base[i + 1]
            if nt == NEUTRAL:
                nt = citation_tone(chars[i + 1]) or 0
        if ch == "一":
            if _yi_exception(chars, i):
                new = 1
            else:
                new = 2 if nt == 4 else (4 if nt in (1, 2, 3) else readings[i][1])
            _set(readings, i, "yi", new, lock=readings[i][2])
        else:
            prev = chars[i - 1] if i > 0 else ""
            nxt = chars[i + 1] if i + 1 < n else ""
            if (i + 1 >= n and prev) or (prev and prev == nxt and nxt):
                # sentence-final 不 / A不A reduplication: neutral
                _set(readings, i, "bu", NEUTRAL, lock=readings[i][2])
            else:
                _set(readings, i, "bu", 2 if nt == 4 else 4, lock=readings[i][2])


def _apply_third_tone(chars: str, readings: list[list], word_starts: set[int], prosody: list[int]) -> None:
    """Third-tone sandhi: right-to-left inside a prosodic phrase.

    Runs of third tones end at punctuation runs (we only see one run here), at a predicted
    phrase break (prosody >= 1) and at neutral-tone syllables.  For three third tones
    A-B-C the observed BZNSYP convention is structure dependent: same-word AB gives
    (2,2,3); otherwise (3,2,3).
    """
    n = len(chars)
    i = 0
    while i < n:
        if readings[i][1] != 3:
            i += 1
            continue
        j = i
        while j + 1 < n and readings[j + 1][1] == 3 and prosody[j] < 1:
            j += 1
        k = j - i + 1
        if k >= 2:
            # right-to-left: every third tone followed by a third tone becomes second
            for p in range(j - 1, i - 1, -1):
                if readings[p + 1][1] == 3:
                    _set(readings, p, base_of(readings[p][0]), 2, lock=readings[p][2])
            if k == 3 and (i + 1) not in word_starts:
                # [AB][C]: A and B in the same word -> BZNSYP marks both as second
                _set(readings, i, base_of(readings[i][0]), 2, lock=readings[i][2])
        i = j + 1


# ---------------------------------------------------------------------------
# Rule-based prosody grouping
# ---------------------------------------------------------------------------
_BREAK_BEFORE = set(
    "或和与及并而且但却是也则均已还又再将曾正每最更必被把让给对向从自于为以因所如若虽当等各互共仍尚"
    "只才就都亦唯刚共毫略稍颇甚"
)
_STRONG_BREAK_BEFORE = set("或和与及并而但却是则均已还又再将曾正每最更必被把让给对向从自于为以因所如若虽当等")
_CLAUSE_START = set("但不过然而却而可是因此所以于是然后接着如果虽然因为由于即使无论只要只有除非当另外此外同时")
_AFTER_SUFFIX = set("者员家们长员生性化度力感心意事物品等后前时上下里中内外间旁边")
_FUNCTION_WORDS = set("的了着过吗呢吧啊呀啦嘛哟哦呗和与及或并而且但却是就也还又再才都已被把让给对向从自于为以因所如若虽当等很太最更不没在有着之其此")

# Character classes used by the prosody boundary feature extractor.  They are deliberately
# coarse and linguistic (function-word classes, suffix classes) rather than corpus n-grams.
_PRON = set("我你您他她它咱谁这那哪其此各每某另本该")
_CONJ1 = set("或和与及并而且但却是则虽故因若如")
_ADV1 = set("也都不就还又再才已曾正将很太最更必均皆亦仍尚互共")
_PREP1 = set("在从对向往把被给让叫使于以为按据凭靠随跟同比照依")
_NEG1 = set("不没未别莫勿非")
_AUX1 = set("是有会能要可以应须想愿意需敢肯该当")
_NUM1 = set("一二三四五六七八九十两零百千万亿几半")
_SUFFIX1 = set("者员家们长员生性化度力感心意事物品等后前时上下里中内外间旁边")
_PARTICLE1 = set("的了着过吗呢吧啊呀啦嘛哟哦呗")
_MULTI_CONJ = set([
    "但是", "不过", "然而", "可是", "因此", "所以", "于是", "然后", "接着", "如果", "虽然", "因为",
    "由于", "即使", "无论", "只要", "只有", "除非", "另外", "此外", "同时", "或者", "以及", "并且",
    "而是", "而且", "还是", "还有", "就是", "只是", "甚至", "尤其", "比如", "例如", "其中", "之后",
    "之前", "以后", "以前", "以来", "之间", "之一", "的话", "为什么", "是因为", "不仅", "否则", "尽管",
    "不论", "不管", "一旦", "以便", "以免", "何况", "况且", "因而", "从而", "进而", "总之", "譬如",
])
_PRON2 = set([
    "我们", "你们", "他们", "她们", "它们", "咱们", "大家", "自己", "什么", "怎么", "为什么",
    "哪里", "哪儿", "这里", "那里", "这个", "那个", "这些", "那些", "这样", "那样",
])
_FUNC_WORDS = set(
    "的 了 着 过 吗 呢 吧 啊 呀 啦 嘛 哟 哦 呗 和 与 及 或 并 而 且 但 却 是 就 也 还 又 再 才 都 已 "
    "被 把 让 给 对 向 从 自 于 为 以 因 所 如 若 虽 当 等 很 太 最 更 不 没 在 有 之 其 此 个 些 每 "
    "各 某 该 本 这 那 我 你 他 她 它 咱 谁 哪".split()
)


def prosody_features(chars: str, word_starts: set[int], i: int,
                     sorted_starts: list[int] | None = None) -> list[str]:
    """Sparse feature names describing the gap between chars[i] and chars[i+1]."""
    n = len(chars)
    prev = chars[i]
    nxt = chars[i + 1]
    f = ["bias", "pc=" + prev, "nc=" + nxt, "pnc=" + prev + nxt]
    if i > 0:
        f.append("ppc=" + chars[i - 1] + prev)
    if i + 2 < n:
        f.append("nnc=" + nxt + chars[i + 2])
    starts = sorted_starts if sorted_starts is not None else sorted(word_starts)
    # previous word start (<= i) and next word end (> i+1)
    lo, hi = 0, len(starts)
    while lo < hi:
        mid = (lo + hi) // 2
        if starts[mid] <= i:
            lo = mid + 1
        else:
            hi = mid
    pstart = starts[lo - 1] if lo else 0
    nxt_idx = lo + 1 if lo < len(starts) and starts[lo] == i + 1 else lo
    nend = starts[nxt_idx] if nxt_idx < len(starts) else n
    pword = chars[pstart:i + 1]
    nword = chars[i + 1:nend]
    f.append("pw=" + pword)
    f.append("nw=" + nword)
    f.append("pwlen=" + str(min(len(pword), 5)))
    f.append("nwlen=" + str(min(len(nword), 5)))
    f.append("pos=" + str(min(i + 1, 20)))
    f.append("end=" + str(min(n - (i + 1), 10)))
    f.append("nlen=" + str(min(n, 30) // 2 * 2))
    for cls, S in (("pron", _PRON), ("conj", _CONJ1), ("adv", _ADV1), ("prep", _PREP1),
                   ("neg", _NEG1), ("aux", _AUX1), ("num", _NUM1), ("suffix", _SUFFIX1),
                   ("part", _PARTICLE1)):
        if prev in S:
            f.append("prev_is=" + cls)
        if nxt in S:
            f.append("next_is=" + cls)
    n2 = chars[i + 1:i + 3]
    if n2 in _MULTI_CONJ:
        f.append("multi=" + n2)
    if n2 in _PRON2:
        f.append("pron2=" + n2)
    if prev in _FUNC_WORDS:
        f.append("prev_func")
    if nxt in _FUNC_WORDS:
        f.append("next_func")
    if pword in _FUNC_WORDS:
        f.append("pword_func")
    if nword in _FUNC_WORDS:
        f.append("nword_func")
    if len(pword) >= 2:
        f.append("pw_long")
    if len(nword) == 1:
        f.append("nw_single")
    if pword[-1] in _SUFFIX1:
        f.append("pw_suffix")
    if len(pword) >= 2:
        f.append("pw_last=" + pword[-1])
    if len(nword) <= 2:
        f.append("nw_full=" + nword)
    return f


@lru_cache(maxsize=1)
def load_prosody_model() -> dict | None:
    """Lightweight logistic boundary model trained on the BZNSYP *train* split (#2/#3).

    Runtime scoring is pure Python: feature names are hashed with crc32 into a fixed-size
    weight vector, so no sklearn dependency is needed by the client.
    """
    path = RESOURCE_DIR / "prosody_zh_model.json"
    if not path.exists():
        return None
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if "w1" not in m or "dim" not in m:
        return None
    return m


def _hash_idx(name: str, dim: int) -> int:
    return zlib.crc32(name.encode("utf-8")) % dim


def _score_prosody_model(chars: str, word_starts: set[int], model: dict) -> list[float]:
    dim = int(model["dim"])
    w1 = model["w1"]
    bias = float(model.get("bias", 0.0))
    n = len(chars)
    probs = [0.0] * n
    starts = sorted(word_starts)
    for i in range(n - 1):
        if (i + 1) not in word_starts:
            continue
        z = bias
        for feat in prosody_features(chars, word_starts, i, starts):
            z += w1[_hash_idx(feat, dim)]
        probs[i] = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))
    return probs


def predict_prosody_rules(chars: str, word_starts: set[int], *, max_phrase: int = 9) -> list[int]:
    """Fallback rule-based prosody grouping used when the trained boundary model is absent."""
    n = len(chars)
    levels = [0] * n
    last = 0
    for i in range(n - 1):
        nxt_pos = i + 1
        if nxt_pos not in word_starts:
            continue
        nxt = chars[nxt_pos]
        prev = chars[i]
        span = nxt_pos - last
        two = chars[nxt_pos:nxt_pos + 2]
        lvl = 0
        if two in {"但是", "不过", "然而", "可是", "因此", "所以", "于是", "如果", "虽然",
                   "因为", "由于", "即使", "无论", "只要", "只有", "除非", "另外", "此外"}:
            lvl = 2
        elif nxt in {"或", "和", "与", "及", "并", "而", "但", "却", "则"} and span >= 2:
            lvl = 1
        elif prev in _AFTER_SUFFIX and nxt not in _FUNCTION_WORDS and span >= 3:
            lvl = 1
        if lvl:
            levels[i] = max(levels[i], lvl)
            last = nxt_pos
    return levels


def predict_prosody(chars: str, tones: list[int], word_starts: set[int], *, max_phrase: int = 9) -> list[int]:
    """Predict model-facing phrase-internal boundary levels after each Hanzi (0/1/2).

    Boundaries are only placed at word boundaries.  Uses the lightweight boundary model
    (``prosody_zh_model.json``) when available; otherwise a conservative rule fallback.
    """
    model = load_prosody_model()
    n = len(chars)
    if model is None:
        return predict_prosody_rules(chars, word_starts, max_phrase=max_phrase)
    probs = _score_prosody_model(chars, word_starts, model)
    th1 = float(model.get("threshold1", 0.6))
    th2 = float(model.get("threshold2", 0.75))
    levels = [0] * n
    strong_clause = {"但是", "不过", "然而", "可是", "因此", "所以", "于是", "如果", "虽然", "因为",
                     "由于", "即使", "无论", "只要", "只有", "除非", "而", "却", "但"}
    for i in range(n - 1):
        p = probs[i]
        if p < th1:
            continue
        lvl = 1
        two = chars[i + 1:i + 3]
        # #3 (major phrase break) is rare and hard to predict; upgrade only strong clause
        # onsets where the boundary model is confident.
        if (two in strong_clause or chars[i + 1] in strong_clause) and p >= th2:
            lvl = 2
        levels[i] = lvl
    return levels


def analyze_run(text: str, word_starts: set[int] | None = None) -> RunAnalysis:
    """Analyse one pure-Hanzi run.  ``word_starts`` are 0-based indices of word starts."""
    chars = text
    n = len(chars)
    if word_starts is None:
        word_starts = set(range(n))
    readings = _base_readings(chars)
    _apply_lexicon(chars, readings)
    # contextual polyphones / 得 first (some of them also decide a neutral reading)
    _apply_context_polyphones(chars, readings)
    # lexical tones before neutral reduction and sandhi (used for 一/不 decisions)
    tone_base = [r[1] for r in readings]
    _apply_neutral_rules(chars, readings)
    _apply_yi_bu(chars, readings, tone_base)
    prosody = predict_prosody(chars, [r[1] for r in readings], word_starts)
    _apply_third_tone(chars, readings, word_starts, prosody)
    pinyin = [f"{r[0]}{r[1]}" for r in readings]
    tones = [int(r[1]) for r in readings]
    return RunAnalysis(chars=chars, pinyin=pinyin, tone_base=tone_base, tone=tones, prosody=prosody)
