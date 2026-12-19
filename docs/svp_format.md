# Synthesizer V Studio 2 Pro `.svp` 工程生成研究记录

环境：本机正版 **Synthesizer V Studio 2 Pro 2.3.1**；测试渲染时使用声库 **五维介质・诗岸 AI 2（MEDIUM5·Shian AI 2，版本 205，SVR3）**。**v1.4.0 起生成器默认不绑定/不预设任何声库**（中性占位），由用户在 SynthV 中自行选择已安装声库；测试脚本/实际渲染验证时才显式传 `DEFAULT_VOICE`（诗岸 AI 2）。  
研究样本：本机 SynthV 2.3.1 保存/恢复的 `.svp`、`E:\workspace\sv2pro_workspace` 中的历史工程，以及官方脚本手册 [Automation](https://resource.dreamtonics.com/scripting/Automation.html)。  
实现：`src/svspeak/svp/builder.py`（生成）、`reader.py`（读取校验）。

## 1. 结论摘要（已实测）

| 项目 | 结论 | 证据等级 |
|---|---|---|
| 文件格式 | UTF-8 JSON；本机 2.3.1 可打开 `version: 204` 工程 | 硬（实际打开并渲染） |
| 时间单位 | blick；`705,600,000 blicks / 四分音符`，120 BPM 下 **1 秒 = 1,411,200,000 blicks** | 硬（样本比对 + 实际渲染对齐） |
| NoteGroup 存放 | 顶层 `library[]` 存音符与参数曲线；`tracks[].groups[]`/`mainRef` 用 UUID 引用它 | 硬（多个 v203/v204 样本 + 打开验证） |
| 音高曲线 | `parameters.pitchDelta`，单位 cents，范围 `-1200..1200`，`mode: "cubic"`；实际音高 = 音符 `pitch`（MIDI）+ `detune` + `pitchDelta` | 硬（渲染 WAV 提取 F0 与设计曲线吻合） |
| 气声 | `parameters.breathiness`，范围 `-1..1`，正值为气声、负值为干净 | 硬（官方手册 + 本机样本） |
| 响度 | `parameters.loudness`，单位 dB，范围 `-48..12` | 硬（官方手册 + 样本） |
| 颤音 | `parameters.vibratoEnv`，范围 `0..2`，默认 1；写 0 可关闭长音自动颤音 | 强（手册 + 测试工程无颤音） |
| 英文 | Shian AI 2 声库可通过 `languageOverride: "english"` + 显式英文音素渲染英文 | 硬（`test_en.svp` 实际导出 48 kHz WAV，F0/时长与中文测试不同） |
| 音符字段 | `lyrics`、`phonemes`（空格分隔）、`onset`、`duration`、`pitch`、`detune`、`attributes.muted=false` 等 | 硬 |
| 导入提示 | 音符重叠或存在大量极短空隙时，SynthV 会弹“导入的项目包含许多短暂停顿间隙或重叠音符”。即使相邻音符只重叠 **1 blick**（舍入误差）也会触发 | 硬（qfs 样本与初版生成器均触发；修复后无提示） |
| 导出面板 | “导出为文件”按钮灰显是正常状态，可直接点击；导出即生成 `<文件名>_MixDown.wav`（按工程 `renderConfig`，本生成器为 48 kHz/16-bit/单声道） | 硬（本机自动化导出成功） |

## 2. 顶层结构

```json
{
  "version": 204,
  "uuid": "<project uuid>",
  "time": {"meter": [{"index": 0, "numerator": 4, "denominator": 4}],
           "tempo": [{"position": 0, "bpm": 120.0}], "startTimeSeconds": 0.0},
  "library": [ { /* NoteGroup：name, uuid, parameters, vocalModes, pitchControls, notes, musicalScale */ } ],
  "tracks": [ { /* Track：name, dispColor, dispOrder, renderEnabled, mixer, mainGroup, mainRef, groups */ } ],
  "renderConfig": {"destination": "", "filename": "demo", "numChannels": 1,
                   "aspirationFormat": "noAspiration", "bitDepth": 16, "sampleRate": 48000,
                   "exportMixDown": true, "exportPitch": false, "bypassPan": false,
                   "bypassGain": false, "bypassEffects": false},
  "projectMixer": {"linkRoomSettings": true},
  "loopBegin": 0, "loopEnd": 0, "loopEnabled": false
}
```

要点：

* `library[0]` 是真正的 NoteGroup 内容（音符 + 曲线），它的 `uuid` 被 `tracks[0].groups[0].groupID` 引用。
* `tracks[0].mainRef` 是轨道默认引用：`database` 决定声库，`groupID` 指向空的主 `mainGroup.uuid`。真正发声的是 `groups[0]` 引用的 `library[0]`。
* `groups[0].database` 的 `languageOverride` 控制该片段的语言：`"mandarin"` / `"english"`；本项目按语言写入。声库名由 `mainRef.database` 提供。
* **默认 v1.4.0：不绑定声库时的完整中性占位**：`mainRef.database` 与每个 `NoteGroup.database` 同时写入下面这套一致占位（group 仅按音轨覆盖 `languageOverride`；本示例 `mainRef` 为中文项目）：

```json
{"name": "", "language": "mandarin", "languageOverride": "",
 "backendType": "", "version": "-2"}
```

  SynthV 2.3.1 打开后轨道显示“（未设置默认歌声）”，右侧显示“选择歌声…”，此时无法直接渲染；手动在 SynthV 中选择本机安装的声库（测试时选“五维介质·诗岸 AI 2”）后，SynthV 填充并显示声库名/版本/语言，音符与语言面板正常，可导出 WAV（实测 `neutral_empty.svp` 选中诗岸后导出 `neutral_selected_MixDown.wav` 成功）。每个用户可在自己的 SynthV 内选不同声库，不需要安装诗岸。
* 当显式绑定声库（测试/自动渲染）时，`mainRef.database` 与所有 `NoteGroup.database` 都写完整声库字典（如 `DEFAULT_VOICE`）：

```json
{"name": "MEDIUM5·Shian AI 2", "language": "mandarin", "languageOverride": "",
 "backendType": "SVR3", "version": "205"}
```

* `renderConfig.filename` 是导出面板默认文件名；实际导出名由渲染面板的“文件名称”字段决定，导出结果自动追加 `_MixDown.wav`。

## 3. 音符（note）

生成器写入的每个音符：

```json
{
  "uuid": "32位十六进制",
  "musicalType": "rap",
  "lyrics": "好",
  "phonemes": "x au",
  "accent": "",
  "onset": 821376000,
  "duration": 395136000,
  "pitch": 62,
  "detune": 0,
  "attributes": {"muted": false, "evenSyllableDuration": true, "phoneset": "xsampa"},
  "takes": {"activeTakeId": 0, "takes": [{"id": 0, "seedDuration": 0, "seedPitch": 0,
           "seedTimbre": 0, "liked": false}]}
}
```

* `phonemes` 用空格分隔音素名。**v2 默认是 `musicalType: "rap"`（说唱/说话模式）**，此时音素必须用 X-SAMPA 并带 `attributes.phoneset: "xsampa"`；例如中文 `好` 系统音素 `h ao` → X-SAMPA `x au`，英文 `to` 系统音素 `t uw` → `th u`，`listening` 音节 `l ih s` → `l I s`。映射直接取自 SynthV 安装目录的 `phoneme-table.tsv`（`Phoneme (System) → Phoneme (XSAMPA)`），并对全量 zh/en 音节验证过覆盖率 100%。
* `phonemes` 的系统音素名（唱歌模式 / 训练特征）中文如 `n i`、`h ao`、`sh ir`、`j ie`、`a -r`；英文如 `hh ah`、`l ow`、`w er d`。中文来自 SynthV `mandarin-dict.txt`（716 音节映射），英文来自 CMUdict + 自写音节切分。`build_svp(..., musical_type="singing")` 仍可生成旧格式。
* **一个音轨的多语言**：SynthV 不需要为英文另开音轨；在同一 NoteGroup 里，对默认语言以外的音符写 `attributes.languageOverride`（`"english"` / `"mandarin"`）即可。用户提供的 `outputs/说唱模式和多语言.svp` 正是这种结构：track/group 的 `database` 仍是 `language: "mandarin", languageOverride: ""`，English 音符单独带 `languageOverride: "english"`，中文默认音符不带。生成器：
  * 纯中文项目：group `languageOverride: "mandarin"`，音符无覆盖；
  * 纯英文项目：group `languageOverride: "english"`，音符无覆盖；
  * 中英混排项目：group `languageOverride: ""`（默认普通话），English 音符写 `languageOverride: "english"`，中文音符不写；
  * 所有音符还记录 `lang`（`zh`/`en`）供转换音素与覆盖使用。
* 每个 Note 对应一个音节：中文一字一音符，英文一个音节一音符（多音节单词重复同一 lyric，但 `phonemes` 分别填写该音节的音素）。
* 所有音符不重叠；停顿处不留音符，只在下一个音符 onset 中体现（停顿 ≥ 0.10 s）。
* **整数 blick 舍入陷阱**：相邻音符的 onset/duration 若分别从浮点秒四舍五入到 blick，原本首尾相接的两个音符可能相差 1 blick（正或负），SynthV 会把它当作“短暂停顿间隙/重叠音符”并在打开时弹出导入清理对话框。`build_svp` 会对间隔 < 0.05 s 的相邻音符做吸附：`onset_b = prev_end_b`。修复后 `demo_zh_normal.svp`、`demo_en_normal.svp`、`demo_mixed.svp` 均无导入提示。验证方式：`b["onset"] - (a["onset"] + a["duration"]) == 0`（同组连续音符）。

## 4. 参数曲线（Automation）

`parameters` 固定 9 个键（顺序与官方样本一致）：

```
pitchDelta, vibratoEnv, loudness, tension, breathiness, voicing, gender, toneShift, mouthOpening
```

每个键：

```json
{"mode": "cubic", "points": [blick0, value0, blick1, value1, ...]}
```

官方脚本手册 `Automation.getDefinition()` 给出的范围/单位：

| typeName | 范围 | 单位/含义 |
|---|---|---|
| `pitchDelta` | -1200 .. 1200 | cents，叠加在音符基础音高上 |
| `vibratoEnv` | 0 .. 2 | 倍率，默认 1 |
| `loudness` | -48 .. 12 | dB |
| `tension` | -1 .. 1 | 紧张↔放松 |
| `breathiness` | -1 .. 1 | 气声↔干净 |
| `voicing` | 0 .. 1 | 浊音↔清音 |
| `gender` | -1 .. 1 | 男声↔女声 |
| `vocalMode_Name` | 0 .. 150 | 唱法宏参数 |

本生成器的写法：

* **pitchDelta（相对音高，不是绝对音高）**：每 10 ms 一帧，`value = (f0_pred_midi - note_pitch) * 100` cents。`note_pitch` 是该音节浊音帧 F0 中位数的四舍五入 MIDI（C4=60）。音乐音高是**指数/对数**的：MIDI 60→440 Hz、每 +12 升高一个八度；SynthV 内部按 `f0 = 440 * 2 ** ((pitch - 69) / 12) * 2 ** ((detune + pitchDelta) / 1200)` 处理。也就是说 `pitchDelta` 是叠加在音符 MIDI 上的 cents 偏移，倍率关系（不是线性 Hz），我们的 F0 回归也是在 MIDI/对数频率轴上做的。这样音符提供基准音高，曲线只负责说话语调的相对起伏（陈述句下倾、焦点重音、声调曲线等），不会把绝对 Hz 写进曲线再叠加一次。
* **静音段/停顿不写音高或气声曲线**：数据集的帧只覆盖音节内部（音节之间与句首句尾的停顿不会被抽帧，训练时也没有 pause 帧），所以导出也必须如此。生成器把每个音符的曲线限制在 `[onset, onset+duration]` 内；相邻音符间隔 > 30 ms 时，在前一个音符结束 +1 ms 与后一个音符开始 −1 ms 处插入值为 0 的锚点（pitchDelta=0 cents、breathiness=0），保证 SynthV 的 cubic 插值不会把音节末尾的音高/气声拖过停顿；首音符之前和末音符之后不写点，由引擎使用默认值。
* **loudness 默认不写**：SynthV 声库已经按音符/音素/力度计算自己的音量动态，再叠加我们的响度曲线会重复计算，实测关闭后听感更好。因此 `predict()`/CLI 默认不输出 `loudness` 曲线（参数里仍保留空 points），仅保留帧级响度预测用于分析与可选实验；需要时显式 `include_loudness=True`（CLI `--write-loudness`，客户端高级参数里的“写入响度曲线（实验性）”）。启用时每 20 ms 一帧，来自帧级响度预测（相对该句活跃帧均值 dB，裁剪到 [-12, 6]），停顿处同样插入 0 dB 锚点。
* **breathiness**：每 20 ms 一帧，预测值为声学代理（见 `dataset.md`），映射 `clip((proxy - 0.30) * 1.25, -0.9, 0.9)`，停顿处锚点为 0。
* **说唱模式下的曲线**：v2 默认 `musicalType: "rap"`，此时 SynthV 会更多使用自身的说话/说唱语调模型，对我们写入的相对 `pitchDelta` 跟随得比唱歌模式松：同一批 v2 示例在 singing 模式下渲染 F0 中位绝对误差 18–40 音分，在 rap 模式下为 82–89 音分（相关系数约 0.88–0.94）。但用户试听认为 rap 更接近自然说话；因此默认使用 rap，并仍保留 `pitchDelta` 写入（如需完全清空曲线可在 SynthV 里删除）。用户参考文件 `说唱模式和多语言.svp` 的 `pitchDelta` 也只剩边界点（基本为零）；`build_svp` 默认不删除它，保持模型 F0 输出。
* **模式开关**：`build_svp(..., musical_type="rap"|"singing")`、`synth_to_svp(..., musical_type=...)`、CLI `say --musical-type`、客户端高级区“说唱模式（rap，推荐）”勾选框。
* **vibratoEnv**：只在 [首音符 onset, 末音符结束] 范围首尾各写一个 0 点，关闭长音自动颤音，避免破坏说话语调；范围外不写。
* 其余曲线留空，由 SynthV 使用默认值。
* 曲线点严格按 blick 升序、去重；同 blick 后者覆盖前者；数值按上表裁剪。停顿锚点与相邻音符帧点若落在同一 blick，会按上述规则覆盖（相邻时相差 ≥4 个 blick 以上，不受影响）。

## 5. 实测验证

### 5.1 手写测试工程

`work/svp_probe/test_zh.svp`（4 个中文音符，pitch 60/62/64/62，设计 pitchDelta 在每个音符内 -100→0→+100→-50 cents）与 `test_en.svp`（hello/world，3 个英文音节）由生成器写出，正版 SynthV 2.3.1 直接打开、无导入警告，导出：

| 文件 | 大小 | 采样率/位深 | 时长 | 备注 |
|---|---|---|---|---|
| `probe_zh_MixDown.wav` | 245,864 B | 48 kHz / 16-bit 单声道 | 2.56 s | 中文“你好世界”，有声段约 0.18–1.93 s |
| `probe_en_MixDown.wav` | 245,864 B | 48 kHz / 16-bit 单声道 | 2.56 s | 英文 hello world，F0 中位 305.4 Hz（中文版 292.6 Hz），两者音频 MD5 不同 |

中文测试 WAV 用 WORLD Harvest 提取 F0（5 ms 帧）：

| 时间 | 所在音符 | 设计音高（MIDI+cents） | 实测 F0 (MIDI) |
|---|---|---|---|
| 0.35 s | 你（pitch 60） | 约 59.5 | 59.47 |
| 0.45 s | 你 | 约 60.7 | 61.12 |
| 0.65 s | 好（pitch 62） | 约 61.5 | 61.64 |
| 1.10 s | 世（pitch 64） | 约 63.4 | 63.42 |

实测音高跟随 `pitchDelta` 曲线；偏差主要来自 SynthV 自身的音素过渡/颤音平滑和 Harvest 估计误差。

### 5.2 英文与声库 / 单音轨多语言

纯英文工程：`groups[0].database.languageOverride = "english"`；这里的渲染验证是在测试时**显式绑定诗岸 AI 2**（`language: "mandarin"`、group 覆盖 english；v1.4.0 默认中性占位时 group 仍写 english，用户选任意支持跨语言的声库即可）。测试工程渲染成功，说明该声库在 SynthV 2.3.1 中支持显式英文音素的跨语言合成。

v2 现在支持**同一音轨多语言**（参照用户提供的 `outputs/说唱模式和多语言.svp` 保存状态）：track/group 的 database 仍是 `language: "mandarin", languageOverride: ""`，中英混排时英文音符的 `attributes.languageOverride = "english"`，中文音符不写覆盖；纯英文工程仍用 group 级 `english`。无需按语言拆分音轨。该结构已由本生成器复刻并在正版 SynthV 中导出 WAV 验证（4 个 rap 示例），但个别音素转换与听感未做主观评测。

### 5.3 导出面板自动化注意点

* 本机 3200×2000（200% 缩放）最大化的 SynthV 2.3.1：`文件` 菜单 → `导出` → `导出为音频（渲染面板）`；渲染面板展开后滚动到顶部，填入“目标文件夹 / 文件名称”，点击“导出为文件”。
* 该按钮呈灰色但可用，UIA 名称就是 `导出为文件`。
* 经过反复踩坑，`tools/synthv_automation.py` 改为**每一步都用 UIA 确认**再输入：
  * `tools/uia.ps1`（Windows PowerShell + `UIAutomationClient`）查询 `导出为文件` 按钮的实时边界/Invoke。
  * 只用“文件→导出→音频”菜单打开面板，**UIA 查到按钮后才继续**；否则重试菜单，绝不盲目往画面里打字（初版脚本在面板未打开时把路径打进了音符/轨道名，修改了工程）。
  * 面板滚动到顶后，由按钮 UIA 边界（约 `x=2180,y=732,w=400,h=56`）反推“目标文件夹”“文件名称”输入框中心：`x=中心x-80`，`y=中心y-375 / 中心y-230`。
  * 点击导出用 UIA `InvokePattern`，失败才退回按 UIA 边界中心点击鼠标。
* 文件已存在时 SynthV 弹出自己的“导出为文件”覆盖确认框（覆盖按钮在对话框内相对坐标 `(686, 358)`）。`tools/synthv_automation.py` 会自动确认。
* 若强制结束 SynthV 进程，下次启动会出现“自动恢复”模态框（取消按钮约在 `(1655, 1088)`），会挡住文件打开。应始终正常关闭，或先处理该对话框。
* 自动化仅用于本机验证；`.svp` 生成本身完全是纯 Python 文件写入，不依赖 GUI。

## 6. 复现生成

```powershell
$env:PYTHONPATH = "E:\workspace\model_workspace\nn_singertts\src"
E:\workspace\model_workspace\nnsinger\.venv\Scripts\python.exe -c "from svspeak.svp import build_svp, save_svp; p=build_svp([{'lyric':'你','phonemes':'n i','onset':0.3,'duration':0.3,'pitch':60}], {'pitchDelta':[(0.31,-50),(0.45,50),(0.59,0)], 'vibratoEnv':[(0.2,0),(0.8,0)]}, name='demo', language_override='mandarin'); save_svp(p, r'outputs/demo.svp')"
```

或使用完整模型：

```powershell
$py = "E:\workspace\model_workspace\nnsinger\.venv\Scripts\python.exe"
& $py -m svspeak.cli say "你好，世界。" -o outputs/demo.svp --rate 1.0
```

（需要先安装本包或设置 `PYTHONPATH=src`，并为 `.venv` 安装 `pypinyin`——本机 `nnsinger\.venv` 已自带。）

## 7. 逐曲线开关/缩放、TTS 工程与整体音高（v1.3.0 / v1.4.0）

SynthV `.svp` 之外，客户端新增两个可反复编辑的辅助能力：

### 7.1 每条曲线的开关与数值缩放

`svspeak.curves.apply_curve_options(curves, options)` 接受：

```python
{
  "pitchDelta": {"enabled": True, "scale": 0.8},
  "breathiness": {"enabled": False},
  "loudness": {"enabled": True, "scale": 1.5},
  "vibratoEnv": {"enabled": False},
}
```

* `enabled=False`：从输出字典中移除该曲线（`.svp` 对应参数 `points` 为空），SynthV 使用该参数默认行为——尤其 `vibratoEnv` 不写时恢复自动颤音；`pitchDelta` 不写时音符 MIDI 音高仍保留。
* `scale`：只把曲线值乘以系数，不改变时间位置、音符或音高基准。写入 `.svp` 时仍由 `build_svp` 按合法范围 clamp（pitchDelta ±1200、breathiness ±1、loudness -48..+12 dB、vibratoEnv 0..2）。**对 `pitchDelta` 而言，缩放只作用于 `parameters.pitchDelta.points` 的相对 cents；`notes[].pitch`/`detune` 不变**。要整体改变音高用 v1.4.0 的 `pitch_transform`（§7.3；`synth_to_svp` 中先于本曲线处理执行，故曲线缩放仍可独立叠加）。
* **NoteGroup 的 database 必须与 mainRef 完整一致**：v1.3.1 之前的生成器把 `tracks[0].groups[].database` 写成只含 `languageOverride` 的占位值（`name/language/backendType/version` 为空），而完整声库信息只写在 `tracks[0].mainRef.database`。SynthV 2.3.1 打开这种工程时，右侧 **“音符”面板的模式/演绎 2D/说唱声调/语调/音调/AI 重唱全部灰禁，语言栏空白**。修复原则是 mainRef 与每个 NoteGroup 要么同为一套完整声库字典（显式绑定，如诗岸 `name: "MEDIUM5·Shian AI 2"`, `language: "mandarin"`, `backendType: "SVR3"`, `version: "205"`），要么同为一套完整中性占位（v1.4.0 默认 `name:""`, `language:"mandarin"`, `backendType:""`, `version:"-2"`），group 再用音轨默认语言覆盖 `languageOverride`（中文 `mandarin`、纯英文 `english`、混排为空）。绝不能出现“mainRef 完整而 group 半空”的旧 bug 状态。显式绑定完整声库时与 SynthV 自己保存的参考工程一致；旧 `.svp` 可只补字段不动音符/曲线。
* 未出现在 options 里的曲线保持原样；`curve_options=None` 等价于旧行为（不过滤、不缩放）。
* 入口：`synth_to_svp(plan, out, curve_options=...)` / `speak(..., curve_options=...)`；客户端界面把四条曲线的开关/缩放传入同一参数。`plan["curves"]` 会在 `synth_to_svp` 中被替换为实际导出曲线，这样 `.plan.json` 的 `curve_points` 与 `.svp` 一致。
* 目前模型实际生成并可开关/缩放的四条曲线：`pitchDelta`、`breathiness`、`loudness`、`vibratoEnv`。`tension` / `voicing` / `gender` / `toneShift` / `mouthOpening` 没有模型数据，SVP 中仍为空数组；core API 接受所有 SynthV 参数名，便于以后扩展。

### 7.2 TTS 工程文件（`<name>.ttsproj.json`）

`svspeak.project` 定义了不依赖 Qt 的纯 JSON 工程格式（`format: "nn-singer-tts-project"`, `version: 1`）：

```json
{
  "format": "nn-singer-tts-project", "version": 1, "app": "nn_singerTTS", "app_version": "1.4.0",
  "name": "demo_zh", "updated_at": "2026-12-19T21:00:00",
  "text": "你好，世界！…", "rate": 1.0,
  "options": {
    "musical_type": "rap", "breath_gain": 1.25, "breath_center": 0.3,
    "pitch_center": 60.0, "pitch_scale": 1.0, "pitch_shift": 0.0,
    "curve_options": {
      "pitchDelta": {"enabled": true, "scale": 1.0},
      "breathiness": {"enabled": true, "scale": 1.0},
      "loudness": {"enabled": false, "scale": 1.0},
      "vibratoEnv": {"enabled": true, "scale": 1.0}
    }
  }
}
```

* 只保存输入与设置，不保存生成的音符/曲线/WAV；再次生成会用当前模型重新预测，因此可以无限次改文字、语速、曲线开关/缩放。
* `make_tts_project(...)` 构造；`save_tts_project(path, doc)` 校验后写 UTF-8 美化 JSON；`load_tts_project(path)` 校验 `format`/`version`/非空文本/数值类型，并用客户端默认值补齐缺失字段（缺失时按“响度关闭、其余曲线开启、scale=1.0、rap 模式、气声 1.25/0.30、整体音高中心 60/缩放 1.0/平移 0.0”处理）。旧 v1.3.x 工程没有 `pitch_center`/`pitch_scale` 时自动回填 60.0/1.0，原来的 `pitch_shift` 保留为整体平移。键不存在时不应视为损坏：错误只针对格式/版本/空文本/非数值（如中心写成 abc）等真正无效文件。
* 客户端每次点击生成都会先自动写 `<输出目录>/<名字>.ttsproj.json`（渲染失败也不会丢工程）；结果区“打开 TTS 工程”按钮载入后恢复界面并把输出文件夹切到工程文件所在目录。测试中的手工损坏/版本不符/空文本文件均会被 `TTSProjectError` 拒绝并显示中文提示。
* CLI 目前不自动写 TTS 工程；这是桌面客户端工作流的文件，核心 API 已提供给后续脚本/CLI 复用。

### 7.3 整体音高变换（v1.4.0）

`svspeak.pitch` 在 `synth_to_svp(..., pitch_transform=...)` 中实现完整音高变换，独立于 §7.1 的逐曲线缩放：

* 参数对象 `{"center": 60.0, "scale": 1.0, "shift": 0.0}`，由 `normalize_pitch_transform` 校验/clamp：中心 MIDI **24–96**（可小数，默认 60=C4）、缩放 **0.50–2.00**、平移 **±12 半音**。非数值/NaN 抛 `PitchTransformError`，TTS 工程加载转为 `TTSProjectError`。
* 数学：对每个音符原基准 `base = notes[].pitch + notes[].detune/100`，`new_base = center + scale × (base − center) + shift`；写回 `notes[].pitch = round(new_base)`（clamp 到 MIDI 0–127）、`notes[].detune = round((new_base − pitch)×100)`（整数 cents，通常 ±50 内），并将 `curves.pitchDelta` 所有点值 `× scale`（0 锚点仍 0，写入时再按 ±1200 clamp）。`scale=1, shift=0` 不改音符或曲线。平移在缩放之后相加；平移只进基准，缩放同时进基准与相对曲线。示例：中心 60、1.5×、+1 半音：原 MIDI 60→61、64→67，`pitchDelta +30c`→`+45c`。
* 处理顺序：`synth_to_svp` 先执行 `pitch_transform`（整体缩放+平移），再执行 `curve_options`（曲线开关 + 仅曲线数值缩放）。因此最终完整音高 ≈ `center + scale×(原完整音高 − center) + shift`，仅曲线缩放在此基础上再乘 `pitchDelta`。`plan` 会被原地改写，`.plan.json` 与日志反映变换后的音符/曲线。
* **detune 实测**：同一 MIDI=60 的四个音符 `detune = [0, +50, 0, −50]`、清空 pitchDelta 曲线，显式绑定诗岸后用 SynthV 2.3.1 导出、`pyworld.harvest` 取各音符中位 F0：singing 相对首音 **0 / +50.0 / +0.4 / −48.6 cents**；rap **0 / +47.7 / −4.5 / −56.1 cents**（rap 自带语调波动）。证明 SynthV 采纳 `notes[].detune`，整体缩放产生的分数半音不会丢失。
* CLI/GUI：客户端“整体音高”三个控件（中心 / 缩放 / 平移）写入 TTS 工程并传给 worker；`speak(..., pitch_transform=...)`、`synth_to_svp(..., pitch_transform=...)` 为公开入口。旧 `pitch_shift` 参数（在预测 F0 前平移）保留用于旧脚本；客户端不再把它直接传给 `predict`，而是走统一的 `pitch_transform`（先缩放后平移）。
