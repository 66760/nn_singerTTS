"""Read/validate Synthesizer V Studio 2 .svp files (supports v203/v204 JSON layout)."""
from __future__ import annotations

import json
from pathlib import Path

from ..config import BLICKS_PER_QUARTER


def read_svp(path: str | Path) -> dict:
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def svp_summary(project: dict) -> dict:
    """Summarise notes and parameter curves from library note groups and inline tracks."""
    bpm = 120.0
    try:
        bpm = float(project.get("time", {}).get("tempo", [{"bpm": 120.0}])[0].get("bpm", 120.0))
    except Exception:
        pass
    bps = BLICKS_PER_QUARTER * bpm / 60.0

    def _summ_group(g: dict, label: str) -> dict:
        notes = g.get("notes", []) or []
        params = {}
        for k, v in (g.get("parameters") or {}).items():
            pts = v.get("points", []) or []
            if pts:
                vals = pts[1::2]
                params[k] = {"n_points": len(pts) // 2, "min": min(vals), "max": max(vals)}
        return {
            "label": label,
            "name": g.get("name"),
            "uuid": g.get("uuid"),
            "n_notes": len(notes),
            "notes_head": [
                {
                    "lyric": n.get("lyrics", ""),
                    "phonemes": n.get("phonemes", ""),
                    "onset_s": round(n.get("onset", 0) / bps, 3),
                    "duration_s": round(n.get("duration", 0) / bps, 3),
                    "pitch": n.get("pitch"),
                    "detune": n.get("detune", 0),
                }
                for n in notes[:8]
            ],
            "params": params,
        }

    groups = []
    for i, lib in enumerate(project.get("library", []) or []):
        groups.append(_summ_group(lib, f"library[{i}]"))
    for ti, tr in enumerate(project.get("tracks", []) or []):
        mg = tr.get("mainGroup") or {}
        if mg.get("notes"):
            groups.append(_summ_group(mg, f"tracks[{ti}].mainGroup"))
        for gi, g in enumerate(tr.get("groups", []) or []):
            if g.get("notes"):
                groups.append(_summ_group(g, f"tracks[{ti}].groups[{gi}]"))
    return {
        "version": project.get("version"),
        "bpm": bpm,
        "tracks": [t.get("name") for t in project.get("tracks", [])],
        "renderConfig": project.get("renderConfig"),
        "groups": groups,
    }
