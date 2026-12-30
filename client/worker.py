"""Background generation + SynthV rendering tasks for the GUI."""
from __future__ import annotations

import copy
import json
import math
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from . import paths
from .paths import MODEL_PATH

_MODEL_CACHE: dict[str, object] = {}


def _get_model(checkpoint: str | Path):
    from svspeak.synth import ProsodyModel

    key = str(Path(checkpoint).resolve())
    if key not in _MODEL_CACHE:
        _MODEL_CACHE[key] = ProsodyModel(checkpoint, device="auto")
    return _MODEL_CACHE[key]


def _log_file(line: str) -> None:
    try:
        paths.LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(paths.LOG_DIR / "client.log", "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {line}\n")
    except Exception:
        pass


def _make_summary(text: str, plan: dict, utt, svp_path: Path, plan_path: Path, elapsed: float,
                  sv1_path: Path | None = None) -> dict:
    fc = plan.get("frame_curves", {})
    times = fc.get("frame_times")
    f0s = fc.get("f0_abs_midi")
    track: list[list[float]] = []
    if times is not None and f0s is not None and len(times):
        step = max(1, int(math.ceil(len(times) / 520)))
        for i in range(0, len(times), step):
            t = float(times[i])
            v = float(f0s[i])
            if math.isfinite(v):
                track.append([round(t, 3), round(v, 3)])
    # v1.5.3 preview: use the actual exported pitchDelta curve (C4 base + held edges)
    # so the GUI shows the same start/end holds and pause bridges as the .svp.
    pitch_curve: list[list[float]] = []
    notes = plan.get("notes", [])
    delta_pts = (plan.get("curves") or {}).get("pitchDelta", [])
    if notes and delta_pts:
        default_base = float(notes[0].get("pitch", 60)) + float(notes[0].get("detune", 0) or 0) / 100.0
        intervals = [(float(n.get("onset", 0.0)), float(n.get("onset", 0.0)) + float(n.get("duration", 0.0)),
                      float(n.get("pitch", 60)) + float(n.get("detune", 0) or 0) / 100.0) for n in notes]
        for t, delta in delta_pts:
            t = float(t)
            base = default_base
            for a, b, nb in intervals:
                if a - 1e-6 <= t <= b + 1e-6:
                    base = nb
                    break
            pitch_curve.append([round(t, 3), round(base + float(delta) / 100.0, 3)])
    units = []
    for u in plan.get("units", []):
        units.append(
            {
                "text": u.get("text", ""),
                "lang": u.get("lang", ""),
                "onset": round(float(u.get("onset", 0.0)), 4),
                "duration": round(float(u.get("duration", 0.0)), 4),
                "pause_after": int(u.get("pause_after", 0)),
                "pitch": int(u.get("pitch", 60)),
                "median_f0_hz": u.get("median_f0_hz", 0.0),
                "phones": list(u.get("phones", [])),
            }
        )
    return {
        "text": text,
        "name": svp_path.stem,
        "lang": plan.get("lang", utt.lang),
        "rate": float(plan.get("rate", 1.0)),
        "svp_path": str(svp_path),
        "plan_path": str(plan_path),
        "sv1_path": str(sv1_path) if sv1_path and sv1_path.exists() else "",
        "sv1_bytes": sv1_path.stat().st_size if sv1_path and sv1_path.exists() else 0,
        "out_dir": str(svp_path.parent),
        "duration": round(float(plan.get("duration", 0.0)), 3),
        "svp_bytes": svp_path.stat().st_size,
        "n_notes": len(units),
        "units": units,
        "track": track,
        "pitch_curve": pitch_curve,
        "curve_points": {k: len(v) for k, v in plan.get("curves", {}).items()},
        "elapsed": round(elapsed, 2),
    }


def generate_svp(text: str, rate: float, advanced: dict, out_dir: str | Path, name: str, checkpoint: str | Path = MODEL_PATH,
                 log=None, progress=None) -> tuple[dict, dict, object]:
    """Run the svspeak pipeline and write <name>.svp + <name>.plan.json. Returns (summary, plan, utt)."""
    from svspeak.synth import synth_to_svp
    from svspeak.text import plan_text

    log = log or (lambda *_: None)
    progress = progress or (lambda *_: None)
    t0 = time.time()
    text = (text or "").strip()
    if not text:
        raise ValueError("请输入要转换的文本。")
    advanced = dict(advanced)
    musical_type = str(advanced.pop("musical_type", "rap") or "rap")
    if musical_type not in ("rap", "singing"):
        musical_type = "rap"
    curve_options = advanced.pop("curve_options", None)
    pitch_transform = advanced.pop("pitch_transform", None)
    repair_note_gaps = bool(advanced.pop("repair_note_gaps", True))
    try:
        rap_pitch_bias_cents = float(advanced.pop("rap_pitch_bias_cents", 0.0) or 0.0)
    except (TypeError, ValueError):
        rap_pitch_bias_cents = 0.0
    if musical_type != "rap":
        rap_pitch_bias_cents = 0.0
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    checkpoint = Path(checkpoint)
    if not checkpoint.exists():
        raise FileNotFoundError(f"找不到模型文件：{checkpoint}")

    progress(8, "正在加载小模型…")
    first_load = str(checkpoint.resolve()) not in _MODEL_CACHE
    model = _get_model(checkpoint)
    if first_load:
        log(f"模型已加载（{(checkpoint.stat().st_size / 1e6):.2f} MB，设备 {getattr(model, 'device', 'cpu')}）")
    progress(18, "正在切分文本与音素…")
    utt = plan_text(text)
    log(f"文本切分：{len(utt.units)} 个音节，语言={utt.lang}，模式={musical_type}")
    progress(30, "正在预测音节时长…")
    # One forward pass produces timing + frame curves; keep UI stages descriptive.
    progress(44, "正在预测 F0 / 气声 / 响度曲线…")
    plan = model.predict(utt, rate=float(rate), **advanced)
    plan["text"] = text
    plan["lang"] = utt.lang
    plan["rate"] = float(rate)
    if curve_options:
        from svspeak.curves import normalize_curve_options
        parts = []
        for key, cfg in normalize_curve_options(curve_options).items():
            parts.append(f"{key} {'开' if cfg['enabled'] else '关'}×{cfg['scale']:.2f}")
        log("曲线导出：" + "，".join(parts))
    if pitch_transform:
        from svspeak.pitch import normalize_pitch_transform
        pt = normalize_pitch_transform(pitch_transform)
        log(f"整体音高：中心 {pt['center']:.1f}（{_midi_name(int(round(pt['center'])))}）×{pt['scale']:.2f}，"
            f"平移 {pt['shift']:+.1f} 半音")
    if rap_pitch_bias_cents:
        log(f"诗岸 Rap 音高补偿：整条 pitchDelta +{rap_pitch_bias_cents:.0f} 音分（含保持/桥接点）")
    if not repair_note_gaps:
        log("音符间小空隙自动修补：关闭（保留原始音符时间）")
    log("SV2 音素提前补偿：中文多音素音节后移音符起点；相邻音符自动补齐保持连续（SV1 不受影响）")
    progress(58, "正在写入 .svp 工程与计划文件…")
    svp_path = out_dir / f"{name}.svp"
    # Keep an unmodified copy for the SV1-compatible vocal export: SV1 has no rap notes,
    # so the SV1 file uses singing notes and must not get the Rap-only +55c bias.
    sv1_plan = copy.deepcopy(plan)
    synth_to_svp(plan, svp_path, name=name, musical_type=musical_type,
                 curve_options=curve_options, pitch_transform=pitch_transform,
                 rap_pitch_bias_cents=rap_pitch_bias_cents, format_version="sv2",
                 repair_note_gaps=repair_note_gaps)
    sv1_path = out_dir / f"{name}_sv1.svp"
    try:
        synth_to_svp(sv1_plan, sv1_path, name=name, musical_type="singing",
                     curve_options=curve_options, pitch_transform=pitch_transform,
                     rap_pitch_bias_cents=0.0, format_version="sv1",
                     repair_note_gaps=repair_note_gaps)
        log(f"已写入 SV1 兼容工程：{sv1_path.name}（格式 v134 / singing，不含 Rap +55c 补偿）")
    except Exception as e:  # noqa: BLE001 - SV2 output remains usable even if SV1 export fails
        sv1_path = None
        log(f"SV1 兼容工程写入失败（不影响 SV2 工程）：{e}")
    plan_json = {k: v for k, v in plan.items() if k not in ("frame_curves", "curves")}
    plan_json["curve_points"] = {k: len(v) for k, v in plan["curves"].items()}
    plan_path = out_dir / f"{name}.plan.json"
    plan_path.write_text(json.dumps(plan_json, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = _make_summary(text, plan, utt, svp_path, plan_path, time.time() - t0, sv1_path=sv1_path)
    summary["repair_note_gaps"] = repair_note_gaps
    log(f"已写入：{svp_path.name}（{svp_path.stat().st_size / 1024:.1f} KB），预计时长 {summary['duration']:.2f} s")
    _log_file(f"GENERATED svp={svp_path} rate={rate} units={summary['n_notes']} duration={summary['duration']}")
    return summary, plan, utt


def svp_has_voicebank(svp_path: str | Path) -> bool:
    """True only if mainRef and all NoteGroups name a real (non-empty) voicebank."""
    try:
        doc = json.loads(Path(svp_path).read_text(encoding="utf-8"))
    except Exception:
        return False
    for track in doc.get("tracks", []) or []:
        main_db = (track.get("mainRef") or {}).get("database") or {}
        groups = track.get("groups") or []
        group_dbs = [(g.get("database") or {}) for g in groups]
        if not (main_db.get("name") and main_db.get("backendType")):
            return False
        if not group_dbs or any(not (g.get("name") and g.get("backendType")) for g in group_dbs):
            return False
    return True


def _midi_name(n: int) -> str:
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    return f"{names[n % 12]}{n // 12 - 1}"


NO_VOICE_MESSAGE = (
    "生成的 .svp 没有绑定虚拟歌姬（本客户端不预设、不选择声库），SynthV 无法直接自动渲染 WAV。\n"
    "请点击“在 SynthV 中打开”，在 SynthV 里选择你已安装的歌声后手动导出 WAV；\n"
    "或者另存为已绑定声库的工程后再用自动渲染。"
)


def render_with_synthv(svp_path: str | Path, out_dir: str | Path, name: str, timeout: float = 100.0,
                       log=None, progress=None) -> Path:
    """Open svp_path in the locally installed SynthV (reusing/closing idle windows) and export <name>_MixDown.wav."""
    import synthv_automation as sa
    import win_gui as g

    log = log or (lambda *_: None)
    progress = progress or (lambda *_: None)
    svp_path = Path(svp_path).resolve()
    out_dir = Path(out_dir)
    if not Path(sa.EXE).exists():
        raise RuntimeError(f"未找到 SynthV Studio 2 Pro：{sa.EXE}\n已生成 .svp，可在装有 SynthV 的电脑上手动打开。")
    if not svp_has_voicebank(svp_path):
        raise RuntimeError(NO_VOICE_MESSAGE)

    mw = sa.find_main_window()
    if mw and svp_path.stem not in mw[2]:
        title = mw[2]
        if title.rstrip().endswith("*"):
            raise RuntimeError("SynthV 正在编辑另一个有未保存更改的工程。请先保存或关闭它，再重新渲染。")
        log("正在关闭空闲的 SynthV 窗口…")
        if not sa.close_synthv(mw[1], timeout=8.0):
            raise RuntimeError("无法关闭当前 SynthV 窗口（可能有确认弹窗）。请手动处理后重试。")
        mw = None
    if mw is None:
        progress(70, "正在启动 Synthesizer V…")
        log("正在启动 Synthesizer V Studio 2 Pro…")
        try:
            sa.launch_svp(svp_path, wait_title=svp_path.stem, timeout=22.0)
        except TimeoutError:
            # Most common cause: the "自动恢复" prompt left by an earlier forced exit.
            cur = sa.find_main_window()
            if cur:
                log("SynthV 启动时出现弹窗，尝试取消并继续加载工程…")
                try:
                    sa.force_focus(cur[0])
                    time.sleep(0.25)
                    g.key(["esc"])
                except Exception:
                    pass
                time.sleep(1.0)
            found = None
            deadline = time.time() + 12.0
            while time.time() < deadline:
                time.sleep(0.5)
                for cand in g.find_windows():
                    if cand[2].startswith("Synthesizer V Studio 2 Pro") and svp_path.stem in cand[2]:
                        found = cand
                        break
                if found:
                    break
            if not found:
                raise RuntimeError(
                    "启动 SynthV 超时。请手动启动一次 SynthV，关闭“自动恢复 / 导入 / 提示”等弹窗后再点渲染。"
                )
            time.sleep(4.0)
            try:
                sa.force_focus(found[0])
            except Exception:
                pass
        mw = sa.find_main_window()
    if not mw:
        raise RuntimeError("没有找到 SynthV 主窗口。")
    pid = mw[1]
    log("SynthV 已加载工程，准备导出 WAV（可能要十几秒）…")
    progress(78, "正在让 SynthV 渲染并导出 WAV…")
    wav = sa.export_audio(pid, out_dir, name, timeout=timeout)
    if not Path(wav).exists():
        raise RuntimeError("SynthV 未生成 WAV 文件。")
    log(f"WAV 已导出：{Path(wav).name}（{Path(wav).stat().st_size / 1024:.0f} KB）")
    _log_file(f"RENDERED wav={wav} svp={svp_path}")
    progress(97, "WAV 渲染完成")
    return Path(wav)


class TaskThread(QThread):
    """Generate .svp and optionally render WAV in a worker thread."""

    log = Signal(str)
    progress = Signal(int, str)
    generated = Signal(dict)
    rendered = Signal(str)
    failed = Signal(str)

    def __init__(self, text: str, rate: float, advanced: dict, out_dir: str, name: str, render: bool,
                 checkpoint: str | Path = MODEL_PATH, timeout: float = 100.0, parent=None):
        super().__init__(parent)
        self.text = text
        self.rate = float(rate)
        self.advanced = dict(advanced)
        self.out_dir = str(out_dir)
        self.name = name
        self.render = bool(render)
        self.checkpoint = Path(checkpoint)
        self.timeout = float(timeout)

    def run(self):  # noqa: D401
        t0 = time.time()
        try:
            summary, _plan, _utt = generate_svp(
                self.text, self.rate, self.advanced, self.out_dir, self.name,
                checkpoint=self.checkpoint, log=self.log.emit, progress=self.progress.emit,
            )
            self.generated.emit(summary)
            if self.render:
                self.progress.emit(66, "SynthV 工程已生成，准备渲染 WAV…")
                wav = render_with_synthv(
                    summary["svp_path"], self.out_dir, self.name, timeout=self.timeout,
                    log=self.log.emit, progress=self.progress.emit,
                )
                self.rendered.emit(str(wav))
            self.progress.emit(100, f"完成 · 用时 {time.time() - t0:.1f} s")
        except Exception as e:  # noqa: BLE001
            tb = traceback.format_exc()
            _log_file("TASK FAILED\n" + tb)
            msg = str(e).strip() or type(e).__name__
            if not isinstance(e, (RuntimeError, ValueError, FileNotFoundError, TimeoutError)):
                msg = f"{type(e).__name__}: {msg}"
            self.failed.emit(msg)
