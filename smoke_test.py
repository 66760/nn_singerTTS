#!/usr/bin/env python
"""End-to-end smoke test for the nn_singerTTS GUI (real SynthV export + offscreen-friendly).

Run from the client folder:
    E:\\workspace\\model_workspace\\nnsinger\\.venv\\Scripts\\python.exe smoke_test.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QFont, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from client import paths, theme  # noqa: E402
from client.main_window import MainWindow  # noqa: E402

TEXT = "你好，世界！今天天气真不错，我们出去走走吧。"
MESSAGES: list[tuple[str, str, str]] = []


def _patch_message_boxes():
    def make(kind):
        def fn(parent, title, text, *args, **kwargs):
            MESSAGES.append((kind, str(title), str(text)))
            print(f"[messagebox:{kind}] {title}: {text}", flush=True)
            return QMessageBox.Ok

        return fn

    QMessageBox.warning = staticmethod(make("warning"))
    QMessageBox.information = staticmethod(make("information"))
    QMessageBox.critical = staticmethod(make("critical"))


def wait_until(app: QApplication, predicate, timeout: float = 120.0, label: str = ""):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.processEvents(QEventLoop.AllEvents, 100)
        if predicate():
            return True
        time.sleep(0.05)
    raise TimeoutError(f"timeout waiting for {label}")


def main() -> int:
    paths.ensure_runtime_dirs()
    _patch_message_boxes()
    app = QApplication(sys.argv)
    app.setApplicationName(paths.APP_NAME)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    icon = paths.ASSETS / "icon.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    app.setStyleSheet(theme.STYLESHEET)

    win = MainWindow()
    win.resize(1320, 900)
    win.show()
    app.processEvents()
    win.text_edit.setPlainText(TEXT)
    win.name_edit.setText("demo_zh")
    win.dir_edit.setText(str(ROOT / "outputs"))
    app.processEvents()

    print("starting generate .svp...", flush=True)
    win._start(render=False)
    wait_until(app, lambda: not win._busy and win._thread is None, timeout=150.0, label="generate")
    print("status:", win.status_pill.text(), "|", win.status_line.text(), flush=True)
    print("log tail:", win.log_view.toPlainText().splitlines()[-5:], flush=True)

    svp = ROOT / "outputs" / "demo_zh.svp"
    plan = ROOT / "outputs" / "demo_zh.plan.json"
    assert svp.exists() and svp.stat().st_size > 10000, f"missing svp {svp}"
    assert plan.exists(), f"missing plan {plan}"
    assert win._svp_path, "client did not retain result path"
    assert not MESSAGES, f"unexpected message boxes: {MESSAGES}"
    assert not hasattr(win, "btn_render") and not hasattr(win, "btn_play") and not hasattr(win, "btn_stop")
    print(f"OK svp={svp.stat().st_size} bytes", flush=True)

    # Capture screenshots from each result tab.
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    for idx, fname in ((0, "client_screenshot_contour.png"), (2, "client_screenshot_table.png")):
        win.tabs.setCurrentIndex(idx)
        app.processEvents()
        time.sleep(0.15)
        app.processEvents()
        win.grab().save(str(docs / fname))
        print("saved", docs / fname, flush=True)

    win.close()
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
