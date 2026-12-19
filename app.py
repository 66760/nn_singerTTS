#!/usr/bin/env python
"""Entry point for the nn_singerTTS lightweight desktop client."""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QFont, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from client import paths, theme  # noqa: E402


def _install_excepthook(log_dir: Path):
    import time

    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            with open(log_dir / "client.log", "a", encoding="utf-8") as f:
                f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] UNHANDLED\n{text}\n")
        except Exception:
            pass
        try:
            QMessageBox.critical(None, "程序错误", f"发生未处理的错误：\n{exc}\n\n详情已写入 logs/client.log")
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = hook


def _run_self_test(out_dir: str | None = None) -> int:
    """Headless smoke test used to verify a packaged build without opening the GUI."""
    import json

    from client.worker import generate_svp

    out = Path(out_dir or (paths.DEFAULT_OUT_DIR / "packaged_self_test")).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for name, text in (("zh", "你好，世界。"), ("en", "Hello, world!")):
        summary, plan, _utt = generate_svp(
            text, 1.0, {"musical_type": "rap", "rap_pitch_bias_cents": 55.0},
            out, f"packaged_self_test_{name}", checkpoint=paths.MODEL_PATH,
        )
        sv1_path = summary.get("sv1_path") or ""
        if not sv1_path:
            raise RuntimeError(f"SV1 兼容工程未生成：{name}")
        sv1_doc = json.loads(Path(sv1_path).read_text(encoding="utf-8"))
        sv1_notes = sv1_doc["tracks"][0]["mainGroup"]["notes"]
        results.append({
            "name": name,
            "svp": summary["svp_path"],
            "sv1": sv1_path,
            "sv1_version": sv1_doc.get("version"),
            "sv1_notes": len(sv1_notes),
            "sv1_all_c4": all(n["pitch"] == 60 for n in sv1_notes),
            "sv1_all_singing": all(n["musicalType"] == "singing" for n in sv1_notes),
            "notes": len(plan["notes"]),
            "first_onset": float(plan["notes"][0]["onset"]),
            "all_c4": all(n["pitch"] == 60 for n in plan["notes"]),
            "duration": float(plan["duration"]),
        })
    result = {"ok": True, "version": paths.VERSION, "runs": results}
    (out / "self_test_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if "--self-test" in argv:
        try:
            idx = argv.index("--self-test")
            out_arg = argv[idx + 1] if idx + 1 < len(argv) and not argv[idx + 1].startswith("--") else None
            return _run_self_test(out_arg)
        except Exception:
            import traceback
            try:
                target = Path(argv[argv.index("--self-test") + 1]) if len(argv) > argv.index("--self-test") + 1 else paths.DEFAULT_OUT_DIR
                target.mkdir(parents=True, exist_ok=True)
                (target / "self_test_error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            except Exception:
                pass
            return 1
    app = QApplication(argv)
    app.setApplicationName(paths.APP_NAME)
    app.setApplicationDisplayName("nn_singerTTS")
    app.setOrganizationName("nn_singerTTS")
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    icon_path = paths.ASSETS / "icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    app.setStyleSheet(theme.STYLESHEET)

    paths.ensure_runtime_dirs()
    _install_excepthook(paths.LOG_DIR)

    from client.main_window import MainWindow

    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
