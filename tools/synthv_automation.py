"""Drive the locally installed genuine Synthesizer V Studio 2 Pro for render verification.

Only uses Win32 mouse/keyboard input + the app's own File > Export Audio render panel.
Coordinates are for this machine's 3200x2000 (200% DPI) maximized SynthV 2.3.1 layout.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import time
from pathlib import Path

from PIL import ImageGrab

import win_gui as g

EXE = r"C:\Program Files\Synthesizer V Studio 2 Pro\synthv-studio.exe"
u = g.user32
k = ctypes.windll.kernel32
u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]


def force_focus(hwnd: int, retries: int = 5, maximize: bool = False) -> bool:
    if maximize and not u.IsZoomed(hwnd):
        u.ShowWindow(hwnd, 3)  # SW_MAXIMIZE (only ever call on the main editor window)
        time.sleep(0.35)
    for _ in range(retries):
        fg = u.GetForegroundWindow()
        if fg == hwnd:
            return True
        cur_tid = k.GetCurrentThreadId()
        fg_tid = u.GetWindowThreadProcessId(fg, None)
        tgt_tid = u.GetWindowThreadProcessId(hwnd, None)
        u.AttachThreadInput(cur_tid, fg_tid, True)
        u.AttachThreadInput(cur_tid, tgt_tid, True)
        u.BringWindowToTop(hwnd)
        u.SetForegroundWindow(hwnd)
        u.SetActiveWindow(hwnd)
        u.AttachThreadInput(cur_tid, fg_tid, False)
        u.AttachThreadInput(cur_tid, tgt_tid, False)
        time.sleep(0.35)
        if u.GetForegroundWindow() != hwnd:
            u.keybd_event(0x12, 0, 0, 0)
            u.keybd_event(0x12, 0, 2, 0)
            time.sleep(0.08)
            u.SetForegroundWindow(hwnd)
            time.sleep(0.3)
    return u.GetForegroundWindow() == hwnd


def find_main_window(pid: int | None = None):
    ws = []
    for h, p, t in g.find_windows(pid=pid):
        if t.startswith("Synthesizer V Studio 2 Pro"):
            ws.append((h, p, t))
    return ws[0] if ws else None


def close_synthv(pid: int | None = None, timeout: float = 8.0) -> bool:
    """Gracefully close all SynthV main windows (WM_CLOSE). Returns True if closed."""
    if pid is None:
        procs = subprocess.run(["tasklist", "/FI", "IMAGENAME eq synthv-studio.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
        pids = []
        for line in procs.splitlines():
            parts = [p.strip('"') for p in line.split('","')]
            if len(parts) >= 2 and parts[0].lower() == "synthv-studio.exe":
                try:
                    pids.append(int(parts[1]))
                except Exception:
                    pass
    else:
        pids = [pid]
    for p in pids:
        mw = find_main_window(p)
        if mw:
            u.PostMessageW(mw[0], 0x0010, 0, 0)  # WM_CLOSE
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(0.4)
        alive = False
        for p in pids:
            if find_main_window(p):
                alive = True
        if not alive:
            return True
    return False


def launch_svp(svp_path: str | Path, wait_title: str | None = None, timeout: float = 25.0):
    svp_path = str(Path(svp_path).resolve())
    subprocess.Popen([EXE, svp_path], cwd=str(Path(EXE).parent))
    stem = Path(svp_path).stem
    title_sub = wait_title or stem
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(0.5)
        found = [x for x in g.find_windows() if x[2].startswith("Synthesizer V Studio 2 Pro") and title_sub in x[2]]
        if found:
            h = found[0][0]
            # wait for editor/voicebank load
            time.sleep(5.0)
            force_focus(h)
            return h
    raise TimeoutError(f"SynthV window for {stem} not found within {timeout}s")


def _clear_and_type(hwnd: int, x: int, y: int, text: str):
    g.click(x, y)
    time.sleep(0.2)
    g.click(x, y)
    time.sleep(0.12)
    g.click(x, y)
    time.sleep(0.2)
    g.key(["ctrl", "a"])
    time.sleep(0.12)
    for ch in text:
        u.SendMessageW(hwnd, 0x0102, ord(ch), 1)  # WM_CHAR
        time.sleep(0.008)
    time.sleep(0.2)


def _handle_overwrite_dialog(pid: int) -> bool:
    """If SynthV shows its custom '导出为文件' overwrite dialog, click 覆盖. Returns True if handled."""
    for h, p, t in g.find_windows(pid=pid):
        if t == "导出为文件":
            r = wt.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            # Dialog is 840x452. 覆盖 button center is at (686, 358) relative to the dialog rect.
            g.click(r.left + 686, r.top + 358)
            time.sleep(0.5)
            return True
    return False


def _ensure_render_panel(h: int, timeout: float = 15.0) -> tuple[int, int, int, int]:
    """Return the export button's UIA rectangle, opening the render panel via the menu if needed."""
    from uia_helper import uia_bounds

    rect = uia_bounds(h, "导出为文件")
    if rect is not None:
        return rect
    t0 = time.time()
    while time.time() - t0 < timeout:
        # make sure no menu/popup is left open, then File > Export > Export Audio (Render Panel)
        g.key(["esc"])
        time.sleep(0.25)
        g.click(44, 49)
        time.sleep(0.65)
        u.SetCursorPos(120, 458)
        time.sleep(0.4)
        u.mouse_event(0x0001, 1, 0, 0, 0)
        time.sleep(0.08)
        u.mouse_event(0x0001, -1, 0, 0, 0)
        time.sleep(0.55)
        g.click(600, 456)
        time.sleep(1.2)
        rect = uia_bounds(h, "导出为文件")
        if rect is not None:
            return rect
    raise RuntimeError("render panel did not open (导出为文件 button not found via UIA)")


def export_audio(pid: int, out_dir: str | Path, file_name: str, timeout: float = 90.0, overwrite: bool = True) -> Path:
    """Open the render panel, set output directory/name, export and wait for <name>_MixDown.wav."""
    from uia_helper import uia_bounds, uia_invoke

    h = find_main_window(pid)[0]
    if not force_focus(h, maximize=True):
        raise RuntimeError("cannot bring SynthV to foreground")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{file_name}_MixDown.wav"
    rect = _ensure_render_panel(h)
    # scroll the render panel to the top (cursor over the render panel, not arrangement/voice panel)
    cx = rect[0] + rect[2] // 2
    u.SetCursorPos(cx, 600)
    time.sleep(0.2)
    for _ in range(30):
        u.mouse_event(0x0800, 0, 0, 120 * 2, 0)
        time.sleep(0.02)
    time.sleep(0.5)
    rect = uia_bounds(h, "导出为文件") or rect
    # With the panel scrolled to the top the UIA rect is (2180, 732, 400, 56); derive field centers from it.
    bx, by, bw, bh = rect
    field_x = bx + bw // 2 - 80
    folder_y = by + bh // 2 - 375
    name_y = by + bh // 2 - 230
    _clear_and_type(h, field_x, folder_y, str(out_dir))
    g.key(["enter"])
    time.sleep(0.3)
    _clear_and_type(h, field_x, name_y, file_name)
    g.key(["enter"])
    time.sleep(0.4)
    old_mtime = target.stat().st_mtime if target.exists() else 0.0
    if target.exists() and not overwrite:
        raise FileExistsError(target)
    rect2 = uia_bounds(h, "导出为文件")
    if rect2 is None:
        raise RuntimeError("render panel closed unexpectedly before export")
    status = uia_invoke(h, "导出为文件")
    if status != "INVOKED":
        g.click(rect2[0] + rect2[2] // 2, rect2[1] + rect2[3] // 2)
    t0 = time.time()
    handled = False
    last_size = -1
    stable = 0
    while time.time() - t0 < timeout:
        time.sleep(0.4)
        if target.exists():
            if not handled and _handle_overwrite_dialog(pid):
                handled = True
                time.sleep(0.4)
            if target.stat().st_mtime > old_mtime:
                size = target.stat().st_size
                if size == last_size and size > 10000:
                    stable += 1
                    if stable >= 3:
                        return target
                else:
                    stable = 0
                last_size = size
        else:
            _handle_overwrite_dialog(pid)
    raise TimeoutError(f"SynthV export did not finish: {target}")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--svp", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--name", default=None)
    ap.add_argument("--keep-open", action="store_true")
    ap.add_argument("--no-close", action="store_true", help="do not close existing SynthV instances before launching")
    args = ap.parse_args()
    if not args.no_close:
        close_synthv()
    h = launch_svp(args.svp)
    mw = find_main_window()
    pid = mw[1]
    name = args.name or Path(args.svp).stem
    out = export_audio(pid, args.out_dir, name)
    print("exported", out)
    if not args.keep_open:
        close_synthv(pid)
