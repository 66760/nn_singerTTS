from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Unit:
    """One sung/notated syllable (a Chinese character or an English syllable)."""

    text: str
    phones: list[str]
    lang: str = "zh"  # "zh" | "en"
    lyric: str = ""
    phone_durs: list[float] = field(default_factory=list)
    word_index: int = 0
    word_pos: int = 0
    word_len: int = 1
    tone: int = 0  # zh: 1..5 (surface tone fed to the model, sandhi applied); en: stress 0/1/2
    pause_after: int = 0  # 0 none, 1 comma, 2 clause, 3 sentence (audible pause level)
    start: float = 0.0
    end: float = 0.0
    # --- Chinese frontend diagnostics / model prosody feature -----------------
    pinyin: str = ""  # surface pinyin with tone digit, e.g. "ni2"
    tone_base: int = 0  # lexical tone before sandhi / neutral-tone reduction
    prosody_level: int = 0  # 0..3 phrase boundary level fed to the model (training: gold pause level)

    def __post_init__(self) -> None:
        if not self.lyric:
            self.lyric = self.text

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Unit":
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


@dataclass
class Utterance:
    id: str
    lang: str  # "zh" | "en" | "mixed"
    text: str
    units: list[Unit]
    audio: str | None = None
    duration: float | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "lang": self.lang,
            "text": self.text,
            "units": [u.to_dict() for u in self.units],
            "audio": self.audio,
            "duration": self.duration,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Utterance":
        return cls(
            id=d["id"],
            lang=d.get("lang", "zh"),
            text=d.get("text", ""),
            units=[Unit.from_dict(u) for u in d["units"]],
            audio=d.get("audio"),
            duration=d.get("duration"),
        )
