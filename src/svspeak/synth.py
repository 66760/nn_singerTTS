"""Inference pipeline: text + speech rate -> durations, F0, breathiness, loudness -> .svp."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import torch

from .config import DEFAULT_CHECKPOINT, FRAME_PERIOD, PAUSE_SECONDS, WORK_DIR
from .curves import apply_curve_options
from .models.prosody import DurationModel, FrameDecoder, LANG_TO_ID
from .pitch import apply_pitch_transform, apply_rap_pitch_bias, normalize_pitch_transform
from .svp.builder import build_svp, build_svp_v1, save_svp
from .text import plan_text
from .text.phonemes import VOICED_PHONES, is_vowel, phone_to_id, vocab_size
from .text.types import Unit, Utterance

# breathiness mapping from acoustic proxy [0,1] to SynthV breathiness [-1,1]
BREATH_CENTER = 0.30
GLIDE_LOW = {"w", "y"}
CODA_PHONES = {"-i", "-n", "-r", "ng", "r"}
# v1.5.2: every exported note keeps the same MIDI base (C4), and pitchDelta carries the
# complete predicted F0 contour relative to C4.  This matches the SynthV piano-roll view of
# one C4 note per syllable and avoids per-syllable note-base resets at syllable boundaries.
NOTE_BASE_MIDI = 60
# Short flat hold around pause edges when exporting pitch/breath/loudness curves.
CURVE_HOLD_SECONDS = 0.08


def phone_weights(phones: list[str]) -> np.ndarray:
    ws = []
    for i, p in enumerate(phones):
        if is_vowel(p):
            ws.append(1.0)
        elif p in GLIDE_LOW:
            ws.append(0.35)
        elif p in CODA_PHONES:
            ws.append(0.55)
        else:
            ws.append(0.60)
    ws = np.asarray(ws, dtype=np.float64)
    return ws / max(1e-9, ws.sum())


def _model_device(device: str | None = None) -> torch.device:
    if device in (None, "auto"):
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(device)


def add_hold_anchors(segments: list[tuple[float, float, list[tuple[float, float]]]],
                     total_duration: float | None = None,
                     hold: float = CURVE_HOLD_SECONDS) -> list[tuple[float, float]]:
    """Extend each curve segment with held edge values (no zeroing at starts or pauses).

    segments = [(onset, end, [(t, value)])].  The first segment's start value is held from
    t=0 to the first note; the last segment's end value is held to total_duration.  At a
    pause between segments we hold the previous final value for a short while, hold the next
    initial value just before its onset, and let SynthV interpolate the remaining middle of
    the pause (never forcing a neutral 0 in the gap).  This keeps pitch/breath/loudness
    curves continuous and non-zero from the beginning/end of the timeline.
    """
    segs = []
    for start, end, frames in segments:
        if frames:
            segs.append((float(start), float(end), [(float(t), float(v)) for t, v in frames]))
    if not segs:
        return []
    segs.sort(key=lambda x: x[0])
    pts: list[tuple[float, float]] = []
    first_t, first_v = segs[0][2][0]
    if first_t > 0.0:
        # Hold the initial value all the way from the timeline start to the first note.
        pts.append((0.0, first_v))
    for idx, (start, end, frames) in enumerate(segs):
        pts.extend(frames)
        if idx + 1 < len(segs):
            next_start, _next_end, next_frames = segs[idx + 1]
            gap = next_start - end
            if gap > 0.002:
                h = min(float(hold), gap * 0.25)
                if h > 0.0:
                    pts.append((end + h, frames[-1][1]))
                    pts.append((next_start - h, next_frames[0][1]))
    if total_duration is not None and segs[-1][2]:
        last_t, last_v = segs[-1][2][-1]
        if float(total_duration) > last_t:
            pts.append((float(total_duration), last_v))
    pts.sort(key=lambda x: x[0])
    return pts


class ProsodyModel:
    def __init__(self, checkpoint: str | Path, device: str | None = "auto"):
        self.device = _model_device(device)
        ckpt = torch.load(checkpoint, map_location=self.device, weights_only=False)
        meta = ckpt["meta"]
        self.meta = meta
        self.f0_offsets = {k: float(v) for k, v in meta["f0_offsets"].items()}
        self.duration = DurationModel(**meta["encoder_cfg"]).to(self.device)
        self.duration.load_state_dict(ckpt["duration"])
        self.duration.eval()
        self.decoder = FrameDecoder(**meta["decoder_cfg"]).to(self.device)
        self.decoder.load_state_dict(ckpt["decoder"])
        self.decoder.eval()
        self.vocab = int(meta.get("vocab_size", vocab_size()))

    # ------------------------------------------------------------------ unit batch
    def _unit_batch(self, utt: Utterance, rate: float):
        N = len(utt.units)
        p2id = phone_to_id()
        unk = len(p2id) + 1
        maxP = max(len(u.phones) for u in utt.units)
        pids = torch.zeros(1, N, maxP, dtype=torch.long)
        pmask = torch.zeros(1, N, maxP, dtype=torch.bool)
        nuc = torch.zeros(1, N, dtype=torch.long)
        tone = torch.zeros(1, N, dtype=torch.long)
        wpos = torch.zeros(1, N, dtype=torch.long)
        wlen = torch.zeros(1, N, dtype=torch.long)
        pause = torch.zeros(1, N, dtype=torch.long)
        lang = torch.zeros(1, N, dtype=torch.long)
        for i, u in enumerate(utt.units):
            for j, ph in enumerate(u.phones):
                pids[0, i, j] = p2id.get(ph, unk)
                pmask[0, i, j] = True
            nucleus = next((ph for ph in u.phones if is_vowel(ph)), u.phones[0] if u.phones else "")
            nuc[0, i] = p2id.get(nucleus, unk)
            tone[0, i] = int(u.tone)
            wpos[0, i] = int(u.word_pos)
            wlen[0, i] = int(u.word_len)
            # The model was trained with BZNSYP prosody-break levels (#2/#3) in this
            # channel; at inference the frontend predicts phrase-internal levels in
            # Unit.prosody_level while Unit.pause_after still controls audible pauses.
            pause[0, i] = max(int(getattr(u, "prosody_level", 0) or 0), int(u.pause_after))
            lang[0, i] = LANG_TO_ID.get(u.lang, 0)
        b = {
            "unit_phone_ids": pids, "unit_phone_mask": pmask, "unit_nucleus_id": nuc, "unit_tone": tone,
            "unit_word_pos": wpos, "unit_word_len": wlen, "unit_pause": pause, "lang_id": lang,
            "unit_mask": torch.ones(1, N, dtype=torch.bool), "log_rate": torch.tensor([math.log(max(0.1, float(rate)))], dtype=torch.float32),
        }
        return {k: v.to(self.device) for k, v in b.items()}

    # ------------------------------------------------------------------ full prediction
    @torch.no_grad()
    def predict(self, utt: Utterance, rate: float = 1.0, leading_pause: float = 1.0, trailing_pause: float = 0.35,
                breath_gain: float = 1.25, breath_center: float = BREATH_CENTER, loudness_gain: float = 1.0,
                pitch_shift: float = 0.0, include_loudness: bool = False,
                min_dur: float = 0.075, max_dur: float = 1.1,
                flat_note_pitch: int | None = NOTE_BASE_MIDI) -> dict:
        """Predict notes and curves.

        Pitch is modelled on a log-frequency (MIDI) axis: F0_hz = 440 * 2 ** ((midi-69)/12).
        By default every exported note uses the same MIDI base C4 (60), and pitchDelta
        carries the *complete* predicted F0 contour relative to C4 in cents:
            pitchDelta = (f0_abs_midi - 60) * 100
        This gives the SynthV piano roll one continuous pitch curve on flat C4 notes
        (no per-syllable note-base resets at syllable boundaries).  The per-syllable predicted
        median is still reported in plan units as median_f0_midi / median_f0_hz.
        Pass flat_note_pitch=None to restore the old behavior (each note's rounded median
        MIDI value as its base, pitchDelta relative to that base).

        include_loudness defaults to False: SynthV already applies its own dynamics from the
        notes/voicebank, and stacking a second loudness curve on top made renders sound worse.
        """
        b_unit = self._unit_batch(utt, rate)
        log_dur = self.duration(b_unit)[0].cpu().numpy()
        durs = np.clip(np.exp(log_dur), min_dur, max_dur)
        # if the model failed to learn inverse-rate scaling at extreme rates, cap deviation
        N = len(utt.units)
        # timing
        t = float(leading_pause)
        onsets, ends = [], []
        for i, u in enumerate(utt.units):
            onsets.append(t)
            e = t + float(durs[i])
            ends.append(e)
            t = e + (PAUSE_SECONDS.get(int(u.pause_after), 0.0) / max(0.25, float(rate)))
        total_duration = ends[-1] + float(trailing_pause) if ends else 0.0

        # frame inputs
        p2id = phone_to_id()
        unk = len(p2id) + 1
        frame_unit, frame_phone, frame_vowel, frame_voiced, frame_uprog, frame_pprog = [], [], [], [], [], []
        for i, (u, d) in enumerate(zip(utt.units, durs)):
            n = max(1, int(round(d / FRAME_PERIOD)))
            ws = phone_weights(u.phones)
            bounds = np.concatenate([[0.0], np.cumsum(ws)])
            centers = (np.arange(n) + 0.5) / n
            slots = np.clip(np.searchsorted(bounds[1:], centers, side="left"), 0, max(0, len(u.phones) - 1))
            for k in range(n):
                ph = u.phones[int(slots[k])]
                frame_unit.append(i)
                frame_phone.append(p2id.get(ph, unk))
                frame_vowel.append(is_vowel(ph))
                frame_voiced.append(ph in VOICED_PHONES or is_vowel(ph))
                frame_uprog.append(float((k + 0.5) / n))
                lo, hi = bounds[int(slots[k])], bounds[int(slots[k]) + 1]
                frame_pprog.append(float(np.clip((centers[k] - lo) / max(1e-6, hi - lo), 0.0, 1.0)))
        T = len(frame_unit)
        b_frame = {
            "frame_unit": torch.tensor([frame_unit], dtype=torch.long, device=self.device),
            "frame_phone_id": torch.tensor([frame_phone], dtype=torch.long, device=self.device),
            "frame_is_vowel": torch.tensor([frame_vowel], dtype=torch.bool, device=self.device),
            "frame_is_voiced_phone": torch.tensor([frame_voiced], dtype=torch.bool, device=self.device),
            "frame_unit_prog": torch.tensor([frame_uprog], dtype=torch.float32, device=self.device),
            "frame_phone_prog": torch.tensor([frame_pprog], dtype=torch.float32, device=self.device),
            "frame_mask": torch.ones(1, T, dtype=torch.bool, device=self.device),
            "lang_id": b_unit["lang_id"], "unit_tone": b_unit["unit_tone"], "log_rate": b_unit["log_rate"],
        }
        uh = self.duration.encoder(b_unit)
        out = self.decoder(uh, b_frame)
        f0_rel = out["f0"][0].cpu().numpy()
        voicing_prob = torch.sigmoid(out["voicing_logit"][0]).cpu().numpy()
        loud = out["loud"][0].cpu().numpy()
        breath_proxy = torch.sigmoid(out["breath_logit"][0]).cpu().numpy()
        breath_param = np.clip((breath_proxy - breath_center) * breath_gain, -0.9, 0.9)
        loud = np.clip(loud * loudness_gain, -12.0, 6.0)

        # per-unit split and absolute F0
        unit_f0, unit_voicing, unit_loud, unit_breath, unit_frames = [], [], [], [], []
        cursor = 0
        for i, (u, d) in enumerate(zip(utt.units, durs)):
            n = max(1, int(round(d / FRAME_PERIOD)))
            sl = slice(cursor, cursor + n)
            offset = self.f0_offsets.get(u.lang, self.f0_offsets.get("zh", 59.3))
            f0_abs = offset + f0_rel[sl] + float(pitch_shift)
            unit_f0.append(f0_abs)
            unit_voicing.append(voicing_prob[sl])
            unit_loud.append(loud[sl])
            unit_breath.append(breath_param[sl])
            # frame times
            unit_frames.append(onsets[i] + (np.arange(n) + 0.5) * (d / n))
            cursor += n

        # notes + curves
        notes = []
        pitch_segments, loud_segments, breath_segments = [], [], []
        unit_info = []
        for i, (u, d) in enumerate(zip(utt.units, durs)):
            f0_abs = unit_f0[i]
            vprob = unit_voicing[i]
            voiced_sel = (vprob > 0.5) & np.array([True] * len(f0_abs))
            if voiced_sel.sum() < 2:
                voiced_sel = np.ones_like(vprob, dtype=bool)
            med = float(np.median(f0_abs[voiced_sel]))
            med_pitch = int(np.clip(round(med), 36, 88))
            if flat_note_pitch is None:
                pitch = med_pitch
            else:
                pitch = int(np.clip(int(flat_note_pitch), 36, 88))
            cen = (f0_abs - pitch) * 100.0
            times = unit_frames[i]
            p_note = [(float(times[k]), float(cen[k])) for k in range(len(times))]
            b_note, l_note = [], []
            for k in range(len(times)):
                if k % 2 == 0 or k == len(times) - 1:
                    b_note.append((float(times[k]), float(unit_breath[i][k])))
                    l_note.append((float(times[k]), float(unit_loud[i][k])))
            pitch_segments.append((float(onsets[i]), float(ends[i]), p_note))
            breath_segments.append((float(onsets[i]), float(ends[i]), b_note))
            loud_segments.append((float(onsets[i]), float(ends[i]), l_note))
            notes.append({"lyric": u.lyric or u.text, "phonemes": " ".join(u.phones), "onset": float(onsets[i]),
                          "duration": float(d), "pitch": pitch, "detune": 0, "lang": u.lang,
                          "pinyin": getattr(u, "pinyin", "")})
            unit_info.append({
                "text": u.text, "lang": u.lang, "onset": round(float(onsets[i]), 4), "duration": round(float(d), 4),
                "pause_after": int(u.pause_after), "pitch": pitch, "median_f0_midi": round(float(med), 2),
                "median_f0_hz": round(float(440.0 * 2 ** ((med - 69) / 12.0)), 1),
                "predicted_pitch": med_pitch,
                "phones": u.phones, "f0_start_cents": round(float(cen[0]), 1), "f0_end_cents": round(float(cen[-1]), 1),
                "loud_mean_db": round(float(unit_loud[i].mean()), 2), "breath_mean": round(float(unit_breath[i].mean()), 2),
                "pinyin": getattr(u, "pinyin", ""), "tone": int(u.tone), "tone_base": int(getattr(u, "tone_base", 0)),
                "prosody_level": int(max(int(getattr(u, "prosody_level", 0) or 0), int(u.pause_after))),
            })
        # Curves hold their edge values across starts and pauses; no forced neutral zeros.
        curves = {
            "pitchDelta": add_hold_anchors(pitch_segments, total_duration=total_duration),
            "breathiness": add_hold_anchors(breath_segments, total_duration=total_duration),
        }
        if include_loudness:
            # Experimental: SynthV's voicebank already derives dynamics, so this is opt-in.
            curves["loudness"] = add_hold_anchors(loud_segments, total_duration=total_duration)
        if notes:
            start0 = float(notes[0]["onset"])
            end0 = max(n["onset"] + n["duration"] for n in notes)
            curves["vibratoEnv"] = [(start0, 0.0), (end0, 0.0)]
        return {
            "duration": float(total_duration),
            "notes": notes,
            "curves": curves,
            "units": unit_info,
            "frame_curves": {
                "f0_abs_midi": np.concatenate(unit_f0) if unit_f0 else np.zeros(0),
                "voicing_prob": np.concatenate(unit_voicing) if unit_voicing else np.zeros(0),
                "loudness_db": np.concatenate(unit_loud) if unit_loud else np.zeros(0),
                "breathiness": np.concatenate(unit_breath) if unit_breath else np.zeros(0),
                "breath_raw": np.concatenate(unit_breath) if unit_breath else np.zeros(0),
                "frame_times": np.concatenate(unit_frames) if unit_frames else np.zeros(0),
            },
        }


def language_override_for(lang: str) -> str:
    return {"zh": "mandarin", "en": "english"}.get(lang, "")


def synth_to_svp(plan: dict, out_svp: str | Path, name: str | None = None, voice: dict | None = None,
                 language_override: str | None = None, project_name: str | None = None,
                 musical_type: str = "rap", curve_options: dict | None = None,
                 pitch_transform: dict | None = None, rap_pitch_bias_cents: float = 0.0,
                 format_version: str = "sv2", repair_note_gaps: bool = True,
                 compensate_phoneme_advance: bool = True) -> dict:
    """Write plan["notes"] + plan["curves"] to .svp.

    curve_options (optional): per-curve {"enabled": bool, "scale": float}; disabling a curve
    omits its points, scaling multiplies its values (see svspeak.curves).  Only curve values
    are scaled; note MIDI pitches are untouched.  None leaves the curves untouched.

    pitch_transform (optional): {"center", "scale", "shift"} full-pitch transform (see
    svspeak.pitch).  Scales the complete contour (MIDI base + pitchDelta) around a center,
    then transposes by semitones; this CAN change notes[].pitch/detune.  Applied before
    curve_options, so a curve-only pitchDelta scale still composes independently.

    rap_pitch_bias_cents (optional): Shian-AI-2 Rap-mode calibration, a constant cents bias
    added to in-note pitchDelta points after transforms (gap anchors stay 0).  Only used
    when musical_type == "rap"; opt-in (see svspeak.pitch.SHIAN_RAP_PITCH_BIAS_CENTS).

    voice=None (default) leaves the note group unbound so SynthV asks the user to choose an
    installed voicebank ("选择歌声…"); pass a dict (e.g. DEFAULT_VOICE) for explicit test
    rendering with Shian AI 2.

    format_version="sv2" (default) writes the SynthV Studio 2 project format (204).
    format_version="sv1" writes a Synthesizer V Studio 1 project (134) with the same
    notes/curves, using singing notes (SV1 has no rap note type) and no Rap-only +55c bias.

    repair_note_gaps (default True) snaps adjacent notes separated by less than 0.05 s
    (including tiny rounding gaps/overlaps) to exact contiguity for both SV1 and SV2
    output; set False to preserve the raw model note timing.

    compensate_phoneme_advance (default True, SV2 only): for Mandarin multi-phoneme
    syllables, move each note onset later by the estimated SynthV 2 Pro consonant lead
    and shorten its duration by the same amount, so the leading phoneme's audible start
    lands at the original syllable onset.  Originally contiguous notes are bridged back
    together by extending the preceding note to the next shifted onset (the last note
    keeps its raw end), so SV1/SV2 note timing stays visually continuous.  SV1 output
    keeps raw note timing and is unaffected.
    """
    out_svp = Path(out_svp)
    fmt = str(format_version).lower()
    if fmt in ("sv1", "v1", "1"):
        fmt = "sv1"
    elif fmt in ("sv2", "v2", "2"):
        fmt = "sv2"
    else:
        raise ValueError(f"unsupported format_version: {format_version!r}")
    pname = name or out_svp.stem
    utt_lang = plan.get("lang", "zh")
    override = language_override if language_override is not None else language_override_for(utt_lang)
    plan["musical_type"] = "singing" if fmt == "sv1" else musical_type
    if pitch_transform is not None:
        apply_pitch_transform(plan, **normalize_pitch_transform(pitch_transform))
    if curve_options is not None:
        plan["curves"] = apply_curve_options(plan.get("curves", {}), curve_options)
    if musical_type == "rap" and rap_pitch_bias_cents and fmt != "sv1":
        apply_rap_pitch_bias(plan, rap_pitch_bias_cents)
    if fmt == "sv1":
        project = build_svp_v1(plan["notes"], plan["curves"], name=project_name or pname,
                               language_override=override, voice=voice,
                               repair_note_gaps=repair_note_gaps)
    else:
        project = build_svp(
            plan["notes"], plan["curves"], name=project_name or pname, language_override=override,
            voice=voice, musical_type=musical_type, repair_note_gaps=repair_note_gaps,
            compensate_phoneme_advance=compensate_phoneme_advance,
        )
    save_svp(project, out_svp)
    return project


def speak(text: str, out_svp: str | Path, checkpoint: str | Path | None = None, rate: float = 1.0,
          device: str | None = "auto", musical_type: str = "rap",
          curve_options: dict | None = None, pitch_transform: dict | None = None,
          voice: dict | None = None, rap_pitch_bias_cents: float = 0.0, format_version: str = "sv2",
          repair_note_gaps: bool = True, compensate_phoneme_advance: bool = True, **kwargs) -> dict:
    """Convenience one-shot API: text + speech rate -> .svp file and plan dict.

    curve_options is forwarded to synth_to_svp (per-curve enable/scale controls);
    pitch_transform is forwarded to synth_to_svp (center scale + semitone shift of the full
    pitch contour); rap_pitch_bias_cents is the optional Shian Rap-mode pitch calibration;
    voice=None leaves the voicebank unassigned for the user to choose in SynthV.  **kwargs
    are forwarded to ProsodyModel.predict (breath_gain, breath_center, pitch_shift,
    include_loudness, flat_note_pitch).  flat_note_pitch defaults to C4 (60):
    all notes share MIDI 60 and pitchDelta holds the full F0 contour relative to C4.
    """
    checkpoint = checkpoint or DEFAULT_CHECKPOINT
    model = ProsodyModel(checkpoint, device=device)
    utt = plan_text(text)
    plan = model.predict(utt, rate=rate, **kwargs)
    plan["text"] = text
    plan["lang"] = utt.lang
    plan["rate"] = float(rate)
    out_svp = Path(out_svp)
    synth_to_svp(plan, out_svp, name=out_svp.stem, musical_type=musical_type, curve_options=curve_options,
                 pitch_transform=pitch_transform, voice=voice, rap_pitch_bias_cents=rap_pitch_bias_cents,
                 format_version=format_version, repair_note_gaps=repair_note_gaps,
                 compensate_phoneme_advance=compensate_phoneme_advance)
    # save a plan (without numpy frame arrays) for inspection
    plan_json = {k: v for k, v in plan.items() if k not in ("frame_curves", "curves")}
    plan_json["curve_points"] = {k: len(v) for k, v in plan["curves"].items()}
    out_svp.with_suffix(".plan.json").write_text(json.dumps(plan_json, ensure_ascii=False, indent=2), encoding="utf-8")
    return plan
