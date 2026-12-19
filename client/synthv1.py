"""Launch the user's Synthesizer V Studio 1 (via its desktop shortcut) with a project.

SV1 projects use an older format than SV2, so the client writes an additional
``<name>_sv1.svp`` file.  On systems where SV1 is started through a desktop shortcut
that points at a launcher/wrapper, opening the SV1 executable directly can lose the
launcher's setup.  This module therefore locates that shortcut, resolves it, and uses
the same launcher with the project path.
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import subprocess
from pathlib import Path

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _desktop_dirs() -> list[Path]:
    dirs: list[Path] = []
    # Ask Windows for the real Desktop folders (handles OneDrive-redirected Desktop).
    try:
        buf = ctypes.create_unicode_buffer(260)
        for csidl in (0x0010, 0x0019):  # CSIDL_DESKTOPDIRECTORY, CSIDL_COMMON_DESKTOPDIRECTORY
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


def _find_shortcut() -> Path | None:
    candidates: list[tuple[int, Path]] = []
    for d in _desktop_dirs():
        try:
            links = list(d.glob("*.lnk"))
        except OSError:
            continue
        for p in links:
            stem = p.stem.lower()
            if "synthesizer v studio" not in stem or "synthesizer v studio 2" in stem:
                continue
            # Prefer the plain Pro/Basic shortcut over any extra copy.
            rank = 0 if stem in ("synthesizer v studio pro", "synthesizer v studio basic") else 1
            candidates.append((rank, p))
    if not candidates:
        return None
    candidates.sort(key=lambda x: (x[0], x[1].name.lower()))
    return candidates[0][1]


def _resolve_shortcut(path: Path) -> dict:
    """Return {TargetPath, Arguments, WorkingDirectory, IconLocation} for a .lnk."""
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


def _exe_from_icon(icon: str) -> Path | None:
    icon = (icon or "").strip()
    if not icon:
        return None
    # IconLocation is normally "C:\...\synthv-studio.exe,0".
    candidate = icon.split(",")[0].strip().strip('"')
    if candidate.lower().endswith(".exe"):
        p = Path(candidate)
        if p.is_file():
            return p
    return None


def _find_sv1_exe(hints: list[str] | None = None) -> Path | None:
    found: list[Path] = []
    for h in hints or []:
        if not h:
            continue
        p = Path(str(h).strip().strip('"'))
        if p.name.lower() == "synthv-studio.exe" and p.is_file():
            found.append(p)
        elif p.is_dir() and (p / "synthv-studio.exe").is_file():
            found.append(p / "synthv-studio.exe")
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
    return found[0] if found and found[0].is_file() else None


def open_in_synthv1(svp_path: str | Path) -> str:
    """Open ``svp_path`` (format version 134) in SynthV Studio 1. Returns a log message.

    The project is passed to the same launcher the user's desktop shortcut uses.
    If that launcher is SVKey, its documented drop-in mode (``--easy -x <sv1.exe>``)
    is used so the already configured SV1 opens the requested file.  Normal SV1
    installations simply run ``synthv-studio.exe <file>``.
    """
    svp = Path(svp_path).expanduser().resolve()
    if not svp.is_file():
        raise FileNotFoundError(f"找不到 SV1 工程文件：{svp}")

    shortcut = _find_shortcut()
    info = _resolve_shortcut(shortcut) if shortcut else {}
    target = Path(str(info.get("TargetPath") or ""))
    icon_exe = _exe_from_icon(str(info.get("IconLocation") or ""))
    sv1_exe = _find_sv1_exe([
        info.get("WorkingDirectory", ""),
        str(target) if str(target).lower().endswith("synthv-studio.exe") else "",
        str(icon_exe) if icon_exe else "",
    ])

    if target.is_file() and target.name.lower() == "svkey.exe" and sv1_exe:
        # Desktop launcher for SV1: use its wrapper mode so the project opens in the same
        # configured SynthV 1 environment the shortcut starts.
        subprocess.Popen(
            [str(target), "--easy", "-x", str(sv1_exe), str(svp)],
            cwd=str(target.parent), close_fds=True,
        )
        return f"已通过桌面快捷方式启动 SynthV 1：{svp.name}"

    if sv1_exe:
        subprocess.Popen([str(sv1_exe), str(svp)], cwd=str(sv1_exe.parent), close_fds=True)
        return f"已启动 SynthV 1：{svp.name}"

    if shortcut:
        # Last resort: open the shortcut itself.  The user can then pick the generated
        # SV1 file from SV1's File > Open menu.
        try:
            os.startfile(str(shortcut))  # type: ignore[attr-defined]
        except Exception as e:
            raise RuntimeError(f"无法启动 SynthV 1 快捷方式：{shortcut}\n{e}") from e
        return (f"已通过桌面快捷方式打开 SynthV 1；未找到 SV1 可执行文件，"
                f"请在 SV1 中手动打开：{svp}")

    raise FileNotFoundError(
        "未找到 Synthesizer V Studio 1 的桌面快捷方式或安装目录。\n"
        "请确认桌面上的 SV1 快捷方式可用，或重新安装 SynthV 1。"
    )
