"""Compact neural prosody models (~2.2M parameters with the default v2 config).

UnitEncoder: syllable-level BiGRU over SynthV phone features -> context vectors.
DurationModel: UnitEncoder + scalar head -> log duration (seconds) per syllable.
FrameDecoder: dilated gated-conv frame model over duration-aligned unit context ->
              per-10ms F0 (relative semitones on a log-frequency/MIDI axis), voicing logit,
              loudness (dB), breathiness logit.
"""
from __future__ import annotations

import math

import torch
import torch.nn as nn
import torch.nn.functional as F

from ..text.phonemes import vocab_size

LANG_TO_ID = {"zh": 0, "en": 1}


def _clamp_long(x: torch.Tensor, lo: int, hi: int) -> torch.Tensor:
    return x.clamp(min=lo, max=hi).long()


class UnitEncoder(nn.Module):
    def __init__(self, vocab: int | None = None, phone_dim: int = 32, lang_dim: int = 8,
                 tone_dim: int = 8, pos_dim: int = 8, pause_dim: int = 4, hidden: int = 96,
                 num_layers: int = 2, dropout: float = 0.1):
        super().__init__()
        self.vocab = vocab or vocab_size()
        self.phone_dim = phone_dim
        self.lang_dim = lang_dim
        self.tone_dim = tone_dim
        self.pos_dim = pos_dim
        self.pause_dim = pause_dim
        self.hidden = hidden
        self.num_layers = num_layers
        self.dropout = dropout
        self.phone_emb = nn.Embedding(self.vocab, phone_dim, padding_idx=0)
        self.lang_emb = nn.Embedding(2, lang_dim)
        self.tone_emb = nn.Embedding(6, tone_dim)
        self.pos_emb = nn.Embedding(16, pos_dim)
        self.pause_emb = nn.Embedding(4, pause_dim)
        # mean phone emb + nucleus emb + lang + tone + word-pos emb + pause emb
        # + 6 scalars (pos_norm, len_norm, is_word_end, log_rate, is_first, is_last)
        in_dim = phone_dim * 2 + lang_dim + tone_dim + pos_dim + pause_dim + 6
        self.in_proj = nn.Sequential(nn.Linear(in_dim, hidden), nn.LayerNorm(hidden), nn.GELU())
        self.gru = nn.GRU(hidden, hidden, num_layers=num_layers, batch_first=True,
                          bidirectional=True, dropout=dropout if num_layers > 1 else 0.0)
        self.out_dim = hidden * 2

    def forward(self, b: dict) -> torch.Tensor:
        pids = b["unit_phone_ids"].clamp(0, self.vocab - 1)
        mask = b["unit_phone_mask"].float()
        emb = self.phone_emb(pids)  # [B,N,P,D]
        mean_emb = (emb * mask.unsqueeze(-1)).sum(2) / mask.sum(2, keepdim=True).clamp_min(1.0)
        nuc = self.phone_emb(b["unit_nucleus_id"].clamp(0, self.vocab - 1))
        lang = self.lang_emb(_clamp_long(b["lang_id"], 0, 1))
        tone = self.tone_emb(_clamp_long(b["unit_tone"], 0, 5))
        wpos = b["unit_word_pos"].float()
        wlen = b["unit_word_len"].float().clamp_min(1.0)
        pos = self.pos_emb(_clamp_long(b["unit_word_pos"], 0, 15))
        pos_norm = (wpos / wlen).clamp(0.0, 1.0).unsqueeze(-1)
        len_norm = (wlen / 8.0).clamp(0.0, 1.0).unsqueeze(-1)
        is_word_end = (wpos >= wlen - 1).float().unsqueeze(-1)
        pause = self.pause_emb(_clamp_long(b["unit_pause"], 0, 3))
        log_rate = b["log_rate"].view(-1, 1, 1).expand(-1, pids.shape[1], 1)
        B, N = pids.shape[:2]
        idx = torch.arange(N, device=pids.device).view(1, N).expand(B, -1).float()
        is_first = (idx == 0).float().unsqueeze(-1)
        # Real per-utterance length (batches are padded). The previous implementation used
        # N-1, which marked a padding slot as "last" on shorter utterances.
        lengths = b["unit_mask"].sum(1).long() if "unit_mask" in b else torch.full((B,), N, dtype=torch.long, device=pids.device)
        lengths = lengths.clamp(min=1, max=N)
        last_idx = (lengths - 1).to(pids.device).float().unsqueeze(1)
        is_last = (idx == last_idx).float().unsqueeze(-1)
        x = torch.cat([mean_emb, nuc, lang, tone, pos, pos_norm, len_norm, is_word_end, pause, log_rate, is_first, is_last], dim=-1)
        x = self.in_proj(x)
        # Pack the BiGRU so padding does not leak into forward/backward context states.
        packed = nn.utils.rnn.pack_padded_sequence(x, lengths.cpu(), batch_first=True, enforce_sorted=False)
        y_packed, _ = self.gru(packed)
        y, _ = nn.utils.rnn.pad_packed_sequence(y_packed, batch_first=True, total_length=N)
        return y


class DurationModel(nn.Module):
    def __init__(self, encoder: UnitEncoder | None = None, **enc_kwargs):
        super().__init__()
        self.encoder = encoder or UnitEncoder(**enc_kwargs)
        d = self.encoder.out_dim
        self.head = nn.Sequential(nn.Linear(d, 96), nn.GELU(), nn.Linear(96, 1))

    def forward(self, b: dict) -> torch.Tensor:
        h = self.encoder(b)
        return self.head(h).squeeze(-1)  # [B,N] log seconds


class GatedConvBlock(nn.Module):
    def __init__(self, channels: int, dilation: int, kernel_size: int = 3, dropout: float = 0.05):
        super().__init__()
        self.conv = nn.Conv1d(channels, channels * 2, kernel_size, padding=dilation * (kernel_size - 1) // 2, dilation=dilation)
        self.proj = nn.Conv1d(channels, channels, 1)
        self.norm = nn.LayerNorm(channels)
        self.drop = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, mask: torch.Tensor | None = None) -> torch.Tensor:
        # x: [B,C,T]
        y = self.conv(x)
        a, b = y.chunk(2, dim=1)
        y = a * torch.sigmoid(b)
        y = self.proj(y)
        y = self.drop(y)
        if mask is not None:
            y = y * mask.unsqueeze(1)
        return self.norm((x + y).transpose(1, 2)).transpose(1, 2)


class FrameDecoder(nn.Module):
    """Frame-level F0/loudness/breathiness decoder conditioned on duration-aligned unit states."""

    def __init__(self, unit_dim: int = 192, phone_dim: int = 32, lang_dim: int = 8, tone_dim: int = 8,
                 hidden: int = 96, dilations=(1, 2, 4, 8, 1), dropout: float = 0.05, vocab: int | None = None):
        super().__init__()
        self.vocab = vocab or vocab_size()
        self.unit_dim = unit_dim
        self.phone_dim = phone_dim
        self.lang_dim = lang_dim
        self.tone_dim = tone_dim
        self.hidden = hidden
        self.dilations = tuple(int(d) for d in dilations)
        self.dropout = dropout
        self.phone_emb = nn.Embedding(self.vocab, phone_dim, padding_idx=0)
        self.tone_emb = nn.Embedding(6, tone_dim)
        self.lang_emb = nn.Embedding(2, lang_dim)
        # unit hidden + phone + tone + lang + (unit_prog, phone_prog, is_vowel, is_voiced, log_rate)
        in_dim = unit_dim + phone_dim + tone_dim + lang_dim + 5
        self.in_proj = nn.Sequential(nn.Conv1d(in_dim, hidden, 1), nn.GELU())
        self.blocks = nn.ModuleList([GatedConvBlock(hidden, d, 3, dropout) for d in dilations])
        self.out = nn.Conv1d(hidden, 4, 1)
        # small init on output heads for stable early training
        nn.init.zeros_(self.out.bias)

    def forward(self, unit_hidden: torch.Tensor, b: dict) -> dict:
        # unit_hidden: [B,N,H]; frames: [B,T]
        fu = b["frame_unit"].clamp(min=0)
        B, T = fu.shape
        H = unit_hidden.shape[-1]
        idx = fu.unsqueeze(-1).expand(-1, -1, H)
        uh = torch.gather(unit_hidden, 1, idx).transpose(1, 2)  # [B,H,T]
        phone = self.phone_emb(b["frame_phone_id"].clamp(0, self.vocab - 1)).transpose(1, 2)
        unit_lang = torch.gather(b["lang_id"], 1, fu.clamp(max=b["lang_id"].shape[1] - 1))
        unit_tone = torch.gather(b["unit_tone"], 1, fu.clamp(max=b["unit_tone"].shape[1] - 1))
        lang = self.lang_emb(_clamp_long(unit_lang, 0, 1)).transpose(1, 2)
        tone = self.tone_emb(_clamp_long(unit_tone, 0, 5)).transpose(1, 2)
        scalars = torch.stack(
            [
                b["frame_unit_prog"].float(),
                b["frame_phone_prog"].float(),
                b["frame_is_vowel"].float(),
                b["frame_is_voiced_phone"].float(),
                b["log_rate"].view(-1, 1).expand(-1, T).float(),
            ],
            dim=1,
        )
        x = torch.cat([uh, phone, tone, lang, scalars], dim=1)
        fmask = b["frame_mask"].float()
        # Zero padded frame slots *before* the convolutions: otherwise activations from
        # padding at the end of a shorter utterance can leak into its last real frames.
        x = self.in_proj(x) * fmask.unsqueeze(1)
        for blk in self.blocks:
            x = blk(x, fmask)
        y = self.out(x) * fmask.unsqueeze(1)  # [B,4,T]
        return {
            "f0": y[:, 0, :],
            "voicing_logit": y[:, 1, :],
            "loud": y[:, 2, :],
            "breath_logit": y[:, 3, :],
        }


def count_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())
