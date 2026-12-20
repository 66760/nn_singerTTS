"""Launch the user-configured SynthV 1 / SynthV 2 executable with an .svp file."""
from __future__ import annotations

import base64
import ctypes
import json
import os
import subprocess
from pathlib import Path

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _validate_exe(exe_path: str | Path, label: str) -> Path:
    raw = str(exe_path or "").strip().strip('"')
    if not raw:
        raise ValueError(f"未设置 {label} 的可执行文件。")
    exe = Path(os.path.expandvars(raw)).expanduser()
    if not exe.is_file():
        raise FileNotFoundError(f"找不到 {label} 可执行文件：\n{exe}")
    if exe.suffix.lower() != ".exe":
        raise ValueError(f"{label} 需要是 .exe 文件：\n{exe}")
    return exe


def _validate_svp(svp_path: str | Path) -> Path:
    svp = Path(svp_path).expanduser().resolve()
    if not svp.is_file():
        raise FileNotFoundError(f"找不到要打开的工程文件：{svp}")
    return svp


def launch_synthv2(exe_path: str | Path, svp_path: str | Path) -> str:
    """Start the configured SynthV 2 executable with the generated SV2 project."""
    exe = _validate_exe(exe_path, "SynthV 2")
    svp = _validate_svp(svp_path)
    subprocess.Popen([str(exe), str(svp)], cwd=str(exe.parent), close_fds=True)
    return f"已启动 SynthV 2：{svp.name}"


# --- optional wrapper support for SV1 -------------------------------------------------
# Some installations launch SV1 through a wrapper .exe (for example SVKey) instead of the
# synthv-studio.exe directly.  If the configured SV1 .exe is such a wrapper, use its
# drop-in launch mode and locate the actual SV1 executable separately.  A normal
# configured synthv-studio.exe is launched directly with the project path.

def _desktop_dirs() -> list[Path]:
    dirs: list[Path] = []
    try:
        buf = ctypes.create_unicode_buffer(260)
        for csidl in (0x0010, 0x0019):
            if ctypes.windll.shell32.SHGetFolderPathW(0, csidl, 0, 0, buf) == 0 and buf.value:
                dirs.append(Path(buf.value))
    except Exception:
        pass
    user = os.environ.get("USERPROFILE") or str(Path.home())
    one = os.environ.get("OneDrive")
    for p in (
        Path(user) / "Desktop",
        Path(one) / "Desktop" if one else None,
        Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop",
    ):
        if p is not None:
            dirs.append(p)
    out: list[Path] = []
    seen: set[str] = set()
    for d in dirs:
        key = str(d).lower()
        if key not in seen and d.is_dir():
            seen.add(key)
            out.append(d)
    return out


def _find_sv1_shortcut() -> Path | None:
    candidates: list[Path] = []
    for d in _desktop_dirs():
        try:
            links = list(d.glob("*.lnk"))
        except OSError:
            continue
        for p in links:
            stem = p.stem.lower()
            if "synthesizer v studio" not in stem or "synthesizer v studio 2" in stem:
                continue
            candidates.append(p)
    candidates.sort(key=lambda p: (0 if "pro" in p.stem.lower() else 1, p.name.lower()))
    return candidates[0] if candidates else None


def _resolve_shortcut(path: Path) -> dict:
    escaped = str(path).replace("'", "''")
    script = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "$w=New-Object -ComObject WScript.Shell;"
        f"$s=$w.CreateShortcut('{escaped}');"
        "[pscustomobject]@{TargetPath=$s.TargetPath;Arguments=$s.Arguments;"
        "WorkingDirectory=$s.WorkingDirectory;IconLocation=$s.IconLocation}"
        "|ConvertTo-Json -Compress"
    )
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    try:
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            capture_output=True, timeout=12, creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return {}
    if r.returncode != 0:
        return {}
    try:
        data = json.loads(r.stdout.decode("utf-8", errors="replace").strip())
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _find_sv1_exe() -> Path | None:
    found: list[Path] = []
    shortcut = _find_sv1_shortcut()
    if shortcut:
        info = _resolve_shortcut(shortcut)
        icon = str(info.get("IconLocation") or "").split(",")[0].strip().strip('"')
        for h in (str(info.get("TargetPath") or ""), icon):
            p = Path(h)
            if p.is_file() and p.name.lower() == "synthv-studio.exe":
                found.append(p)
            elif p.is_file() and p.suffix.lower() == ".exe" and "svkey" not in p.name.lower():
                # Some shortcuts point at a different SV1 build/launcher; the icon or the
                # same folder's synthv-studio.exe is the safer choice.
                candidate = p.parent / "synthv-studio.exe"
                if candidate.is_file():
                    found.append(candidate)
    for roots in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                  os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        root = Path(roots)
        for name in ("Synthesizer V Studio Pro", "Synthesizer V Studio Basic"):
            exe = root / name / "synthv-studio.exe"
            if exe.is_file():
                found.append(exe)
        try:
            for d in root.glob("Synthesizer V Studio*"):
                if " 2 " in d.name or d.name.endswith(" 2") or "2 Pro" in d.name:
                    continue
                exe = d / "synthv-studio.exe"
                if exe.is_file():
                    found.append(exe)
        except OSError:
            pass
    for p in found:
        if p.is_file() and "synthesizer v studio 2" not in str(p).lower():
            return p
    return None


def launch_synthv1(exe_path: str | Path, svp_path: str | Path) -> str:
    """Start the configured SynthV 1 executable with the generated SV1 project."""
    exe = _validate_exe(exe_path, "SynthV 1")
    svp = _validate_svp(svp_path)
    if exe.name.lower() == "svkey.exe":
        actual = _find_sv1_exe()
        if actual is None:
            raise FileNotFoundError(
                "已选择 SVKey 启动器，但找不到本机 SynthV 1 的 synthv-studio.exe。\n"
                "请在设置中直接选择 SynthV 1 的可执行文件，或确认已安装 SV1。"
            )
        subprocess.Popen(
            [str(exe), "--easy", "-x", str(actual), str(svp)],
            cwd=str(exe.parent), close_fds=True,
        )
        return f"已通过 SVKey 启动器打开 SynthV 1：{svp.name}"
    subprocess.Popen([str(exe), str(svp)], cwd=str(exe.parent), close_fds=True)
    return f"已启动 SynthV 1：{svp.name}"
