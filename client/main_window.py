"""Main window of the nn_singerTTS lightweight desktop client."""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPalette, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __version__, paths, theme
from .paths import APP_NAME, APP_TITLE, DEFAULT_OUT_DIR, MODEL_PATH, ROOT, sanitize_filename
from .settings_dialog import SynthVPathsDialog
from .sv_launcher import launch_synthv1, launch_synthv2
from .widgets import ContourWidget, ParamRow, WaveformWidget
from .worker import TaskThread

# svspeak is importable here because client.paths adds <client>/src to sys.path on import.
from svspeak.curves import normalize_curve_options
from svspeak.project import (
    TTS_PROJECT_SUFFIX,
    TTSProjectError,
    default_curve_options,
    load_tts_project,
    make_tts_project,
    project_name_from_path,
    save_tts_project,
    tts_project_path,
)

RATE_PRESETS = [("慢速 0.85×", 0.85), ("标准 1.00×", 1.0), ("较快 1.25×", 1.25)]


def _as_bool_setting(value, default: bool = False) -> bool:
    """QSettings may hand booleans back as strings ('true'/'false') on Windows.

    ``bool('false')`` is True, which previously turned a saved-unchecked curve back on at
    startup; parse explicit values instead.
    """
    if value is None:
        return bool(default)
    if isinstance(value, (bool, int)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off", ""):
        return False
    return bool(default)


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def _shorten(s: str, n: int = 24) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


class MainWindow(QMainWindow):
    def __init__(self, settings: QSettings | None = None):
        super().__init__()
        self.settings = settings or QSettings("nn_singerTTS", "svspeak_client")
        self._busy = False
        self._thread: TaskThread | None = None
        self._generated_for_task = False
        self._rendered_for_task = False
        self._task_error: str | None = None
        self._task_render = False
        self._current: dict | None = None
        self._svp_path: Path | None = None
        self._sv1_path: Path | None = None
        self._wav_path: Path | None = None
        # SynthV executable locations are user-configured and empty on first launch.
        self._synthv2_exe = ""
        self._synthv1_exe = ""

        self.setWindowTitle(APP_TITLE)
        icon_path = paths.ASSETS / "icon.png"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1320, 900)
        self.setMinimumSize(1040, 700)
        self.setAcceptDrops(False)

        self._build_ui()
        self._load_settings()
        self._refresh_actions()
        self._append_log("客户端已就绪。输入文本并调整语速后，点击“生成 .svp 工程”。")
        if not MODEL_PATH.exists():
            self._append_log(f"警告：未找到模型文件 {MODEL_PATH}")

        QShortcut(QKeySequence("Ctrl+Return"), self, activated=lambda: self._start(render=False))

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        central = QWidget()
        central.setObjectName("Root")
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header())

        scroll = QScrollArea()
        scroll.setObjectName("ScrollArea")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        self.content = content

        root = QVBoxLayout(content)
        root.setContentsMargins(20, 10, 20, 8)
        root.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)
        left_col = QVBoxLayout()
        left_col.setSpacing(12)
        right_col = QVBoxLayout()
        right_col.setSpacing(12)
        left_col.addWidget(self._build_input_card())
        left_col.addWidget(self._build_speech_card())
        left_col.addStretch(1)
        right_col.addWidget(self._build_output_card())
        right_col.addWidget(self._build_status_card())
        right_col.addStretch(1)
        top_row.addLayout(left_col, 6)
        top_row.addLayout(right_col, 4)
        root.addLayout(top_row)

        root.addWidget(self._build_result_card())
        footer = QLabel(
            f"nn_singerTTS Client v{__version__}  ·  127.0 万参数本地小模型  ·  .svp 可在 SynthV Studio 2 / 1 中打开并导出  ·  "
            "最终听感请在 SynthV 中确认"
        )
        footer.setObjectName("CardHint")
        footer.setAlignment(Qt.AlignHCenter)
        root.addWidget(footer)

    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("Header")
        lay = QHBoxLayout(header)
        lay.setContentsMargins(22, 9, 22, 9)
        lay.setSpacing(12)
        logo = QLabel()
        icon_path = paths.ASSETS / "icon.png"
        if icon_path.exists():
            logo.setPixmap(QPixmap(str(icon_path)).scaled(42, 42, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            logo.setText("♪")
            logo.setStyleSheet(f"font-size: 30px; color: {theme.ACCENT};")
        lay.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        t1 = QLabel("nn_singerTTS")
        t1.setObjectName("HeaderTitle")
        t2 = QLabel("虚拟歌姬说话语调教  ·  文字 + 语速 → 带音高曲线的 Synthesizer V 工程")
        t2.setObjectName("HeaderSubtitle")
        titles.addWidget(t1)
        titles.addWidget(t2)
        lay.addLayout(titles)
        lay.addStretch(1)
        self.btn_settings = QPushButton("设置")
        self.btn_settings.setObjectName("SecondarySmall")
        self.btn_settings.setCursor(Qt.PointingHandCursor)
        self.btn_settings.setMinimumHeight(30)
        self.btn_settings.setToolTip("设置 SynthV 2 / SynthV 1 的 .exe 位置")
        self.btn_settings.clicked.connect(self._open_settings)
        lay.addWidget(self.btn_settings)
        return header

    def _new_card(self) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(7)
        return card, lay

    def _build_input_card(self) -> QWidget:
        card, lay = self._new_card()
        row = QHBoxLayout()
        row.setSpacing(8)
        title = QLabel("输入文本")
        title.setObjectName("CardTitle")
        row.addWidget(title)
        row.addStretch(1)
        self.char_count = QLabel("0 字符")
        self.char_count.setObjectName("CharCount")
        row.addWidget(self.char_count)
        clear_btn = QPushButton("清空")
        clear_btn.setObjectName("LinkButton")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setToolTip("清空输入文本")
        clear_btn.clicked.connect(lambda: self.text_edit.clear())
        self.clear_btn = clear_btn
        row.addWidget(clear_btn)
        lay.addLayout(row)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setObjectName("TextInput")
        self.text_edit.setPlaceholderText("在这里输入要“说”的字")
        palette = self.text_edit.palette()
        palette.setColor(QPalette.PlaceholderText, QColor(theme.MUTED))
        self.text_edit.setPalette(palette)
        self.text_edit.setMinimumHeight(96)
        self.text_edit.setMaximumHeight(126)
        self.text_edit.setTabChangesFocus(True)
        self.text_edit.textChanged.connect(self._on_text_changed)
        lay.addWidget(self.text_edit)

        note = QLabel("支持中文 / 英文 / 中英混排")
        note.setObjectName("CardHint")
        note.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(note)
        return card

    def _build_speech_card(self) -> QWidget:
        card, lay = self._new_card()
        title = QLabel("语速与表达")
        title.setObjectName("CardTitle")
        lay.addWidget(title)

        rate_row = QHBoxLayout()
        rate_row.setSpacing(10)
        lab = QLabel("语速")
        lab.setStyleSheet(f"color: {theme.MUTED};")
        rate_row.addWidget(lab)
        self.rate_slider = QSlider(Qt.Horizontal)
        self.rate_slider.setRange(0, 20)  # 0.60 .. 1.60, step 0.05
        self.rate_slider.setFocusPolicy(Qt.NoFocus)
        self.rate_slider.setMinimumWidth(160)
        self.rate_slider.valueChanged.connect(self._on_rate_slider)
        rate_row.addWidget(self.rate_slider, 1)
        self.rate_spin = _QuietRateSpin()
        self.rate_spin.setRange(0.60, 1.60)
        self.rate_spin.setSingleStep(0.05)
        self.rate_spin.setDecimals(2)
        self.rate_spin.setSuffix("×")
        self.rate_spin.setFixedWidth(78)
        self.rate_spin.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.rate_spin.valueChanged.connect(self._on_rate_spin)
        rate_row.addWidget(self.rate_spin)
        lay.addLayout(rate_row)

        desc_row = QHBoxLayout()
        self.rate_desc = QLabel("标准语速")
        self.rate_desc.setObjectName("CardHint")
        desc_row.addWidget(self.rate_desc)
        desc_row.addStretch(1)
        self.rate_chips: list[tuple[QPushButton, float]] = []
        for label, val in RATE_PRESETS:
            b = QPushButton(label)
            b.setObjectName("Chip")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=val: self._set_rate(v))
            desc_row.addWidget(b)
            self.rate_chips.append((b, val))
        lay.addLayout(desc_row)

        line = QFrame()
        line.setObjectName("HLine")
        lay.addWidget(line)

        adv_head = QHBoxLayout()
        self.adv_toggle = QPushButton("高级参数 ▸")
        self.adv_toggle.setObjectName("LinkButton")
        self.adv_toggle.setCursor(Qt.PointingHandCursor)
        self.adv_toggle.setCheckable(True)
        self.adv_toggle.setToolTip("气声增益与气声中心滑杆；默认值已经过客观验证，通常无需调整")
        self.adv_toggle.toggled.connect(self._toggle_advanced)
        adv_head.addWidget(self.adv_toggle)
        adv_hint = QLabel("气声参数（整段音高、曲线开关与缩放见下方）")
        adv_hint.setObjectName("CardHint")
        adv_head.addWidget(adv_hint)
        adv_head.addStretch(1)
        self.adv_reset = QPushButton("恢复默认")
        self.adv_reset.setObjectName("LinkButton")
        self.adv_reset.setCursor(Qt.PointingHandCursor)
        self.adv_reset.clicked.connect(self._reset_advanced)
        self.adv_reset.setEnabled(False)
        adv_head.addWidget(self.adv_reset)
        lay.addLayout(adv_head)

        self.adv_panel = QWidget()
        grid = QHBoxLayout(self.adv_panel)
        grid.setContentsMargins(0, 2, 0, 0)
        grid.setSpacing(14)
        col1 = QVBoxLayout()
        col1.setSpacing(8)
        col2 = QVBoxLayout()
        col2.setSpacing(8)
        self.p_breath_gain = ParamRow("气声增益", 0.0, 2.0, 0.05, 2, 1.25, "×", "气声曲线相对强度；越大越“有气”")
        self.p_breath_center = ParamRow("气声中心", 0.0, 1.0, 0.02, 2, 0.30, "", "气声代理的中性阈值，通常保持 0.30")
        col1.addWidget(self.p_breath_gain)
        col2.addWidget(self.p_breath_center)
        grid.addLayout(col1, 1)
        grid.addLayout(col2, 1)
        self.chk_rap = QCheckBox("说唱模式（rap，推荐）")
        self.chk_rap.setChecked(True)
        self.chk_rap.setToolTip(
            "默认使用 SynthV 的 rap（说唱/说话）音符类型 + X-SAMPA 音素，实测比唱歌模式更接近说话。\n"
            "多语言混排会在同一音轨内按音符写入 languageOverride；取消勾选则生成 singing 音符。"
        )
        self.chk_rap_bias = QCheckBox("诗岸 Rap 音高补偿（+55 音分）")
        self.chk_rap_bias.setChecked(True)
        self.chk_rap_bias.setToolTip(
            "针对诗岸 AI 2（Shian AI 2）的中文 Rap 模式渲染校准：给整条 pitchDelta 曲线统一加 +55 音分\n"
            "（含起始/结束保持段与停顿桥接点，不再有强行归 0 的锚点）。本机正版 SynthV 2.3.1 实测两段中文：\n"
            "MAE 91.2→59.3 / 94.7→51.9 音分。如果使用其他声库，或关闭了说唱模式，请取消勾选。"
        )
        self.chk_rap.toggled.connect(self.chk_rap_bias.setEnabled)
        rap_row = QHBoxLayout()
        rap_row.addWidget(self.chk_rap)
        rap_row.addWidget(self.chk_rap_bias)
        rap_row.addStretch(1)
        lay.addLayout(rap_row)

        self.chk_repair_gaps = QCheckBox("自动修补音符间小空隙（< 0.05 s）")
        self.chk_repair_gaps.setChecked(True)
        self.chk_repair_gaps.setToolTip(
            "开启（默认）：相邻音符之间小于 0.05 秒的空隙或因毫秒取整产生的重叠会自动贴合成连续音符，"
            "避免 SynthV 里出现碎小空隙。\n"
            "关闭：保留模型输出的原始音符起止时间，不做任何自动修补；SV2 与 SV1 工程同时生效。"
        )
        repair_row = QHBoxLayout()
        repair_row.addWidget(self.chk_repair_gaps)
        repair_row.addStretch(1)
        lay.addLayout(repair_row)

        curve_head = QLabel("曲线导出（勾选启用；右侧 × 为数值缩放，1.00× = 模型原值）")
        curve_head.setObjectName("CardHint")
        curve_head.setToolTip("关闭曲线 = 不写任何控制点；缩放数值 = 只改变曲线值，不改变音符或时间位置")
        lay.addWidget(curve_head)

        curve_specs = [
            ("pitchDelta", "音高曲线 pitchDelta（仅曲线）", True,
             "不勾选：不写 pitchDelta 曲线（音符 MIDI 仍固定 C4=60）。\n"
             "缩放：只乘本曲线相对 C4 的 cents（写入时仍限制 ±1200），不改音符 MIDI 基准音高；要缩放/平移整段音高请用下方“整体音高”。"),
            ("breathiness", "气声 breathiness", True,
             "不勾选：不写 breathiness 曲线。\n"
             "缩放：气声值乘以系数（写入时仍限制 ±1）。"),
            ("loudness", "响度 loudness", False,
             "默认关闭：SynthV 声库本身会计算音量动态，叠加我们的响度曲线会重复。\n"
             "缩放：dB 偏差乘以系数（写入时仍限制 -48..+12 dB）。"),
            ("vibratoEnv", "颤音 vibratoEnv", True,
             "勾选：写入 vibratoEnv=0（仅首尾锚点），关闭 SynthV 自动颤音；取消勾选：不写该曲线，使用 SynthV 默认颤音。\n"
             "当前曲线全为 0，缩放数值对结果无影响。"),
        ]
        self.curve_controls: dict[str, dict] = {}
        curve_grid = QGridLayout()
        curve_grid.setHorizontalSpacing(10)
        curve_grid.setVerticalSpacing(5)
        for idx, (key, label, default_on, tip) in enumerate(curve_specs):
            chk = QCheckBox(label)
            chk.setChecked(bool(default_on))
            chk.setToolTip(tip)
            scale = QDoubleSpinBox()
            scale.setRange(0.0, 3.0)
            scale.setSingleStep(0.05)
            scale.setDecimals(2)
            scale.setValue(1.0)
            scale.setSuffix(" ×")
            scale.setFixedWidth(84)
            scale.setToolTip("曲线数值缩放（只改本条曲线的值，不改音符 MIDI 音高或时间位置）："
                             "0.00× = 压成为 0（仍写入控制点），1.00× = 模型原值，>1 放大。\n" + tip)
            scale.setEnabled(bool(default_on))
            chk.toggled.connect(scale.setEnabled)
            self.curve_controls[key] = {"check": chk, "scale": scale}
            cell = QWidget()
            row = QHBoxLayout(cell)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            row.addWidget(chk, 1)
            row.addWidget(scale, 0, Qt.AlignRight)
            curve_grid.addWidget(cell, idx // 2, idx % 2)
        lay.addLayout(curve_grid)
        self.chk_loudness = self.curve_controls["loudness"]["check"]

        pitch_head = QLabel("整体音高（改 MIDI 基准与曲线；先按中心缩放，再上下平移）")
        pitch_head.setObjectName("CardHint")
        pitch_head.setToolTip(
            "完整音高变换：对“音符 MIDI + detune + pitchDelta”的合成音高，先按中心（MIDI 音高，60=C4）"
            "做半音/对数轴缩放，再按半音上下平移。音符 MIDI 基准会变；同时也会写入 detune 补偿分数半音。"
            "上方“音高曲线 pitchDelta（仅曲线）”的缩放仍是独立控制。"
        )
        lay.addWidget(pitch_head)

        pitch_row = QHBoxLayout()
        pitch_row.setSpacing(6)
        center_lab = QLabel("中心")
        center_lab.setStyleSheet(f"color: {theme.MUTED};")
        pitch_row.addWidget(center_lab)
        self.pitch_center_spin = QDoubleSpinBox()
        self.pitch_center_spin.setRange(24.0, 96.0)
        self.pitch_center_spin.setSingleStep(0.5)
        self.pitch_center_spin.setDecimals(1)
        self.pitch_center_spin.setValue(60.0)
        self.pitch_center_spin.setSuffix(" MIDI")
        self.pitch_center_spin.setFixedWidth(98)
        self.pitch_center_spin.setToolTip("中心音高（MIDI 音符编号，60=C4，可小数）。从中心向外缩放整体音高。")
        pitch_row.addWidget(self.pitch_center_spin)
        self.pitch_center_name = QLabel("C4")
        self.pitch_center_name.setStyleSheet(f"color: {theme.ACCENT}; font-weight: 600;")
        self.pitch_center_name.setFixedWidth(34)
        self.pitch_center_spin.valueChanged.connect(
            lambda v: self.pitch_center_name.setText(_midi_name(int(round(float(v)))))
        )
        pitch_row.addWidget(self.pitch_center_name)

        scale_lab = QLabel("缩放")
        scale_lab.setStyleSheet(f"color: {theme.MUTED};")
        pitch_row.addWidget(scale_lab)
        self.pitch_scale_spin = QDoubleSpinBox()
        self.pitch_scale_spin.setRange(0.50, 2.00)
        self.pitch_scale_spin.setSingleStep(0.05)
        self.pitch_scale_spin.setDecimals(2)
        self.pitch_scale_spin.setValue(1.00)
        self.pitch_scale_spin.setSuffix(" ×")
        self.pitch_scale_spin.setFixedWidth(84)
        self.pitch_scale_spin.setToolTip(
            "从中心缩放整体音高（0.50–2.00×，1.00× 不变）：同时缩放音符 MIDI 基准（含 detune 分数半音）与 pitchDelta 曲线。"
            "例如中心 60、0.80×：离 60 越远的音按比例靠近中心；随后再应用右移平移。"
        )
        pitch_row.addWidget(self.pitch_scale_spin)

        shift_lab = QLabel("平移")
        shift_lab.setStyleSheet(f"color: {theme.MUTED};")
        pitch_row.addWidget(shift_lab)
        self.p_pitch_shift = QDoubleSpinBox()
        self.p_pitch_shift.setRange(-12.0, 12.0)
        self.p_pitch_shift.setSingleStep(0.5)
        self.p_pitch_shift.setDecimals(1)
        self.p_pitch_shift.setValue(0.0)
        self.p_pitch_shift.setSuffix(" 半音")
        self.p_pitch_shift.setFixedWidth(100)
        self.p_pitch_shift.setToolTip(
            "整体音高上下平移（-12..+12 半音，0 为不变）：在中心缩放之后相加，同时改变音符 MIDI 基准与相对曲线。"
        )
        pitch_row.addWidget(self.p_pitch_shift)
        pitch_row.addStretch(1)
        lay.addLayout(pitch_row)

        self.adv_panel.setVisible(False)
        lay.addWidget(self.adv_panel)
        return card

    def _build_output_card(self) -> QWidget:
        card, lay = self._new_card()
        row = QHBoxLayout()
        title = QLabel("输出与渲染")
        title.setObjectName("CardTitle")
        row.addWidget(title)
        row.addStretch(1)
        v1 = QLabel("声库在 SynthV 内自选")
        v1.setObjectName("CardHint")
        row.addWidget(v1)
        lay.addLayout(row)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        dir_lab = QLabel("文件夹")
        dir_lab.setObjectName("FieldLabel")
        dir_lab.setFixedWidth(46)
        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText(str(DEFAULT_OUT_DIR))
        self.dir_edit.setToolTip("输出文件夹（不存在会自动创建）")
        self.browse_btn = QPushButton("浏览…")
        self.browse_btn.setObjectName("SecondarySmall")
        self.browse_btn.clicked.connect(self._browse_dir)
        dir_row.addWidget(dir_lab)
        dir_row.addWidget(self.dir_edit, 1)
        dir_row.addWidget(self.browse_btn)
        lay.addLayout(dir_row)

        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        name_lab = QLabel("文件名")
        name_lab.setObjectName("FieldLabel")
        name_lab.setFixedWidth(46)
        self.name_edit = QLineEdit()
        self.name_edit.setText("未命名")
        self.name_edit.setPlaceholderText("未命名（可修改，不含扩展名）")
        self.name_edit.setToolTip("生成的 .svp / .plan.json / .ttsproj.json 共用的文件名，不需要写扩展名；默认“未命名”")
        self.name_edit.setClearButtonEnabled(True)
        name_row.addWidget(name_lab)
        name_row.addWidget(self.name_edit, 1)
        lay.addLayout(name_row)

        self.btn_generate = QPushButton("生成 .svp 工程")
        self.btn_generate.setObjectName("PrimaryButton")
        self.btn_generate.setCursor(Qt.PointingHandCursor)
        self.btn_generate.setMinimumHeight(42)
        self.btn_generate.setToolTip("生成 SV2 .svp（同时写出 SV1 兼容版）、计划 JSON 与 TTS 工程，不启动 SynthV（Ctrl+Enter）")
        self.btn_generate.clicked.connect(lambda: self._start(render=False))
        lay.addWidget(self.btn_generate)

        self.btn_open_sv = QPushButton("在 SynthV 2 中打开")
        self.btn_open_sv.setObjectName("SecondaryButton")
        self.btn_open_sv.setCursor(Qt.PointingHandCursor)
        self.btn_open_sv.setMinimumHeight(32)
        self.btn_open_sv.setToolTip(
            "用右上角“设置”中指定的 SynthV 2 .exe 打开已生成的 SV2 .svp；"
            "在 SynthV 里选择你已安装/想用的虚拟歌姬（本客户端不预设、不选择声库）。"
        )
        self.btn_open_sv.clicked.connect(self._open_in_synthv)
        lay.addWidget(self.btn_open_sv)

        self.btn_open_sv1 = QPushButton("在 SynthV 1 中打开")
        self.btn_open_sv1.setObjectName("SecondaryButton")
        self.btn_open_sv1.setCursor(Qt.PointingHandCursor)
        self.btn_open_sv1.setMinimumHeight(32)
        self.btn_open_sv1.setToolTip(
            "用右上角“设置”中指定的 SynthV 1 .exe 打开兼容版工程（<名字>_sv1.svp）。"
            "SV1 不支持 Rap 音符，此版本使用 singing 音符且不加诗岸 +55 音分补偿；SV2 工程不受影响。"
        )
        self.btn_open_sv1.clicked.connect(self._open_in_synthv1)
        lay.addWidget(self.btn_open_sv1)

        hint = QLabel(
            "Ctrl+Enter 生成 .svp（同时写出 SV1 兼容版）· 第一个音符从 1.0 s 开始\n"
            "曲线保持起始/终止值并在停顿处桥接，不再插入 0 锚点；工程不预设虚拟歌姬。"
        )
        hint.setObjectName("CardHint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        return card

    def _build_status_card(self) -> QWidget:
        card, lay = self._new_card()
        row = QHBoxLayout()
        title = QLabel("任务状态")
        title.setObjectName("CardTitle")
        row.addWidget(title)
        row.addStretch(1)
        self.status_pill = QLabel("就绪")
        self.status_pill.setObjectName("StatusPill")
        self.status_pill.setProperty("state", "idle")
        row.addWidget(self.status_pill)
        lay.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setObjectName("ProgressBar")
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        lay.addWidget(self.progress)
        self.status_line = QLabel("等待任务")
        self.status_line.setObjectName("CardHint")
        self.status_line.setWordWrap(True)
        lay.addWidget(self.status_line)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("LogView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(64)
        self.log_view.setMinimumHeight(52)
        self.log_view.setPlaceholderText("运行日志")
        self.log_view.document().setMaximumBlockCount(240)
        lay.addWidget(self.log_view)
        return card

    def _make_stat(self, title: str) -> tuple[QFrame, QLabel]:
        frame = QFrame()
        frame.setObjectName("SummaryStat")
        v = QVBoxLayout(frame)
        v.setContentsMargins(11, 5, 11, 5)
        v.setSpacing(0)
        cap = QLabel(title)
        cap.setObjectName("SummaryLabel")
        val = QLabel("—")
        val.setObjectName("SummaryValue")
        v.addWidget(cap)
        v.addWidget(val)
        return frame, val

    def _build_result_card(self) -> QWidget:
        card, lay = self._new_card()
        row = QHBoxLayout()
        title = QLabel("生成结果")
        title.setObjectName("CardTitle")
        row.addWidget(title)
        row.addStretch(1)
        self.result_hint = QLabel("生成后可查看预测曲线、波形与逐字时间表")
        self.result_hint.setObjectName("CardHint")
        row.addWidget(self.result_hint)
        lay.addLayout(row)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        stat_frames = [self._make_stat(t) for t in ("预计时长", "音符 / 音节", "语速", "输出")]
        self.stat_duration = stat_frames[0][1]
        self.stat_notes = stat_frames[1][1]
        self.stat_rate = stat_frames[2][1]
        self.stat_file = stat_frames[3][1]
        for frame, _val in stat_frames:
            stats.addWidget(frame, 1)
        lay.addLayout(stats)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("ResultTabs")
        self.contour = ContourWidget()
        self.waveform = WaveformWidget()
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(["文本", "音素", "语言", "起始 (s)", "时长 (s)", "停顿", "音高 (MIDI)", "平均 F0 (Hz)"])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.setShowGrid(False)
        self.tabs.addTab(self.contour, "音高曲线")
        self.tabs.addTab(self.waveform, "波形")
        self.tabs.addTab(self.table, "音节时间表")
        self.tabs.setMinimumHeight(148)
        self.tabs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay.addWidget(self.tabs)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.btn_reveal = QPushButton("定位 .svp 文件")
        self.btn_reveal.setObjectName("GhostButton")
        self.btn_reveal.setCursor(Qt.PointingHandCursor)
        self.btn_reveal.clicked.connect(self._reveal_svp)
        self.btn_open_project = QPushButton("打开 TTS 工程")
        self.btn_open_project.setObjectName("GhostButton")
        self.btn_open_project.setCursor(Qt.PointingHandCursor)
        self.btn_open_project.setToolTip(
            "打开同名 .ttsproj.json：恢复文本、语速、说唱模式、气声参数、整体音高变换以及每条曲线的开关与缩放，"
            "修改后重新生成即可反复调整。"
        )
        self.btn_open_project.clicked.connect(self._open_tts_project_dialog)
        self.btn_open_dir = QPushButton("打开输出文件夹")
        self.btn_open_dir.setObjectName("GhostButton")
        self.btn_open_dir.setCursor(Qt.PointingHandCursor)
        self.btn_open_dir.clicked.connect(self._open_output_dir)
        for b in (self.btn_reveal, self.btn_open_project):
            actions.addWidget(b)
        actions.addStretch(1)
        actions.addWidget(self.btn_open_dir)
        lay.addLayout(actions)
        return card

    # ------------------------------------------------------------------ helpers
    def _append_log(self, msg: str) -> None:
        if not msg:
            return
        self.log_view.appendPlainText(f"[{time.strftime('%H:%M:%S')}] {msg}")
        sb = self.log_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _set_status(self, text: str, state: str) -> None:
        self.status_pill.setText(text)
        self.status_pill.setProperty("state", state)
        _repolish(self.status_pill)

    def _set_stat(self, value_label: QLabel, text: str, tooltip: str | None = None) -> None:
        value_label.setText(text)
        value_label.setToolTip(tooltip or text)

    def _on_text_changed(self) -> None:
        text = self.text_edit.toPlainText()
        self.char_count.setText(f"{len(text)} 字符")

    # ---------------------------------------------------------------- rate / pitch / advanced
    def _on_rate_slider(self, pos: int) -> None:
        val = round(0.60 + pos * 0.05, 2)
        if abs(self.rate_spin.value() - val) > 1e-6:
            self.rate_spin.blockSignals(True)
            self.rate_spin.setValue(val)
            self.rate_spin.blockSignals(False)
        self._refresh_rate_ui()

    def _on_rate_spin(self, val: float) -> None:
        pos = int(round((val - 0.60) / 0.05))
        pos = max(0, min(20, pos))
        if self.rate_slider.value() != pos:
            self.rate_slider.blockSignals(True)
            self.rate_slider.setValue(pos)
            self.rate_slider.blockSignals(False)
        self._refresh_rate_ui()

    def _set_rate(self, val: float) -> None:
        if self._busy:
            return
        val = max(0.60, min(1.60, round(val / 0.05) * 0.05))
        self.rate_spin.setValue(val)
        self.rate_slider.setValue(int(round((val - 0.60) / 0.05)))

    def _refresh_rate_ui(self) -> None:
        v = self.rate_spin.value()
        if v < 0.92:
            desc = "偏慢 · 更清晰、停顿更从容"
        elif v <= 1.08:
            desc = "标准语速"
        elif v <= 1.22:
            desc = "略快 · 更紧凑"
        else:
            desc = "较快 · 适合长句"
        self.rate_desc.setText(f"{v:.2f}× · {desc}")
        for b, val in self.rate_chips:
            b.setProperty("selected", "true" if abs(val - v) < 1e-6 else "false")
            _repolish(b)

    def _toggle_advanced(self, checked: bool) -> None:
        self.adv_panel.setVisible(checked)
        self.adv_toggle.setText("高级参数 ▾" if checked else "高级参数 ▸")
        if not checked:
            self.content.adjustSize()

    def _reset_advanced(self) -> None:
        for w in (self.p_breath_gain, self.p_breath_center):
            w.reset()
        self.pitch_center_spin.setValue(60.0)
        self.pitch_scale_spin.setValue(1.00)
        self.p_pitch_shift.setValue(0.0)
        self._apply_curve_ui(default_curve_options())
        self.chk_rap.setChecked(True)
        self.chk_rap_bias.setChecked(True)
        self.chk_repair_gaps.setChecked(True)

    def _curve_values(self) -> dict:
        return {
            key: {
                "enabled": bool(ctrl["check"].isChecked()),
                "scale": round(float(ctrl["scale"].value()), 2),
            }
            for key, ctrl in self.curve_controls.items()
        }

    def _apply_curve_ui(self, options: dict) -> None:
        defaults = default_curve_options()
        normalized = normalize_curve_options(options)
        for key, ctrl in self.curve_controls.items():
            cfg = normalized.get(key) or defaults.get(key) or {"enabled": True, "scale": 1.0}
            enabled = bool(cfg.get("enabled", True))
            ctrl["check"].setChecked(enabled)
            ctrl["scale"].setValue(max(0.0, min(3.0, float(cfg.get("scale", 1.0)))))
            ctrl["scale"].setEnabled(enabled)

    def _advanced_values(self) -> dict:
        curves = self._curve_values()
        return {
            "breath_gain": self.p_breath_gain.value(),
            "breath_center": self.p_breath_center.value(),
            "pitch_transform": {
                "center": float(self.pitch_center_spin.value()),
                "scale": float(self.pitch_scale_spin.value()),
                "shift": float(self.p_pitch_shift.value()),
            },
            "include_loudness": bool(curves["loudness"]["enabled"]),
            "musical_type": "rap" if self.chk_rap.isChecked() else "singing",
            "rap_pitch_bias_cents": 55.0 if self.chk_rap_bias.isChecked() else 0.0,
            "repair_note_gaps": bool(self.chk_repair_gaps.isChecked()),
            "curve_options": curves,
        }

    def _browse_dir(self) -> None:
        cur = self.dir_edit.text().strip() or str(DEFAULT_OUT_DIR)
        path = QFileDialog.getExistingDirectory(self, "选择输出文件夹", cur)
        if path:
            self.dir_edit.setText(str(Path(path)))

    # ------------------------------------------------------------------ settings
    def _load_settings(self) -> None:
        s = self.settings
        geom = s.value("geometry")
        if geom is not None:
            try:
                self.restoreGeometry(geom)
            except Exception:
                pass
        self.dir_edit.setText(str(s.value("output_dir", str(DEFAULT_OUT_DIR)) or DEFAULT_OUT_DIR))
        # SynthV paths are deliberately empty until the user picks them via the top-right 设置 button.
        self._synthv2_exe = str(s.value("synthv2_exe", "") or "").strip()
        self._synthv1_exe = str(s.value("synthv1_exe", "") or "").strip()
        # 文件名始终默认“未命名”；旧版注册表里可能残留 “《春》” 等 last_name，不再恢复。
        self.name_edit.setText("未命名")
        try:
            rate = float(s.value("rate", 1.0))
        except Exception:
            rate = 1.0
        self._set_rate(max(0.60, min(1.60, rate)))
        try:
            self.p_breath_gain.setValue(float(s.value("adv_breath_gain", 1.25)))
            self.p_breath_center.setValue(float(s.value("adv_breath_center", 0.30)))
            self.pitch_center_spin.setValue(float(s.value("pitch_center", 60.0)))
            self.pitch_scale_spin.setValue(float(s.value("pitch_scale", 1.0)))
            self.p_pitch_shift.setValue(float(s.value("pitch_shift", s.value("adv_pitch_shift", 0.0))))
            self.chk_rap.setChecked(_as_bool_setting(s.value("adv_rap", True), True))
            self.chk_rap_bias.setChecked(_as_bool_setting(s.value("adv_rap_bias", True), True))
            self.chk_rap_bias.setEnabled(self.chk_rap.isChecked())
            self.chk_repair_gaps.setChecked(_as_bool_setting(s.value("adv_repair_gaps", True), True))
            defaults = default_curve_options()
            for key, ctrl in self.curve_controls.items():
                default = defaults[key]
                if key == "loudness":
                    # migrate old adv_include_loudness setting when the new key is absent
                    fallback = _as_bool_setting(s.value("adv_include_loudness", default["enabled"]),
                                               bool(default["enabled"]))
                else:
                    fallback = bool(default["enabled"])
                enabled = _as_bool_setting(s.value(f"curve_{key}_enabled", fallback), fallback)
                try:
                    scale = float(s.value(f"curve_{key}_scale", default["scale"]))
                except Exception:
                    scale = float(default["scale"])
                ctrl["check"].setChecked(enabled)
                ctrl["scale"].setValue(max(0.0, min(3.0, scale)))
                ctrl["scale"].setEnabled(enabled)
        except Exception:
            pass
        self._refresh_rate_ui()
        self.adv_toggle.blockSignals(True)
        self.adv_toggle.setChecked(False)
        self.adv_toggle.blockSignals(False)
        self.adv_panel.setVisible(False)

    def _save_settings(self) -> None:
        s = self.settings
        s.setValue("geometry", self.saveGeometry())
        s.setValue("output_dir", self.dir_edit.text().strip() or str(DEFAULT_OUT_DIR))
        s.setValue("synthv2_exe", self._synthv2_exe)
        s.setValue("synthv1_exe", self._synthv1_exe)
        s.setValue("rate", self.rate_spin.value())
        s.setValue("adv_breath_gain", self.p_breath_gain.value())
        s.setValue("adv_breath_center", self.p_breath_center.value())
        s.setValue("pitch_center", self.pitch_center_spin.value())
        s.setValue("pitch_scale", self.pitch_scale_spin.value())
        s.setValue("pitch_shift", self.p_pitch_shift.value())
        s.setValue("adv_pitch_shift", self.p_pitch_shift.value())
        s.setValue("adv_include_loudness", bool(self.chk_loudness.isChecked()))
        s.setValue("adv_rap", bool(self.chk_rap.isChecked()))
        s.setValue("adv_rap_bias", bool(self.chk_rap_bias.isChecked()))
        s.setValue("adv_repair_gaps", bool(self.chk_repair_gaps.isChecked()))
        for key, ctrl in self.curve_controls.items():
            s.setValue(f"curve_{key}_enabled", bool(ctrl["check"].isChecked()))
            s.setValue(f"curve_{key}_scale", round(float(ctrl["scale"].value()), 2))
        s.sync()

    def _open_settings(self) -> None:
        dlg = SynthVPathsDialog(self, self._synthv2_exe, self._synthv1_exe)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._synthv2_exe, self._synthv1_exe = dlg.synthv_paths()
            self._save_settings()
            self._append_log("已保存 SynthV 可执行文件位置")

    # ------------------------------------------------------------------ action state
    def _input_widgets(self) -> list[QWidget]:
        widgets: list[QWidget] = [
            self.text_edit, self.clear_btn, self.rate_slider, self.rate_spin, self.adv_toggle, self.adv_reset,
            self.dir_edit, self.browse_btn, self.name_edit, self.chk_rap, self.chk_rap_bias,
            self.chk_repair_gaps, self.p_breath_gain, self.p_breath_center,
            self.pitch_center_spin, self.pitch_scale_spin, self.p_pitch_shift,
        ]
        for ctrl in self.curve_controls.values():
            widgets += [ctrl["check"], ctrl["scale"]]
        widgets += [b for b, _ in self.rate_chips]
        return widgets

    def _set_inputs_enabled(self, enabled: bool) -> None:
        for w in self._input_widgets():
            w.setEnabled(enabled)
        if enabled:
            self.adv_reset.setEnabled(self.adv_toggle.isChecked())

    def _refresh_actions(self) -> None:
        has_svp = bool(self._svp_path and self._svp_path.exists())
        has_sv1 = bool(self._sv1_path and self._sv1_path.exists())
        self.btn_generate.setEnabled(not self._busy)
        self.btn_open_sv.setEnabled(not self._busy and has_svp)
        self.btn_open_sv1.setEnabled(not self._busy and has_sv1)
        self.btn_reveal.setEnabled(not self._busy and has_svp)
        self.btn_open_project.setEnabled(not self._busy)
        self.btn_open_dir.setEnabled(not self._busy)

    # ------------------------------------------------------------------ task start
    def _start(self, render: bool) -> None:
        if self._busy:
            return
        text = self.text_edit.toPlainText().strip()
        if not text:
            self._append_log("请输入要转换的文本。")
            QMessageBox.information(self, "缺少文本", "请先在文本框输入要“说”的字。")
            self.text_edit.setFocus()
            return
        if not MODEL_PATH.exists():
            QMessageBox.critical(self, "模型缺失", f"找不到模型文件：\n{MODEL_PATH}\n请重新解压/复制客户端。")
            return
        out_dir = Path(self.dir_edit.text().strip() or str(DEFAULT_OUT_DIR)).expanduser()
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            QMessageBox.warning(self, "输出文件夹不可用", f"无法创建输出文件夹：\n{out_dir}\n\n{e}")
            return
        raw_name = self.name_edit.text().strip()
        if raw_name:
            name = sanitize_filename(raw_name)
        else:
            name = "未命名"
        if name != raw_name and raw_name:
            self.name_edit.setText(name)
        checkpoint = MODEL_PATH
        advanced = self._advanced_values()
        rate = float(self.rate_spin.value())

        # Persist the editable TTS project (inputs/settings only) alongside the generated files.
        project_path = tts_project_path(out_dir, name)
        try:
            project_doc = make_tts_project(
                text=text, rate=rate, name=name, musical_type=advanced["musical_type"],
                breath_gain=advanced["breath_gain"], breath_center=advanced["breath_center"],
                pitch_center=advanced["pitch_transform"]["center"],
                pitch_scale=advanced["pitch_transform"]["scale"],
                pitch_shift=advanced["pitch_transform"]["shift"],
                rap_pitch_bias_cents=advanced["rap_pitch_bias_cents"],
                repair_note_gaps=advanced["repair_note_gaps"],
                curve_options=advanced["curve_options"], app_version=__version__,
            )
            save_tts_project(project_path, project_doc)
            project_msg = f"TTS 工程已保存：{project_path.name}（可点“打开 TTS 工程”载入后反复修改）"
        except Exception as e:  # noqa: BLE001 - project save must never block synthesis
            project_msg = f"提示：TTS 工程文件保存失败：{e}"

        # Make sure the controls reflect the effective values.
        self._busy = True
        self._task_render = bool(render)
        self._task_error = None
        self._generated_for_task = False
        self._rendered_for_task = False
        self._current = None
        self._svp_path = None
        self._sv1_path = None
        self._wav_path = None
        self._clear_result_views()
        self._set_inputs_enabled(False)
        self._set_status("运行中", "busy")
        self.progress.setValue(0)
        self.status_line.setText("正在准备任务…")
        self._append_log("开始生成 .svp：" + name)
        self._append_log(project_msg)
        self._refresh_actions()

        t = TaskThread(text, rate, advanced, str(out_dir), name, render, checkpoint=checkpoint, timeout=100.0, parent=self)
        t.log.connect(self._append_log)
        t.progress.connect(self._on_progress)
        t.generated.connect(self._on_generated)
        t.rendered.connect(self._on_rendered)
        t.failed.connect(self._on_failed)
        t.finished.connect(self._on_thread_finished)
        self._thread = t
        t.start()

    def _clear_result_views(self) -> None:
        self.contour.clear()
        self.waveform.clear()
        self.table.setRowCount(0)
        for lab in (self.stat_duration, self.stat_notes, self.stat_rate, self.stat_file):
            lab.setText("—")
        self.tabs.setCurrentIndex(0)
        self.result_hint.setText("生成后可查看预测曲线、波形与逐字时间表")

    def _on_progress(self, value: int, text: str) -> None:
        self.progress.setValue(int(value))
        if text:
            self.status_line.setText(text)

    # ------------------------------------------------------------------ worker signals
    def _on_generated(self, summary: dict) -> None:
        self._generated_for_task = True
        self._current = summary
        self._svp_path = Path(summary["svp_path"])
        raw_sv1 = summary.get("sv1_path") or ""
        self._sv1_path = Path(raw_sv1) if raw_sv1 and Path(raw_sv1).is_file() else None
        self._wav_path = None
        self._set_stat(self.stat_duration, f"{summary['duration']:.2f} s")
        self._set_stat(self.stat_notes, f"{summary['n_notes']} 个")
        self._set_stat(self.stat_rate, f"{summary['rate']:.2f}×")
        files = str(self._svp_path)
        if self._sv1_path is not None:
            files += "\n" + str(self._sv1_path)
        self._set_stat(self.stat_file, "SV2+SV1" if self._sv1_path else "SVP", files)
        self.contour.set_plan(summary)
        self.waveform.clear()
        self._fill_table(summary.get("units", []))
        self.tabs.setCurrentIndex(0)
        hint = f"{summary['name']}.svp 已生成"
        if self._sv1_path is not None:
            hint += f"（含 {self._sv1_path.name}）"
        if self._task_render:
            hint += " · 等待渲染"
        self.result_hint.setText(hint)
        self._refresh_actions()

    def _on_rendered(self, wav_path: str) -> None:
        self._rendered_for_task = True
        p = Path(wav_path)
        if not p.exists():
            self._append_log(f"渲染完成但找不到 WAV：{p}")
            return
        self._wav_path = p
        ok = self.waveform.set_wav(p)
        self.tabs.setCurrentIndex(1)
        self._set_stat(self.stat_file, "SVP + WAV", f"{self._svp_path}\n{p}")
        self.result_hint.setText(f"已渲染：{p.name}（{p.stat().st_size / 1024:.0f} KB）" + ("" if ok else " · 波形读取失败"))
        self._refresh_actions()

    def _on_failed(self, msg: str) -> None:
        if self._generated_for_task and self._task_render and "没有绑定虚拟歌姬" in msg:
            # Expected state: the client intentionally leaves the voicebank unassigned.  The
            # .svp was generated; skip WAV rendering and guide the user to pick a bank in SynthV.
            self._task_error = None
            self._append_log("已生成 .svp；本客户端不预设虚拟歌姬，无法自动渲染 WAV。请点“在 SynthV 2 中打开”选择你的歌声后导出。")
            self._set_status("已生成", "ok")
            self._refresh_actions()
            QTimer.singleShot(0, lambda: QMessageBox.information(
                self, "请选择虚拟歌姬",
                "已生成 .svp，但本客户端不预设、不选择虚拟歌姬，SynthV 无法直接自动渲染 WAV。\n\n"
                "请点“在 SynthV 2 中打开”，在 SynthV 里选择你已安装的歌声，播放/导出 WAV。"
            ))
            return
        self._task_error = msg
        if self._generated_for_task and self._task_render:
            self._append_log("渲染 WAV 失败：" + msg)
            self._set_status("渲染失败", "error")
            title = "WAV 渲染失败"
            body = "SynthV 工程已成功生成，但渲染 WAV 没有完成：\n\n" + msg
        else:
            self._append_log("生成失败：" + msg)
            self._set_status("生成失败", "error")
            title = "生成失败"
            body = msg
        self._refresh_actions()
        QTimer.singleShot(0, lambda: QMessageBox.warning(self, title, body))

    def _on_thread_finished(self) -> None:
        t = self._thread
        self._thread = None
        if t is not None:
            t.deleteLater()
        self._busy = False
        self._set_inputs_enabled(True)
        self._refresh_actions()
        if self._task_error is None:
            self.progress.setValue(100)
            if self._rendered_for_task and self._wav_path and self._wav_path.exists():
                self._set_status("渲染完成", "ok")
                self.status_line.setText("完成：已生成 .svp 与 WAV")
                self._append_log("任务完成：WAV 已就绪。")
            elif self._generated_for_task and self._svp_path and self._svp_path.exists():
                self._set_status("已生成", "ok")
                self.status_line.setText("完成：.svp 已生成，可点击“在 SynthV 2 中打开”或“在 SynthV 1 中打开”")
                self._append_log("任务完成：.svp 已生成。")
            else:
                self._set_status("就绪", "idle")
                self.status_line.setText("等待任务")
        else:
            self.status_line.setText("任务未完成：" + _shorten(self._task_error, 60))

    # ------------------------------------------------------------------ results
    def _fill_table(self, units: list[dict]) -> None:
        self.table.setRowCount(len(units))
        pause_names = {0: "—", 1: "逗号", 2: "分句", 3: "句末"}
        for r, u in enumerate(units):
            phones = " ".join(u.get("phones", []))
            pitch = int(u.get("pitch", 60))
            values = [
                str(u.get("text", "")),
                phones,
                "中文" if u.get("lang") == "zh" else ("英文" if u.get("lang") == "en" else str(u.get("lang", ""))),
                f"{float(u.get('onset', 0.0)):.2f}",
                f"{float(u.get('duration', 0.0)):.2f}",
                pause_names.get(int(u.get("pause_after", 0)), "—"),
                f"{pitch} ({_midi_name(pitch)})",
                f"{float(u.get('median_f0_hz', 0.0)):.1f}",
            ]
            for c, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setTextAlignment(Qt.AlignCenter if c >= 2 else Qt.AlignLeft | Qt.AlignVCenter)
                item.setToolTip(phones if c == 1 else val)
                self.table.setItem(r, c, item)

    # ------------------------------------------------------------------ files
    def _ensure_synthv_path(self, version: int) -> str | None:
        """Return the configured exe, prompting the settings dialog if it is still empty."""
        attr = "_synthv2_exe" if version == 2 else "_synthv1_exe"
        exe = str(getattr(self, attr) or "").strip()
        if exe:
            return exe
        self._append_log(f"尚未设置 SynthV {version} 的 .exe 位置。")
        QMessageBox.information(
            self, f"请先设置 SynthV {version}",
            f"请先在右上角“设置”里选择 SynthV {version} 的 .exe 文件。",
        )
        self._open_settings()
        return str(getattr(self, attr) or "").strip() or None

    def _open_in_synthv(self) -> None:
        if not self._svp_path or not self._svp_path.exists():
            return
        exe = self._ensure_synthv_path(2)
        if not exe:
            return
        try:
            message = launch_synthv2(exe, self._svp_path)
            self._append_log(message)
        except Exception as e:
            self._append_log(f"打开 SynthV 2 失败：{e}")
            QMessageBox.warning(self, "无法打开 SynthV 2", str(e))

    def _open_in_synthv1(self) -> None:
        if not self._sv1_path or not self._sv1_path.exists():
            return
        exe = self._ensure_synthv_path(1)
        if not exe:
            return
        try:
            message = launch_synthv1(exe, self._sv1_path)
            self._append_log(message)
        except Exception as e:
            self._append_log(f"打开 SynthV 1 失败：{e}")
            QMessageBox.warning(self, "无法打开 SynthV 1", str(e))

    def _reveal_svp(self) -> None:
        if not self._svp_path or not self._svp_path.exists():
            return
        try:
            subprocess.Popen(["explorer", "/select,", str(self._svp_path)])
        except Exception:
            os.startfile(str(self._svp_path.parent))  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ TTS project files
    def _open_tts_project_dialog(self) -> None:
        if self._busy:
            return
        start_dir = self.dir_edit.text().strip() or str(DEFAULT_OUT_DIR)
        path, _ = QFileDialog.getOpenFileName(
            self, "打开 TTS 工程", start_dir,
            f"TTS 工程 (*{TTS_PROJECT_SUFFIX});;JSON 文件 (*.json);;所有文件 (*)",
        )
        if path:
            self._load_tts_project_file(Path(path))

    def _load_tts_project_file(self, path: str | Path) -> bool:
        """Restore text/rate/options/curve switches from a .ttsproj.json into the UI.

        The project stores no absolute output path; opening it points the output folder at the
        project file's own directory so regenerated .svp/.plan.json/.ttsproj.json stay together.
        Returns True on success.
        """
        if self._busy:
            return False
        path = Path(path)
        try:
            doc = load_tts_project(path)
        except TTSProjectError as e:
            self._append_log(f"载入 TTS 工程失败：{e}")
            QMessageBox.warning(self, "无法打开 TTS 工程", f"{path.name}\n\n{e}")
            return False
        except Exception as e:  # noqa: BLE001
            self._append_log(f"载入 TTS 工程失败：{e}")
            QMessageBox.warning(self, "无法打开 TTS 工程", f"{path.name}\n\n{e}")
            return False

        opts = doc["options"]
        self.dir_edit.setText(str(path.resolve().parent))
        self.text_edit.setPlainText(doc["text"])
        self._set_rate(float(doc["rate"]))
        loaded_name = str(doc.get("name") or "").strip() or project_name_from_path(path)
        self.name_edit.setText(sanitize_filename(loaded_name))
        self.p_breath_gain.setValue(float(opts["breath_gain"]))
        self.p_breath_center.setValue(float(opts["breath_center"]))
        self.pitch_center_spin.setValue(float(opts.get("pitch_center", 60.0)))
        self.pitch_scale_spin.setValue(float(opts.get("pitch_scale", 1.0)))
        self.p_pitch_shift.setValue(float(opts.get("pitch_shift", 0.0)))
        self.chk_rap.setChecked(opts["musical_type"] != "singing")
        try:
            bias_on = abs(float(opts.get("rap_pitch_bias_cents", 0.0) or 0.0)) > 1e-9
        except (TypeError, ValueError):
            bias_on = False
        self.chk_rap_bias.setChecked(bias_on)
        self.chk_rap_bias.setEnabled(self.chk_rap.isChecked())
        self.chk_repair_gaps.setChecked(bool(opts.get("repair_note_gaps", True)))
        self._apply_curve_ui(opts["curve_options"])
        # Previous results belong to another task; clear them so buttons cannot open a stale SVP/WAV.
        self._current = None
        self._svp_path = None
        self._sv1_path = None
        self._wav_path = None
        self._clear_result_views()
        self._refresh_actions()
        self._append_log(f"已载入 TTS 工程：{path.name}（文本、语速、模式、高级参数与曲线开关/缩放已恢复；输出文件夹已切到工程所在目录）")
        self.status_line.setText(f"已载入 TTS 工程：{path.name} · 修改后点击生成，同名工程文件会更新")
        self.text_edit.setFocus()
        return True

    def _open_output_dir(self) -> None:
        d = self._svp_path.parent if (self._svp_path and self._svp_path.exists()) else Path(self.dir_edit.text().strip() or str(DEFAULT_OUT_DIR))
        try:
            d.mkdir(parents=True, exist_ok=True)
            os.startfile(str(d))  # type: ignore[attr-defined]
        except Exception as e:
            QMessageBox.warning(self, "无法打开文件夹", str(e))

    # ------------------------------------------------------------------ close
    def closeEvent(self, event) -> None:
        if self._busy and self._thread is not None and self._thread.isRunning():
            QMessageBox.information(self, "任务进行中", "正在生成或等待 SynthV 渲染完成。请等任务结束后再关闭窗口。")
            event.ignore()
            return
        self._save_settings()
        event.accept()


def _midi_name(n: int) -> str:
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    return f"{names[n % 12]}{n // 12 - 1}"


class _QuietRateSpin(QDoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)

    def wheelEvent(self, event):
        event.ignore()
