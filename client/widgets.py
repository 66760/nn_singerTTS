"""Reusable widgets: parameter row, waveform view, and F0 contour preview."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QWidget,
)

from . import theme

_NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_name(m: float) -> str:
    n = int(round(m))
    return f"{_NOTE_NAMES[n % 12]}{n // 12 - 1}"


class _QuietSlider(QSlider):
    def wheelEvent(self, event):  # do not let the outer scroll area steal wheel events
        event.ignore()


class _QuietSpin(QDoubleSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class ParamRow(QWidget):
    """Label + slider + numeric spin box, synchronized."""

    valueChanged = Signal(float)

    def __init__(self, title: str, minimum: float, maximum: float, step: float, decimals: int,
                 default: float, suffix: str = "", tip: str = "", parent=None):
        super().__init__(parent)
        self._min = float(minimum)
        self._max = float(maximum)
        self._step = float(step)
        self._decimals = int(decimals)
        self._default = float(default)
        self._steps = max(1, int(round((maximum - minimum) / step)))
        self.setToolTip(tip)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.title = QLabel(title)
        self.title.setMinimumWidth(62)
        self.title.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        self.slider = _QuietSlider(Qt.Horizontal)
        self.slider.setRange(0, self._steps)
        self.slider.setFocusPolicy(Qt.NoFocus)
        self.slider.setMinimumWidth(80)
        self.slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.spin = _QuietSpin()
        self.spin.setRange(minimum, maximum)
        self.spin.setSingleStep(step)
        self.spin.setDecimals(decimals)
        self.spin.setSuffix(suffix)
        self.spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.spin.setFixedWidth(74)
        lay.addWidget(self.title)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)
        self.slider.valueChanged.connect(self._on_slider)
        self.spin.valueChanged.connect(self._on_spin)
        self.setValue(default)

    def _from_slider(self, pos: int) -> float:
        return round(self._min + pos * self._step, self._decimals)

    def _on_slider(self, pos: int):
        val = self._from_slider(pos)
        if abs(val - self.spin.value()) > 1e-9:
            self.spin.blockSignals(True)
            self.spin.setValue(val)
            self.spin.blockSignals(False)
        self.valueChanged.emit(float(self.spin.value()))

    def _on_spin(self, val: float):
        pos = int(round((val - self._min) / self._step))
        pos = max(0, min(self._steps, pos))
        if self.slider.value() != pos:
            self.slider.blockSignals(True)
            self.slider.setValue(pos)
            self.slider.blockSignals(False)
        self.valueChanged.emit(float(val))

    def value(self) -> float:
        return float(self.spin.value())

    def setValue(self, val: float):
        val = max(self._min, min(self._max, float(val)))
        self.spin.blockSignals(True)
        self.slider.blockSignals(True)
        self.spin.setValue(val)
        pos = int(round((val - self._min) / self._step))
        self.slider.setValue(max(0, min(self._steps, pos)))
        self.spin.blockSignals(False)
        self.slider.blockSignals(False)

    def reset(self):
        self.setValue(self._default)
        self.valueChanged.emit(self.value())


class WaveformWidget(QWidget):
    """Compact symmetric waveform view for the rendered WAV."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._peaks: np.ndarray | None = None
        self._duration = 0.0
        self._sr = 0
        self._channels = 0
        self.setMinimumHeight(104)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def clear(self):
        self._peaks = None
        self._duration = 0.0
        self.update()

    def set_wav(self, path: str | Path) -> bool:
        try:
            import soundfile as sf
            data, sr = sf.read(str(path), dtype="float32", always_2d=True)
            if data.size == 0:
                raise ValueError("empty audio")
            self._channels = int(data.shape[1])
            self._sr = int(sr)
            self._duration = float(len(data) / sr)
            mono = data.mean(axis=1)
            n_target = 2200
            if len(mono) > n_target:
                idx = np.linspace(0, len(mono), n_target + 1).astype(int)
                peaks = np.array([np.max(np.abs(mono[idx[i]:max(idx[i] + 1, idx[i + 1])])) for i in range(n_target)], dtype=np.float32)
            else:
                peaks = np.abs(mono).astype(np.float32)
            mx = float(peaks.max()) if len(peaks) else 0.0
            if mx > 1e-7:
                peaks = peaks / mx
            self._peaks = peaks
            self.update()
            return True
        except Exception:
            self.clear()
            return False

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.fillPath(path, QColor("#0b141d"))
        p.setPen(QPen(QColor(theme.BORDER_SOFT), 1))
        p.drawPath(path)
        inner = r.adjusted(14, 10, -14, -10)
        if self._peaks is None or len(self._peaks) == 0:
            p.setPen(QColor(theme.FAINT))
            f = QFont(self.font())
            f.setPointSizeF(10.5)
            p.setFont(f)
            p.drawText(inner, Qt.AlignCenter, "渲染完成后在此查看说话波形")
            p.setPen(QPen(QColor(theme.BORDER_SOFT), 1))
            mid = inner.center().y()
            p.drawLine(QPointF(inner.left(), mid), QPointF(inner.right(), mid))
            p.end()
            return
        # guide lines
        mid = inner.center().y()
        half_h = inner.height() * 0.42
        for frac in (0.25, 0.75):
            y = inner.top() + inner.height() * frac
            pen = QPen(QColor(255, 255, 255, 10), 1)
            p.setPen(pen)
            p.drawLine(QPointF(inner.left(), y), QPointF(inner.right(), y))
        cols = max(60, int(inner.width()))
        peaks = self._peaks
        grad = QLinearGradient(inner.left(), 0, inner.right(), 0)
        grad.setColorAt(0.0, QColor("#3fcf9f"))
        grad.setColorAt(0.55, QColor("#59e3b8"))
        grad.setColorAt(1.0, QColor("#6cb6ff"))
        pen = QPen(QBrush(grad), 1.25)
        p.setPen(pen)
        step = len(peaks) / cols
        for x in range(cols):
            a = int(x * step)
            b = int((x + 1) * step)
            if b <= a:
                b = a + 1
            seg = peaks[a:min(b, len(peaks))]
            if len(seg) == 0:
                continue
            val = float(seg.max())
            dy = max(0.8, val * half_h)
            xx = inner.left() + x + 0.5
            p.drawLine(QPointF(xx, mid - dy), QPointF(xx, mid + dy))
        p.setPen(QPen(QColor(255, 255, 255, 24), 1))
        p.drawLine(QPointF(inner.left(), mid), QPointF(inner.right(), mid))
        # labels
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(QColor(theme.MUTED))
        meta = f"{self._duration:.2f} s  ·  {self._sr / 1000:.1f} kHz  ·  {'立体声' if self._channels >= 2 else '单声道'}"
        p.drawText(r.adjusted(12, 8, -12, -8), Qt.AlignTop | Qt.AlignRight, meta)
        p.end()


class ContourWidget(QWidget):
    """Simple F0 contour + note-band preview drawn from the generated plan."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._notes: list[dict] = []
        self._track: list[tuple[float, float]] = []
        self._pitch_curve: list[tuple[float, float]] = []
        self._duration = 0.0
        self.setMinimumHeight(104)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def clear(self):
        self._notes = []
        self._track = []
        self._pitch_curve = []
        self._duration = 0.0
        self.update()

    def set_plan(self, summary: dict):
        self._notes = list(summary.get("units", []))
        track = []
        for item in summary.get("track", []):
            try:
                track.append((float(item[0]), float(item[1])))
            except Exception:
                continue
        curve = []
        for item in summary.get("pitch_curve", []):
            try:
                curve.append((float(item[0]), float(item[1])))
            except Exception:
                continue
        self._track = track
        self._pitch_curve = curve
        self._duration = float(summary.get("duration", 0.0) or 0.0)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.fillPath(path, QColor("#0b141d"))
        p.setPen(QPen(QColor(theme.BORDER_SOFT), 1))
        p.drawPath(path)
        if not self._notes or self._duration <= 0.0:
            p.setPen(QColor(theme.FAINT))
            f = QFont(self.font())
            f.setPointSizeF(10.5)
            p.setFont(f)
            p.drawText(r, Qt.AlignCenter, "生成后在此预览说话音高曲线")
            p.end()
            return
        plot = r.adjusted(46, 12, -16, -24)
        midi_vals = [m for _, m in self._track if math.isfinite(m)]
        midi_vals += [m for _, m in self._pitch_curve if math.isfinite(m)]
        midi_vals += [float(n.get("pitch", 60)) for n in self._notes]
        ymin = math.floor(min(midi_vals) - 1.0)
        ymax = math.ceil(max(midi_vals) + 1.0)
        if ymax - ymin < 7:
            mid = (ymax + ymin) / 2.0
            ymin = math.floor(mid - 3.5)
            ymax = ymin + 7
        dur = max(self._duration, 0.1)

        def xmap(t: float) -> float:
            return plot.left() + (plot.width() * max(0.0, min(1.15, t / dur)))

        def ymap(m: float) -> float:
            return plot.bottom() - (m - ymin) / (ymax - ymin) * plot.height()

        small = QFont(self.font())
        small.setPointSizeF(8.0)
        p.setFont(small)
        fm = QFontMetrics(small)
        # horizontal grid every 2 semitones
        yv = int(math.ceil(ymin / 2.0) * 2)
        while yv <= ymax:
            y = ymap(yv)
            p.setPen(QPen(QColor(255, 255, 255, 14), 1, Qt.DotLine))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor(theme.FAINT))
            p.drawText(QRectF(r.left() + 4, y - 8, 38, 16), Qt.AlignRight | Qt.AlignVCenter, f"{midi_name(yv)} {yv}")
            yv += 2
        # time grid
        ticks = 4
        for i in range(ticks + 1):
            t = dur * i / ticks
            x = plot.left() + plot.width() * i / ticks
            p.setPen(QPen(QColor(255, 255, 255, 10), 1))
            p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            p.setPen(QColor(theme.FAINT))
            label = f"{t:.1f}s"
            tw = fm.horizontalAdvance(label)
            p.drawText(QPointF(min(x - tw / 2, plot.right() - tw), plot.bottom() + 15), label)
        # note bands
        for n in self._notes:
            try:
                x0 = xmap(float(n["onset"]))
                x1 = xmap(float(n["onset"]) + float(n["duration"]))
                y_c = ymap(float(n["pitch"]))
            except Exception:
                continue
            band = QRectF(x0, y_c - 7, max(2.0, x1 - x0), 14)
            p.setPen(QPen(QColor(69, 214, 164, 80), 1))
            p.setBrush(QColor(69, 214, 164, 22))
            p.drawRoundedRect(band, 4, 4)
            text = str(n.get("text", ""))
            if text and x1 - x0 >= 14:
                tw = fm.horizontalAdvance(text)
                if tw <= x1 - x0 + 10:
                    p.setPen(QColor(190, 216, 235, 210))
                    p.drawText(QRectF(x0, y_c - 23, x1 - x0 + 2, 14), Qt.AlignHCenter | Qt.AlignVCenter, text)
        # v1.5.3: draw the exported pitchDelta curve directly (includes held lead/tail and
        # pause bridges).  Fall back to the raw frame track for old summaries.
        if self._pitch_curve:
            pts = [QPointF(xmap(t), ymap(m)) for t, m in self._pitch_curve if math.isfinite(m) and t >= 0]
            if len(pts) >= 2:
                sp = QPainterPath(pts[0])
                for pt in pts[1:]:
                    sp.lineTo(pt)
                glow = QPen(QColor(69, 214, 164, 40), 5.2)
                glow.setCapStyle(Qt.RoundCap)
                glow.setJoinStyle(Qt.RoundJoin)
                line = QPen(QColor(theme.ACCENT), 2.0)
                line.setCapStyle(Qt.RoundCap)
                line.setJoinStyle(Qt.RoundJoin)
                p.setPen(glow)
                p.setBrush(Qt.NoBrush)
                p.drawPath(sp)
                p.setPen(line)
                p.drawPath(sp)
        elif self._track:
            times = [t for t, _ in self._track]
            diffs = sorted(times[i + 1] - times[i] for i in range(len(times) - 1) if times[i + 1] > times[i])
            base_dt = diffs[len(diffs) // 2] if diffs else 0.01
            gap = max(0.055, base_dt * 2.6)
            segments: list[list[QPointF]] = []
            cur: list[QPointF] = []
            prev_t = None
            for t, m in self._track:
                if not math.isfinite(m) or t < 0:
                    if cur:
                        segments.append(cur)
                        cur = []
                    prev_t = None
                    continue
                if prev_t is not None and t - prev_t > gap:
                    if cur:
                        segments.append(cur)
                    cur = []
                cur.append(QPointF(xmap(t), ymap(m)))
                prev_t = t
            if cur:
                segments.append(cur)
            glow = QPen(QColor(69, 214, 164, 40), 5.2)
            glow.setCapStyle(Qt.RoundCap)
            glow.setJoinStyle(Qt.RoundJoin)
            line = QPen(QColor(theme.ACCENT), 2.0)
            line.setCapStyle(Qt.RoundCap)
            line.setJoinStyle(Qt.RoundJoin)
            for seg in segments:
                if len(seg) < 2:
                    continue
                sp = QPainterPath(seg[0])
                for pt in seg[1:]:
                    sp.lineTo(pt)
                p.setPen(glow)
                p.setBrush(Qt.NoBrush)
                p.drawPath(sp)
                p.setPen(line)
                p.drawPath(sp)
        p.end()
