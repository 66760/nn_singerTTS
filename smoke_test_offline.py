#!/usr/bin/env python
"""GUI generation test that does NOT touch SynthV.

Generates .svp/.plan.json for the Chinese and English demo texts with the current model,
then loads pre-rendered WAVs (if supplied) to exercise the result views (no playback) and
write fresh documentation screenshots. Used when SynthV is busy with another project.

Usage:
    python smoke_test_offline.py --zh-wav path\\demo_zh_normal_MixDown.wav --en-wav path\\demo_en_normal_MixDown.wav
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEventLoop, QSettings  # noqa: E402
from PySide6.QtGui import QFont, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox  # noqa: E402

from client import __version__, paths, theme  # noqa: E402
from client.main_window import MainWindow  # noqa: E402
from svspeak.project import TTS_PROJECT_SUFFIX, load_tts_project  # noqa: E402

ZH = "你好，世界！今天天气真不错，我们出去走走吧。"
EN = "Hello, world! This is a small neural network that makes a virtual singer speak naturally."
MESSAGES: list[tuple] = []


def _patch():
    def make(kind):
        def fn(parent, title, text, *a, **k):
            MESSAGES.append((kind, str(title), str(text)))
            print(f"[messagebox:{kind}] {title}: {text}", flush=True)
            return QMessageBox.Ok
        return fn
    QMessageBox.warning = staticmethod(make("warning"))
    QMessageBox.information = staticmethod(make("information"))
    QMessageBox.critical = staticmethod(make("critical"))


def wait(app, predicate, timeout=120.0, label=""):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.processEvents(QEventLoop.AllEvents, 100)
        if predicate():
            return True
        time.sleep(0.04)
    raise TimeoutError(label)


def run_task(app, win, text, name, render=False):
    win.text_edit.setPlainText(text)
    win.name_edit.setText(name)
    win.dir_edit.setText(str(ROOT / "outputs"))
    app.processEvents()
    win._start(render=render)
    wait(app, lambda: (not win._busy) and win._thread is None, timeout=120, label=f"task {name}")
    assert not MESSAGES, MESSAGES
    return win._svp_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zh-wav", default="")
    ap.add_argument("--en-wav", default="")
    args = ap.parse_args()
    paths.ensure_runtime_dirs()
    _patch()
    app = QApplication(sys.argv)
    app.setApplicationName(paths.APP_NAME)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    icon = paths.ASSETS / "icon.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    app.setStyleSheet(theme.STYLESHEET)

    # Use an isolated settings file so this test neither depends on nor overwrites the
    # user's real client preferences (registry HKCU\Software\nn_singerTTS\svspeak_client).
    settings_dir = Path(tempfile.mkdtemp(prefix="nn_singer_tts_smoke_"))
    settings = QSettings(str(settings_dir / "client.ini"), QSettings.IniFormat)
    win = MainWindow(settings=settings)
    win.resize(1320, 1020)
    win.show()
    app.processEvents()
    # Blank input with placeholder, no sample buttons, and no hardcoded singer/voicebank label.
    assert win.text_edit.toPlainText() == ""
    assert win.text_edit.placeholderText() == "在这里输入要“说”的字"
    assert win.name_edit.text() == "未命名"
    assert not hasattr(win, "sample_chips")
    assert not hasattr(win, "btn_render") and not hasattr(win, "btn_play") and not hasattr(win, "btn_stop")
    assert not hasattr(win, "player")
    assert win.btn_open_sv.parent() is not None and win.btn_open_sv.isEnabled() is False
    assert win.btn_open_sv.text() == "在 SynthV 2 中打开"
    assert win.btn_open_sv1.parent() is not None and win.btn_open_sv1.isEnabled() is False
    assert win.btn_open_sv1.text() == "在 SynthV 1 中打开"
    # Settings button is in the top-right header; both SynthV .exe paths start empty.
    assert win.btn_settings.parent() is not None and win.btn_settings.text() == "设置"
    assert win._synthv2_exe == "" and win._synthv1_exe == ""
    assert win.chk_repair_gaps.isChecked() is True
    assert "自动修补" in win.chk_repair_gaps.text()
    top_texts = [lbl.text() for lbl in win.findChildren(QLabel)]
    assert "本地离线推理" not in top_texts and f"v{__version__}" not in top_texts
    assert "诗岸" not in " ".join(top_texts) and "AI 2" not in " ".join(top_texts)

    # --- Chinese generation, attach a pre-rendered WAV, verify result UI ---
    svp = run_task(app, win, ZH, "demo_zh", render=False)
    assert Path(svp).exists()
    project_path = ROOT / "outputs" / f"demo_zh{TTS_PROJECT_SUFFIX}"
    assert project_path.exists(), project_path
    saved_doc = load_tts_project(project_path)
    assert saved_doc["text"] == ZH and saved_doc["name"] == "demo_zh"
    assert saved_doc["options"]["curve_options"]["loudness"]["enabled"] is False
    assert saved_doc["options"]["curve_options"]["pitchDelta"] == {"enabled": True, "scale": 1.0}
    assert saved_doc["options"]["pitch_center"] == 60.0
    assert saved_doc["options"]["pitch_scale"] == 1.0
    assert saved_doc["options"]["pitch_shift"] == 0.0
    assert saved_doc["options"]["repair_note_gaps"] is True
    # Generated SVP must not name/hardcode a voicebank and its note groups must be complete.
    raw = svp.read_text(encoding="utf-8")
    assert "MEDIUM5" not in raw and "Shian" not in raw
    # SV1-compatible project is written next to the SV2 file and uses the SV1 v134 layout.
    assert win._sv1_path is not None and win._sv1_path.exists()
    assert win.btn_open_sv1.isEnabled()
    sv1_doc = json.loads((ROOT / "outputs" / "demo_zh_sv1.svp").read_text(encoding="utf-8"))
    assert sv1_doc["version"] == 134 and sv1_doc["library"] == []
    sv1_group = sv1_doc["tracks"][0]["mainGroup"]
    sv1_notes = sv1_group["notes"]
    assert sv1_notes and all(n["musicalType"] == "singing" for n in sv1_notes)
    assert all(n["pitch"] == 60 and n["lyrics"] for n in sv1_notes)
    assert abs(sv1_notes[0]["onset"] / 1411200000.0 - 1.0) < 1e-6
    assert sv1_group["parameters"]["pitchDelta"]["points"]
    assert "mouthOpening" not in sv1_group["parameters"]
    assert sv1_doc["tracks"][0]["mainRef"]["database"]["name"] == ""
    # v1.5.2: all exported notes use MIDI C4 (60), pitchDelta is relative to C4.
    plan_doc = json.loads((ROOT / "outputs" / "demo_zh.plan.json").read_text(encoding="utf-8"))
    assert all(u["pitch"] == 60 and "median_f0_midi" in u for u in plan_doc["units"])
    # v1.5.3: first note starts at 1.0 s and the preview follows the exported held curve.
    assert abs(plan_doc["units"][0]["onset"] - 1.0) < 1e-3
    assert win.contour._pitch_curve and win.contour._pitch_curve[0][0] == 0.0
    print("TTS project saved:", project_path.name, "| SVP neutral voicebank: OK | SV1 v134: OK", flush=True)
    zh_wav = ROOT / "outputs" / "demo_zh_MixDown.wav"
    if args.zh_wav:
        assert Path(args.zh_wav).exists(), args.zh_wav
        shutil.copyfile(args.zh_wav, zh_wav)
    if zh_wav.exists():
        win._on_rendered(str(zh_wav))
        win._set_status("渲染完成", "ok")
        win.status_line.setText("完成：已生成 .svp 与 WAV")
        win._append_log("任务完成：WAV 已就绪。")
        win._refresh_actions()
        app.processEvents()
        print("zh waveform view populated:", win.waveform._peaks is not None, flush=True)
        docs = ROOT / "docs"
        for idx, fname in ((1, "client_screenshot_waveform.png"), (0, "client_screenshot_contour.png"), (2, "client_screenshot_table.png")):
            win.tabs.setCurrentIndex(idx)
            app.processEvents()
            time.sleep(0.12)
            app.processEvents()
            win.grab().save(str(docs / fname))
            print("saved", docs / fname, flush=True)

        # UI round-trip: mangle the controls, then load the generated project file back.
        win.text_edit.setPlainText("临时文本")
        win.name_edit.setText("temp_name")
        win._set_rate(1.3)
        win.chk_rap.setChecked(False)
        win.chk_repair_gaps.setChecked(False)
        win.pitch_center_spin.setValue(67.0)
        win.pitch_scale_spin.setValue(1.35)
        win.p_pitch_shift.setValue(3.5)
        win.curve_controls["pitchDelta"]["scale"].setValue(0.25)
        win.curve_controls["loudness"]["check"].setChecked(True)
        assert win._load_tts_project_file(project_path)
        app.processEvents()
        assert win.text_edit.toPlainText() == ZH
        assert win.name_edit.text() == "demo_zh"
        assert abs(win.rate_spin.value() - 1.0) < 1e-6
        assert win.chk_rap.isChecked()
        assert win.chk_repair_gaps.isChecked()
        assert abs(win.pitch_center_spin.value() - 60.0) < 1e-6
        assert abs(win.pitch_scale_spin.value() - 1.0) < 1e-6
        assert abs(win.p_pitch_shift.value() - 0.0) < 1e-6
        assert abs(win.curve_controls["pitchDelta"]["scale"].value() - 1.0) < 1e-6
        assert not win.curve_controls["loudness"]["check"].isChecked()
        assert win.curve_controls["pitchDelta"]["check"].isChecked()
        # loading a project clears stale results/buttons from the previous task
        assert win._svp_path is None and win._sv1_path is None and win._wav_path is None
        assert not win.btn_open_sv.isEnabled() and not win.btn_open_sv1.isEnabled()
        print("TTS project UI reload: OK", flush=True)

    # --- English generation, attach a pre-rendered WAV ---
    svp_en = run_task(app, win, EN, "demo_en", render=False)
    assert Path(svp_en).exists()
    assert win._sv1_path is not None and win._sv1_path.exists()
    en_sv1 = json.loads(win._sv1_path.read_text(encoding="utf-8"))
    assert en_sv1["version"] == 134 and all(n["pitch"] == 60 for n in en_sv1["tracks"][0]["mainGroup"]["notes"])
    en_project = ROOT / "outputs" / f"demo_en{TTS_PROJECT_SUFFIX}"
    assert en_project.exists(), en_project
    assert load_tts_project(en_project)["text"] == EN
    en_wav = ROOT / "outputs" / "demo_en_MixDown.wav"
    if args.en_wav:
        assert Path(args.en_wav).exists(), args.en_wav
        shutil.copyfile(args.en_wav, en_wav)
    print("outputs:", [p.name for p in (ROOT / "outputs").iterdir()], flush=True)

    # close without persisting test text/name
    win.name_edit.clear()
    win.close()
    app.processEvents()
    shutil.rmtree(settings_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
