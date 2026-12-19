"""Call Windows UI Automation (via Windows PowerShell) to inspect/invoke SynthV controls."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

_PS = str(Path(__file__).resolve().parent / "uia.ps1")


def uia_call(hwnd: int, name: str, action: str = "bounds", timeout: float = 15.0) -> tuple[str, tuple[int, int, int, int] | None]:
    cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", _PS, "-Hwnd", str(int(hwnd)), "-Name", name, "-Action", action]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        out = (r.stdout or "").strip()
    except Exception as e:
        return "ERROR", None
    m = re.match(r"FOUND (-?\d+) (-?\d+) (-?\d+) (-?\d+) (True|False)", out)
    if m:
        return "FOUND", tuple(int(x) for x in m.groups()[:4])
    if out.startswith("INVOKED"):
        return "INVOKED", None
    if out.startswith("NOT_FOUND"):
        return "NOT_FOUND", None
    if out.startswith("NO_INVOKE"):
        return "NO_INVOKE", None
    return "ERROR:" + out[:120], None


def uia_bounds(hwnd: int, name: str):
    status, rect = uia_call(hwnd, name, "bounds")
    return rect if status == "FOUND" else None


def uia_invoke(hwnd: int, name: str) -> str:
    status, _ = uia_call(hwnd, name, "invoke")
    return status
