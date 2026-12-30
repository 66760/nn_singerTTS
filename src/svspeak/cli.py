"""Command line interface: svspeak say / inspect / plan."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import DEFAULT_CHECKPOINT, WORK_DIR
from .synth import ProsodyModel, speak
from .svp.reader import read_svp, svp_summary
from .text import plan_text


def cmd_plan(args):
    utt = plan_text(args.text)
    out = {
        "lang": utt.lang,
        "text": utt.text,
        "units": [
            {"text": u.text, "lang": u.lang, "tone": u.tone, "word_index": u.word_index, "word_pos": u.word_pos,
             "word_len": u.word_len, "pause_after": u.pause_after, "phones": u.phones,
             "pinyin": u.pinyin, "tone_base": u.tone_base, "prosody_level": u.prosody_level}
            for u in utt.units
        ],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_say(args):
    out_svp = Path(args.output)
    kwargs = {}
    if args.breath_gain is not None:
        kwargs["breath_gain"] = args.breath_gain
    if args.breath_center is not None:
        kwargs["breath_center"] = args.breath_center
    if args.loudness_gain is not None:
        kwargs["loudness_gain"] = args.loudness_gain
    if args.pitch_shift is not None:
        kwargs["pitch_shift"] = args.pitch_shift
    if args.write_loudness:
        kwargs["include_loudness"] = True
    plan = speak(args.text, out_svp, checkpoint=args.checkpoint, rate=args.rate, device=args.device,
                 musical_type=args.musical_type, rap_pitch_bias_cents=args.rap_pitch_bias_cents,
                 format_version="sv1" if args.sv1 else "sv2", repair_note_gaps=args.repair_note_gaps,
                 compensate_phoneme_advance=args.compensate_phoneme_advance, **kwargs)
    print(f"svp: {out_svp}")
    print(f"plan: {out_svp.with_suffix('.plan.json')}")
    print(f"lang: {plan['lang']}  units: {len(plan['notes'])}  duration: {plan['duration']:.2f}s  rate: {args.rate}")
    if args.render:
        tools_dir = Path(__file__).resolve().parents[2] / "tools"
        sys.path.insert(0, str(tools_dir))
        from synthv_automation import close_synthv, export_audio, find_main_window, launch_svp  # type: ignore

        mw = find_main_window()
        if mw and out_svp.stem in mw[2]:
            pid = mw[1]
        elif mw:
            raise SystemExit("SynthV already has another project open; close it first or render manually.")
        else:
            close_synthv()
            launch_svp(out_svp)
            pid = find_main_window()[1]
        wav = export_audio(pid, args.render_dir or str(out_svp.parent), out_svp.stem, timeout=args.render_timeout)
        print(f"wav: {wav}")


def cmd_inspect(args):
    summary = svp_summary(read_svp(args.svp))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="svspeak", description="Small neural prosody TTS -> Synthesizer V Studio 2 (.svp)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="show frontend syllables/phonemes only")
    p.add_argument("text")
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("say", help="text + speaking rate -> .svp")
    p.add_argument("text")
    p.add_argument("-o", "--output", required=True, help="output .svp path")
    p.add_argument("--rate", type=float, default=1.0, help="speaking rate (1.0 normal, 1.3 = 30%% faster, 0.8 = slower)")
    p.add_argument("--checkpoint", default=str(DEFAULT_CHECKPOINT))
    p.add_argument("--device", default="auto")
    p.add_argument("--breath-gain", type=float, default=None)
    p.add_argument("--breath-center", type=float, default=None)
    p.add_argument("--loudness-gain", type=float, default=None, help="loudness curve gain; only used with --write-loudness")
    p.add_argument("--pitch-shift", type=float, default=None)
    p.add_argument("--write-loudness", action="store_true",
                   help="experimental: also write a loudness curve; off by default because SynthV already applies dynamics")
    p.add_argument("--musical-type", choices=["rap", "singing"], default="rap",
                   help="rap (default; speech-like TTS, X-SAMPA phoneset, multilingual per-note overrides) or singing")
    p.add_argument("--rap-pitch-bias-cents", type=float, default=0.0,
                   help="optional Shian AI 2 Rap-mode pitch calibration: add this many cents to in-note "
                        "pitchDelta points (measured best value ~55; 0 = off; only applies in rap mode)")
    p.add_argument("--sv1", action="store_true",
                   help="write a Synthesizer V Studio 1 compatible project (format 134, singing notes)")
    p.add_argument("--no-repair-note-gaps", dest="repair_note_gaps", action="store_false",
                   help="keep raw note timing instead of snapping adjacent notes <0.05 s apart")
    p.add_argument("--no-compensate-phoneme-advance", dest="compensate_phoneme_advance",
                   action="store_false",
                   help="do not apply the SV2 Mandarin initial-phoneme advance timing compensation")
    p.add_argument("--render", action="store_true", help="also drive local SynthV to export a WAV (Windows GUI automation)")
    p.add_argument("--render-dir", default=None)
    p.add_argument("--render-timeout", type=float, default=90.0)
    p.set_defaults(func=cmd_say)

    p = sub.add_parser("inspect", help="print notes/curves summary of an .svp")
    p.add_argument("svp")
    p.set_defaults(func=cmd_inspect)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
