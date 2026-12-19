# nn_singerTTS · 轻量桌面客户端 v1.5.3

> 输入文字 + 语速，用约 127 万参数的本地小模型预测说话时长、F0 音高曲线与气声，生成带相对音高曲线的 **Synthesizer V Studio 2 Pro `.svp`** 工程。工程默认不绑定任何虚拟歌姬，打开后在 SynthV 里自选你已安装的声库，再播放/导出 WAV；也保留调用本机正版 SynthV 导出 WAV 的自动化（需工程已绑定声库）。

## 下载与使用

- **Windows 便携版（推荐）**：[Releases](https://github.com/66760/nn_singerTTS/releases) 下载 `nn_singerTTS-v1.5.3-windows-x64-portable.zip`，解压后直接运行 `nn_singerTTS.exe`；不需要安装 Python，模型/资源均已包含。生成 `.svp` 不依赖 SynthV；要在 SynthV 中试听/导出 WAV 请自行安装正版 Synthesizer V Studio 2 Pro 并选择已安装的声库。
- **源码包**：Release 附件 `nn_singerTTS-v1.5.3-source.zip`，或本仓库源码。需要 Python 3.10：`pip install -r requirements.txt`，然后运行 `python app.py`（或编辑 `start_client.cmd` 使用已有虚拟环境）。源码包只包含客户端与推理模型，不包含训练数据集或训练器。
- **仓库**：<https://github.com/66760/nn_singerTTS>

> 本说明中的 `E:\workspace...` 路径是开发机环境示例，其他机器请按上面的方式使用本地 Python 或便携版。

**v1.5.3 起始 1.0 s 与曲线保持值**
- **第一个音符默认从 1.0 s 开始**（原 0.22 s）；生成时保留 1 秒前置静音。
- **`pitchDelta` / `breathiness` /（可选）`loudness` 不再写 0 锚点**：首段值从时间轴 0 s 保持到第一个音节，末段值保持到总时长；停顿处前后各保持边缘值 `min(0.08 s, gap/4)`，中间由 SynthV 平滑过渡。曲线保持计算出的真实值，不从 0 起步、不在短句停顿归 0。
- **试听功能已删除**，但“音高曲线”预览改为直接画导出的 `pitchDelta`（含 1 s 前置保持、停顿桥接、结尾保持），与 SynthV 钢琴卷帘中的 C4 音符 + 曲线一致；客户端仍不播放音频。
- Rap 模式下诗岸 +55c 补偿现在作用于整条 `pitchDelta`（含保持/桥接点）；正版 SynthV 2.3.1 实测 MAE 无补偿/加补偿：`s1` 91.2→59.3、`s2` 94.7→51.9（旧 v1.5.2 为 62.8/51.9，s2 有正常波动；远好于 v1.5.0 每音节 base 的 74.4/100.2）。无补偿平均仍偏低约 50–83 音分，+55c 默认勾选保持不变。
- 冒烟测试已增加“首音符 1.0 s”“预览曲线从 0 s 起”的断言；`docs/` 截图与 `outputs/demo_zh` / `demo_en` 已重新生成。

**v1.5.2 全音符 C4 音高导出**
- **所有导出音符 MIDI 固定为 `60 (C4)`**，`pitchDelta = (f0_abs_midi - 60) * 100`：整条预测 F0 变成相对 C4 的连续曲线，不再在每个音节边界重置 note base；SynthV 2 Pro 钢琴卷帘与客户端“音高曲线”里的绿色音符都在 C4，白色曲线是完整音高。
- `.plan.json` / 结果表的 `median_f0_midi`、`median_f0_hz` 仍保存每个音节模型预测的中位音高；表格“音高 (MIDI)”列会显示 60 (C4)，“平均 F0 (Hz)”显示预测中位频率。旧“每音节中位 MIDI base”表示仍可通过 `flat_note_pitch=None` 调用。
- 正版 SynthV 2.3.1 + 诗岸 AI 2 Rap 实测（同一两段文本）：`s2` 无补偿 MAE 129.6→86.8 音分，+55c 补偿 100.2→47.9、中位绝对误差 53.1→25.8；`s1` +55c 补偿 74.4→62.8、中位 46.6→33.7。+55 音分补偿默认勾选保持不变；固定对齐前端指标不变（模型未重训）。
- 客户端音高曲线标签页与 `docs/` 截图、`outputs/demo_zh` / `demo_en` 已重新生成。

**v1.5.1 界面精简**
- **默认输出文件名改为 `未命名`**：启动时文件名框固定初始化为“未命名”（不再恢复旧注册表里的 `last_name`，因此旧值《春》不会再现）；清空文件名后生成也回退为 `未命名`，可随时手动改名。
- **删除“生成并渲染 WAV”按钮**：只保留主按钮 **“生成 .svp 工程”**（`Ctrl+Enter`，原“仅生成 .svp 工程”升级为主按钮），不再从界面启动 SynthV 自动渲染；生成后点“在 SynthV 中打开”自行选择声库并导出 WAV。
- **删除试听功能**：移除 `▶ 试听 WAV` / `■ 停止` 按钮、`AudioPlayer` 播放器与相关快捷键/状态；结果区仅保留“定位 .svp 文件 / 打开 TTS 工程 / 打开输出文件夹”。波形标签页保留用于显示外部渲染/附带的 WAV，但不再提供应用内播放。旧 `last_name` 注册表值不再写入或读取。
- 冒烟测试已同步更新并通过；无试听/渲染按钮与“未命名”默认值均有断言。

**v1.5.0 更新（中文前端 + 诗岸 Rap 音高补偿；v2 模型权重未重训）**
- **中文前端重做（P0/P1）**：随客户端内置的 `svspeak` 同步升级：基础读音改用 pypinyin 短语词典，新增一/不/三声变调、上下文多音字（为/倒/只/长/得/地/个/子/片等）、轻声规则与常用轻声词/多音字词典（`src/svspeak/resources/mandarin-lexicon.tsv`），以及句内韵律边界模型（`prosody_zh_model.json`，训练集 BZNSYP #2/#3 标注拟合、dev 选阈值，推理纯 Python）。在 582 句 / 9,572 音节的中文 test 上，**声调标注不一致 923→234（2.44%）、音素序列不一致 63→30（0.31%）**；固定对齐下 v2 模型 F0 RMSE **280.0→249.3 音分（仅换前端声调）** / **260.6 音分（完整新前端）**（金标输入上限 241.1）。示例：`你好`→ ní hǎo、`不错`→ bú cuò、`一切`→ yí qiè、`一大片`→ yí dà piàn、`小草`→ xiáo cǎo、`几脚球`→ jí jiǎo qiú、`园子里`→ yuán zi lǐ；`朋友/孩子/觉得/唱得不错/高兴地说` 等轻声词也已覆盖。
- **韵律边界不制造停顿**：预测的句内韵律级别只作为模型输入 `Unit.prosody_level`（并写入 plan.json 的 `prosody_level` 字段），时间轴仍只按标点停顿（`pause_after`），不会把句内分组变成额外静音。
- **诗岸 AI 2 Rap 音高补偿**：本机正版 SynthV 2.3.1 实测渲染 F0 系统性偏低约 65 音分。高级区复选框 **“诗岸 Rap 音高补偿（+55 音分）”**（默认勾选，可取消；仅 Rap 模式生效，singing 自动忽略）。(v1.5.0 当时只给音符内 pitchDelta 加 +55c、停顿 0 锚点不变；v1.5.3 起改为整条 pitchDelta 曲线统一 +55c。) 其他声库请取消勾选。该设置写入 `.ttsproj.json` 的 `rap_pitch_bias_cents` 并随注册表记忆；旧工程缺省为 0（不补偿）。
- **验证**：`smoke_test_offline.py`（隔离设置、无 SynthV 的真实 GUI 生成/回载/TTS 工程 UI 往返/截图）通过；`docs/` 截图与 `outputs/demo_zh.* / demo_en.*` 已按 v1.5.0 重新生成（`.ttsproj.json` 中 `rap_pitch_bias_cents=55.0`）。未做主观听感/MOS 评测；P2（音素时长重训/自然对话语料）未做。

**v1.4.0 更新（整体音高变换、无示例、不预设虚拟歌姬、按钮位置）**
- **音高控制新增“从中心缩放”和“上下平移”**（并在 TTS 工程里保存）：输入区下方“整体音高”行提供 中心（MIDI 24–96，默认 60=C4）、缩放（0.50–2.00×，默认 1.00×）、平移（-12 ~ +12 半音，默认 0）。它改变**完整音高**：`音符 MIDI 基准 + detune 分数半音 + pitchDelta 曲线`，按半音/对数频率轴从中心缩放后再平移；默认 1.00×/0 完全不变。详见 §2。
- **保留只缩放 `.svp` 里音高曲线 `pitchDelta` 的控制**：曲线导出区的“音高曲线 pitchDelta（仅曲线）+ × 缩放框”仍在。它只乘 `parameters.pitchDelta` 的数值，不改 `notes[].pitch` / `detune`；与“整体音高”相互独立，可叠加（曲线最终值 = 模型原值 × 整体缩放 × 曲线缩放）。
- **不预设/不选择虚拟歌姬**：生成的 `.svp` 不再写入诗岸 AI 2 或任何声库，`mainRef.database` 与每个 `NoteGroup.database` 统一写成完整的“未选声库”占位（`name:""`, `backendType:""`, `version:"-2"`, `language`/`languageOverride` 保留语言覆盖）。SynthV 打开时显示“（未设置默认歌声）”与“选择歌声…”，用户自行选择本机已安装/购买的声库（本机验证时手动选了诗岸 AI 2）。客户端标题栏/输出卡不再显示“诗岸 AI 2”，也没有声库选择器。
- **没有示例**：删除了中文 / English / 混排三个示例按钮与所有示例文案；启动时文本框为空，仅显示占位提示 **“在这里输入要‘说’的字”**。
- **按钮位置**：“在 SynthV 中打开”从结果区底栏移到右侧“输出与渲染”卡片，紧贴在 **“仅生成 .svp 工程”** 下方（“生成并渲染 WAV”下面依次是仅生成、在 SynthV 中打开、提示）。结果区底栏保留试听 / 停止 / 定位 / 打开 TTS 工程 / 打开输出文件夹。
- **未绑定声库时不能渲染**：点击“生成并渲染 WAV”会先生成 `.svp` / 计划 / TTS 工程，然后立即提示“本客户端不预设虚拟歌姬，请点‘在 SynthV 中打开’选择歌声后导出”，跳过自动导出 WAV（不会启动 SynthV 或等到超时）。自动渲染函数也会对未绑定声库的工程快速报出同样说明；显式绑定声库的测试工程（例如用诗岸 AI 2）仍可正常自动导出。
- **设置读取修复**：Windows 注册表经 QSettings 读回的布尔值是字符串（如 `"false"`），旧代码 `bool("false")` 会误当 true，导致重新打开后响度/说唱等开关状态回弹；现用 `_as_bool_setting` 显式解析，并验证连续启动状态一致（离线冒烟连续跑两次通过）。

**v1.3.1 修复（历史；v1.4.0 起默认不绑定声库）**
- v1.3.1 修复了显式绑定声库时每个 NoteGroup 的 `database` 只剩 `languageOverride`、而 `name` / `language` / `backendType` / `version` 为空，导致 SynthV 里选中音符后 **“音符”面板模式/演绎 2D/说唱声调/语调/音调/AI 重唱/语言全部灰禁、语言栏空白** 的问题：`mainRef.database` 与 `NoteGroup.database` 必须同步写完整声库信息（当时为诗岸 AI 2：`MEDIUM5·Shian AI 2`, `mandarin`, `SVR3`, `205`）。
- v1.4.0 保持该约束：默认两者都写一致的中性占位（不是旧 bug 里“mainRef 完整、group 只剩 override”的半空状态）；用户在本机 SynthV 选定声库后，由 SynthV 填充声库名/版本并在保存时写回完整信息。已在正版 SynthV 2.3.1 验证：未绑定工程打开显示“选择歌声…”，选择诗岸 AI 2 后音符/语言面板正常、可导出 WAV。
- 旧文件 `《春》.svp`、`speech_*.svp` 等此前已就地补全过 NoteGroup 的 database（只补字段、不改音符/曲线/手动编辑）；参考文件 `说唱模式和多语言.svp` 未改动。v1.4.0 重新生成的 demo 为中性声库；旧文件保持原样，可在 SynthV 中换声库或重新生成。

**v1.3.0 更新（逐曲线开关/缩放 + TTS 工程文件）**
- **每条导出曲线独立开关 + 数值缩放**：音高 `pitchDelta`、气声 `breathiness`、响度 `loudness`、颤音 `vibratoEnv` 都有复选框和 `0.00–3.00×` 缩放框（1.00× = 模型原值，0.00× = 压平为 0，>1 = 放大）。取消某条曲线就不写它的控制点，由 SynthV 使用该参数的默认行为；缩放只乘曲线数值，不改变音符/时间位置（写入时仍按 SynthV 参数范围 clamp）。
- **自动生成 TTS 工程文件 `<文件名>.ttsproj.json`**：与 `.svp` 同目录，保存文本、语速、说唱模式、气声增益/中心、音高偏移、每条曲线的开关与缩放；结果区新增 **打开 TTS 工程** 按钮，载入后恢复全部设置并把输出文件夹切到工程所在目录，修改后重新生成即可反复迭代（同名工程文件随之更新）。
- 目前模型实际生成的四条曲线都有开关与缩放；SynthV 的其余参数（`tension` / `voicing` / `gender` / `toneShift` / `mouthOpening`）没有模型数据，仍为空。

**v1.2.0 更新（说唱模式 + 单音轨多语言，按用户试听结论）**
- 默认使用 SynthV 的 **说唱模式（`musicalType: "rap"`）**：音符带 `attributes.phoneset: "xsampa"`，音素从系统表映射为 X-SAMPA（如 `t uw→th u`、`l ih s→l I s`、`x i→s\ i`、`h ua -n→x ua :n`）；实测比唱歌模式更接近说话。
- **一个音轨支持多语言**：中英混排不再另开英文音轨；英文音符写 `attributes.languageOverride: "english"`，中文用默认普通话；纯英文工程仍用 group 级 `english`。该结构已对照你的参考文件 `outputs/说唱模式和多语言.svp` 复刻，并在正版 SynthV 中渲染验证。
- 高级区新增 **说唱模式（rap，推荐）** 勾选框（默认开）；取消即可切回唱歌模式（singing，沿用系统音素）。

**v1.1.0 更新（GPU 全量数据 v2 模型）**
- 模型换成全量数据训练的 v2：中文 9,775 条 / 11.58 h + 英文 13,045 条 / 23.81 h（合计约 35.4 h），1,270,421 参数（v1 为 64.3 万）。
- **默认不再写入响度曲线**：SynthV 声库本身会计算每个音符/音素的音量动态，叠加我们的响度曲线会重复；现在响度列在“曲线导出”里，默认关闭，可单独启用并缩放。
- **曲线保持值与停顿桥接（v1.5.3）**：曲线不再写 0 锚点；首段值从 t=0 保持到第一个音符，末段值保持到总时长；停顿处前后各保持边缘值 `min(0.08 s, gap/4)`，中间交给 SynthV 平滑过渡。音符仍从 1.0 s 开始。
- 音高仍写成**叠在音符 MIDI 上的相对 cents**（`pitchDelta`），按指数/对数频率关系工作，不写绝对 Hz。
- `client.worker` 使用 v2 模型；结果区、截图已更新。

客户端从 `E:\workspace\model_workspace\nn_singertts` 拆出为可独立运行的轻量目录，只包含推理所需代码、模型与工具，**不复制数据集、特征缓存或虚拟环境**：运行所需约 10.2 MB，整包（含截图、日志与历史输出）约 15 MB。

![客户端界面：生成并渲染后的波形视图](docs/client_screenshot_waveform.png)

## 1. 启动

双击 **[start_client.cmd](start_client.cmd)** 即可。脚本默认使用已有环境：

```
E:\workspace\model_workspace\nnsinger\.venv\Scripts\pythonw.exe
```

如果该环境不存在，脚本会尝试 PATH 中的 `pythonw.exe`。也可双击 **[start_client_debug.cmd](start_client_debug.cmd)** 用带控制台的 Python 启动，便于查看报错。

> 需要 Windows、Python 3.10 环境及 `requirements.txt` 中的包（本机环境已装好：PySide6 6.7.3、sounddevice、soundfile、torch 2.5.1、librosa、pyworld、pypinyin 等）。
> 生成 `.svp` 不需要 SynthV；客户端不再提供应用内“生成并渲染”与试听功能。需要 WAV 时点“在 SynthV 中打开”，在本机正版 Synthesizer V Studio 2 Pro 中选择你已安装/已购买的声库后自行播放/导出（客户端不预设歌姬；本机验证时手动选了诗岸 AI 2）。默认 SynthV 路径：`C:\Program Files\Synthesizer V Studio 2 Pro\synthv-studio.exe`。

## 2. 界面与功能

- **输入文本**：支持中文、英文、中英混排；启动为空，不显示任何示例按钮，空文本框显示占位提示 **在这里输入要“说”的字**；实时显示字符数。
- **语速**：滑动条 + 数值框（0.60×–1.60×，步进 0.05），另有 0.85× / 1.00× / 1.25× 快捷预设；v2 测试集 0.75–1.3× 的总时长比例与 1/rate 误差约 1% 以内。
- **说唱模式（rap，推荐，默认勾选）**：SynthV 的说唱/说话音符类型 + X-SAMPA 音素 + 逐音符多语言覆盖；取消切回 singing。
- **曲线导出（直接显示在界面上）**：四条曲线各有独立复选框和 `0.00–3.00×` 数值缩放框（步进 0.05；取消勾选时缩放框变灰）：

  | 曲线 | 默认 | 开关语义 | 缩放语义 |
  |---|---|---|---|
  | 音高曲线 `pitchDelta`（仅曲线） | 开 | 关：不写 `pitchDelta`（音符 MIDI 固定 C4=60） | 只乘相对 C4 的 cents 系数，写入时限制 ±1200；**不改音符 MIDI/detune** |
  | 气声 `breathiness` | 开 | 关：不写 `breathiness` | 气声值 × 系数，限制 ±1 |
  | 响度 `loudness` | **关** | 开：按预测的相对 dB 写 `loudness` | dB 偏差 × 系数，限制 -48..+12 dB |
  | 颤音 `vibratoEnv` | 开 | 开：写 `vibratoEnv=0` 关闭 SynthV 自动颤音；关：不写，由 SynthV 用默认颤音 | 曲线全为 0，缩放无实际影响 |

  * 模型实际生成这四条曲线；`tension` / `voicing` / `gender` / `toneShift` / `mouthOpening` 没有模型数据，不导出也不提供无效开关。
  * 曲线缩放 1.00× = 模型原值；0.50× 将曲线幅度减半；0.00× 保留控制点但数值压成 0；>1 放大（仍 clamp 到 SynthV 合法范围）。单独使用曲线缩放**不会改变音符 MIDI 基准、时长与时间位置**。
  * **仅曲线缩放的精确范围**：只作用于 `.svp` 的 `parameters.pitchDelta.points` 数值（相对音符的 cents 偏离），`notes[].pitch` / `detune` 完全不变。例如某音符 MIDI=60、曲线原本在 60.3，×0.5 后基准仍是 60、曲线把 +30 音分缩成 +15 音分。要整体升降调或从中心缩放整段音高，用下面的“整体音高”。

- **整体音高（同时改 MIDI 基准 + pitchDelta 曲线；先缩放再平移）**：位于曲线区下方的一行三个控件：
  - **中心**：MIDI 音高编号 24–96（步进 0.5，默认 **60 = C4**；右侧实时显示音名 C4 等），作为缩放的支点；
  - **缩放**：0.50–2.00×（步进 0.05，默认 **1.00×**），沿半音/对数频率轴缩放完整音高：`target = center + scale × (base − center)`；
  - **平移**：-12 ~ +12 半音（步进 0.5，默认 **0.0**），在缩放之后相加：`target = center + scale × (base − center) + shift`。
  - 实现：对每个音符 `base = notes[].pitch + detune/100`；缩放/平移后 `notes[].pitch = round(target)`，`notes[].detune = round((target − pitch) × 100)`（整数 cents，±50 内保留分数半音；超出 MIDI 0–127 会 clamp），同时把 `pitchDelta` 曲线值 **× scale**（包括 v1.5.3 的起止保持点与停顿桥接点）。平移只进基准，缩放同时作用于基准与相对曲线：测得的完整音高为 `center + scale × (音符原完整音高 − center) + shift`。`scale=1, shift=0` 时完全不改音符/曲线。例：中心 60、1.50×、平移 +1 半音，则原 MIDI 60 → 61、64 → 67；`pitchDelta +30 c` → `+45 c`。
  - 写入时 `d = pitchDelta/100 + detune/100 + pitch` 仍由 SynthV 按 `f = 440·2^((pitch + detune/100 + pitchDelta/100 − 69)/12)` 合成；正版 SynthV 2.3.1 实测：同一 MIDI 60，`detune` 0 / +50 / 0 / −50 的四个音符，singing 模式测得中位 F0 音分差约 0 / +50.0 / +0.4 / −48.6，rap 模式约 0 / +47.7 / −4.5 / −56.1（rap 自带语调波动约 ±5 c），证明 `detune` 被 SynthV 采纳。
  - **与“音高曲线 pitchDelta（仅曲线）”的缩放独立叠加**：先做整体缩放/平移，再做曲线开关/缩放；最终曲线值 = 模型原值 × 整体缩放 × 曲线缩放。例：整体 1.50× + 曲线 0.50× → 曲线 ×0.75，而 MIDI 基准仍按 1.50× 改变（曲线缩放不会撤销基准变换）。`×0` 曲线缩放 + 整体变换时仍保留整体变换后的音符基准。
- **高级参数**（滑杆区默认折叠）：
  - 气声增益（0–2×，默认 1.25）
  - 气声中心（0–1，默认 0.30）
  - “恢复默认”会同时重置气声滑杆、整体音高（中心 60 / 缩放 1.00× / 平移 0）、四条曲线的开关/缩放（响度回到默认关闭）和说唱模式勾选。
- **输出设置**：输出文件夹（默认 `D:\tool\nn_singerTTS\outputs`）、自定义文件名（**默认 `未命名`**；清空后也回退为 `未命名`；非法字符会清洗）。
- **输出与渲染卡片（右侧）**：
  - **生成 .svp 工程**（主按钮，`Ctrl+Enter`）：写出 `.svp` / `.plan.json` / `.ttsproj.json`，不启动 SynthV；**不再提供“生成并渲染 WAV”按钮**。
  - **在 SynthV 中打开**：打开已生成的 `.svp`，在 SynthV 里点“选择歌声…”选择你已安装/购买的声库，再播放或导出 WAV。
  - 卡片标题右侧提示“声库在 SynthV 内自选”；不显示、不写入任何固定歌姬/声库。
- **结果区**：
  - 统计卡片：预计时长、音符/音节数、语速、输出类型；
  - **音高曲线**：预测 F0（绝对 MIDI，白色曲线）与逐音节音符带；所有音符带固定画在 C4=60。v1.5.3 起白色曲线直接使用导出的 `pitchDelta`（含 0 s 到首音符的保持、停顿桥接和结尾保持），与 SynthV 钢琴卷帘的 C4 音符 + pitchDelta 一致；第一个音符从 1.0 s 开始；
  - **波形**：如存在外部渲染/附带的 WAV，可显示其对称波形、时长 / 采样率 / 声道；
  - **音节时间表**：文本、SynthV 音素、语言、起始、时长、停顿类型、音高（MIDI，v1.5.2 起为 60/C4）、平均 F0（Hz，仍为模型预测的音节中位频率）。
- **文件操作（结果区底栏）**：`定位 .svp 文件`、**`打开 TTS 工程`**、`打开输出文件夹`。**已删除试听与停止按钮及播放器**，不再在客户端内播放 WAV。
- **任务状态**：顶部状态徽标、进度条、实时日志（含时间戳）；完成后状态变为“已生成”。
- **自动记忆**：窗口大小、输出目录、语速、气声参数、整体音高（中心/缩放/平移）与曲线开关/缩放写入注册表 `HKCU\Software\nn_singerTTS\svspeak_client`；文件名不再记忆（每次启动默认 `未命名`）。不想记忆可运行 `reg delete HKCU\Software\nn_singerTTS\svspeak_client /f` 重置。旧版 `adv_pitch_shift` 作为平移值兼容读入。

### 其他结果视图

| 音高曲线 | 音节时间表 |
|---|---|
| ![音高曲线](docs/client_screenshot_contour.png) | ![音节时间表](docs/client_screenshot_table.png) |

## 3. 输出文件

对文件名 `demo_zh`：

| 文件 | 说明 |
|---|---|
| `outputs/demo_zh.svp` | Synthesizer V Studio 2 Pro 工程（版本 204；默认说唱音符 `rap` + X-SAMPA 音素 + 逐音符语言覆盖；**默认不绑定虚拟歌姬/声库**；曲线由整体音高变换与四条曲线的开关/缩放决定；默认无 loudness 曲线；v1.5.3 起曲线保持起止值/桥接停顿、音符全 C4、首音符 1.0 s 开始） |
| `outputs/demo_zh.plan.json` | 轻量计划信息（音节、音素、时长、停顿、音高、实际写入的曲线点数）；不含完整帧曲线 |
| `outputs/demo_zh.ttsproj.json` | **TTS 工程文件**：保存文本、语速、模式、气声增益/中心、整体音高（中心/缩放/平移）和四条曲线的开关/缩放，可用“打开 TTS 工程”载入后反复修改 |
| `outputs/demo_zh_MixDown.wav` | 历史/外部用 SynthV 渲染出的 WAV（客户端已不再生成或播放 WAV，仅保留示例文件） |
| `logs/client.log` | 生成 / 渲染记录与异常堆栈（排查问题时查看） |

当前 `outputs/` 中的 v2 样例（由当前模型以 **rap + 多语言** 生成；v1.4.0 的 `demo_zh.svp` / `demo_en.svp` 与 `.ttsproj.json` 已重新生成，`.svp` 为**中性声库**，`.ttsproj.json` 含 `pitch_center/scale/shift`；附带的 WAV 是历史测试时用诗岸 AI 2 渲染后放入客户端的，可直接试听）：

- 中文 `demo_zh`：22 字符 / 18 音节，v1.5.3 预计 **5.88 s**（首音符 1.0 s 开始）；附带历史 WAV 为 5.03 s（472 KB）。
- 英文 `demo_en`：`Hello, world! This is a small neural network that makes a virtual singer speak naturally.`，v1.5.3 预计 **7.47 s**；附带历史 WAV 为 7.08 s（664 KB）。

可直接双击 `outputs/demo_zh_MixDown.wav` / `outputs/demo_en_MixDown.wav` 试听。`outputs/speech_*`、`《春》.*` 等是你自己之前通过客户端生成的文件，客户端不会修改或删除它们；这些旧文件仍保留此前写入的诗岸声库信息。

### TTS 工程文件（`.ttsproj.json`）

每次点击“生成 .svp 工程”，客户端都会把当前设置保存为**同名 TTS 工程文件**，例如：

```json
{
  "format": "nn-singer-tts-project",
  "version": 1,
  "app": "nn_singerTTS",
  "app_version": "1.5.1",
  "name": "demo_zh",
  "updated_at": "2026-12-19T21:00:00",
  "text": "你好，世界！今天天气真不错，我们出去走走吧。",
  "rate": 1.0,
  "options": {
    "musical_type": "rap",
    "breath_gain": 1.25,
    "breath_center": 0.3,
    "pitch_center": 60.0,
    "pitch_scale": 1.0,
    "pitch_shift": 0.0,
    "rap_pitch_bias_cents": 55.0,
    "curve_options": {
      "pitchDelta": {"enabled": true, "scale": 1.0},
      "breathiness": {"enabled": true, "scale": 1.0},
      "loudness": {"enabled": false, "scale": 1.0},
      "vibratoEnv": {"enabled": true, "scale": 1.0}
    }
  }
}
```

它只存“你想怎么生成”（文字、语速、模式、气声参数、整体音高变换、曲线开关/缩放），不存生成出来的音符，也不存声库。反复修改流程：

1. 生成后在输出文件夹得到 `<文件名>.ttsproj.json`。
2. 下次点击结果区 **“打开 TTS 工程”**，选择它；客户端恢复文本、语速、说唱模式、气声增益/中心、整体音高（中心/缩放/平移）、四条曲线开关/缩放，并把输出文件夹切到该工程文件所在目录。
3. 修改任意项后再次点击生成；同名 `.svp` / `.plan.json` / `.ttsproj.json`（需要渲染时还有 WAV）会更新。
4. 也可以把它复制成模板或手动编辑 JSON。加载时会校验 `format` / `version` / 非空文本，数值会被限制到安全范围；格式或版本不对会弹出中文错误，不会用坏数据覆盖界面。

工程文件不存输出文件夹、模型路径或 WAV。文件对话框支持 `*.ttsproj.json`、`*.json` 和所有文件；如果从别处打开一个工程，输出文件夹会自动切到那个工程文件的目录。

## 4. 客户端如何工作

```
文字 ──svspeak.text──▶ 音节/音素/停顿
                         │
             v2 模型 (1,270,421 参数, CPU/GPU 自动)
             ├─ 时长头: 每音节 log 时长（含语速条件）
             └─ 帧头 (10 ms): F0 / voicing / 气声（响度仅辅助训练）
                         │
         整体音高变换（从中心缩放 + 上下平移，先缩放再平移）— 改 MIDI/detune + pitchDelta×scale
         曲线开关 / 缩放（pitchDelta / breathiness / loudness / vibratoEnv；pitchDelta 仍可单独只缩曲线）
         .svp 生成器 (默认 rap 音符 / X-SAMPA 音素 / 逐音符多语言覆盖; 中性声库占位;
                      相对 pitchDelta / breathiness / 可选 loudness / vibratoEnv=0 + 起止保持/停顿桥接)
                         │
          ┌──────────────┼─────────────────────────┐
     .ttsproj.json     .svp + .plan.json      在 SynthV 选声库（手动）或显式绑定测试声库
     可重新载入的工程      仅生成时到此          └─▶ SynthV 导出 *_MixDown.wav ─▶ 客户端试听/波形
```

- **推理**：`client/worker.py` 在 `QThread` 中调用随客户端复制的 `src/svspeak`；模型只加载一次并缓存。本机最近一次加载显示 CUDA 成功启用，无 GPU 时自动回退 CPU。
- **音高曲线**：模型在 MIDI/对数频率轴预测 F0；**v1.5.2 起每个导出音符固定 `pitch = 60 (C4)`**，`pitchDelta = (f0_abs_midi - 60) * 100` 是完整预测 F0 相对 C4 的 cents；每个音节原本的四舍五入中位 F0 保留在 plan 的 `median_f0_midi` / `median_f0_hz`。SynthV 按 `f = 440 * 2 ** ((pitch + detune/100 + pitchDelta/100 - 69)/12)` 合成，所以音高是“指数/对数”的，曲线不会以线性 Hz 叠加。旧“每音节中位 base”表示可用 `flat_note_pitch=None` 恢复。
- **整体音高变换**：`svspeak/pitch.py` 的 `normalize_pitch_transform` / `apply_pitch_transform` 实现“中心缩放 → 平移”。中心范围 24–96 MIDI、缩放 0.50–2.00×、平移 ±12 半音（TTS 工程加载同样 clamp）。`synth_to_svp(..., pitch_transform=...)` 在曲线开关/缩放**之前**调用它：对每个音符用 `base = pitch + detune/100`，算 `target = center + scale*(base-center) + shift`，把 `notes[].pitch` 定为 `round(target)`、`notes[].detune` 定为余数整数 cents；把 `curves["pitchDelta"]` 所有点值乘以 `scale`（v1.5.3 起含保持/桥接点）；再执行 `curve_options`。这样 MIDI 基准与曲线构成完整缩放后的轮廓；`detune` 实测被 SynthV 采纳（见 §5）。范围 clamp 到 MIDI 0–127；`scale=1, shift=0` 时不改任何字节。
- **虚拟歌姬/声库中立**：`build_svp(..., voice=None)` 默认写 `svspeak.config.NEUTRAL_VOICE`（`name:""`, `language:"mandarin"`, `languageOverride:""`, `backendType:""`, `version:"-2"`），`mainRef.database` 与每个 `NoteGroup.database` 用完整一致的占位（group 仅覆盖本音轨语言）。生成的 `.svp` 不含诗岸或任何声库名；正版 SynthV 打开显示“（未设置默认歌声）/选择歌声…”，手动选择本机声库（本机测试时选了诗岸 AI 2）后即正常。`voice=svspeak.config.DEFAULT_VOICE` 仅用于测试/显式渲染验证；客户端界面不提供歌姬选择、也不写声库。TTS 工程文件同样不存声库。
- **逐曲线开关/缩放**：界面把 `curve_options` 交给 `client.worker.generate_svp`，再传 `synth_to_svp(..., curve_options=...)`；`svspeak.curves.apply_curve_options` 对关闭的曲线直接移除（SVP 对应参数为空，由 SynthV 使用默认行为），对启用的曲线把数值乘以 `scale`，其他参数不动。`build_svp` 写入时再按 SynthV 合法范围 clamp（pitchDelta ±1200、breathiness ±1、loudness -48..+12 dB、vibratoEnv 0..2）。`plan.json` 的 `curve_points` 和结果日志都来自**实际导出后**的曲线，所以关掉之后显示 0 点。仅曲线 `pitchDelta` 缩放只做这一步，不改音符 MIDI/detune；整体音高变换在其之前独立执行。
- **TTS 工程**：客户端在启动生成任务前用 `svspeak.project.save_tts_project` 写 `<name>.ttsproj.json`（即使随后 SynthV 渲染失败，工程也可再次载入）；“打开 TTS 工程”用 `load_tts_project` 校验并回填界面。该模块不依赖 Qt，主项目 pytest 直接覆盖了曲线缩放/关闭和工程文件的读写、坏文件拒绝。
- **响度为什么默认去掉**：SynthV 声库本身已经按音符/音素/力度计算音量动态；额外叠加模型预测的 `loudness`（dB）会重复计算，实测去掉后更好。现在“响度 loudness”位于曲线导出区、默认不勾选；需要实验时勾选即可，还可以用右侧缩放框调小/放大 dB 偏差（默认 1.00×）。
- **说唱模式与多语言**：v1.2.0 起 `synth_to_svp(..., musical_type="rap")` 默认输出 `musicalType:"rap"` + `phoneset:"xsampa"`；中文音素按 `phoneme-table.tsv` 转 X-SAMPA，英文同理（如 `to → th u`、`listening → l I s / n I N`）。混排项目在**一个音轨**里给英文音符写 `languageOverride:"english"`，中文默认不写；不再需要为英文另开音轨。取消客户端“说唱模式”勾选框会传 `musical_type="singing"`，回到原来的系统音素格式。参考文件 `outputs/说唱模式和多语言.svp` 的音符字段、音素和逐音符覆盖已逐项核对一致（该参考文件的 `pitchDelta` 基本被清空，本生成器默认仍写模型音高曲线）。
- **静音段/起始/结束曲线（v1.5.3）**：数据集特征只包含音节内部帧（句间停顿不抽帧）；SynthV 里停顿处出现变化曲线，是导出时控制点在停顿两端被 cubic 插值跨越造成的。v2 当时把曲线限制在音符内、在 >30 ms 停顿两端写 0 锚点；v1.5.3 起改为 `add_hold_anchors`：首段值从 0 s 保持到首音符，末段值保持到总时长；停顿处前后各保持 `min(0.08 s, gap/4)` 的边缘值，中间交给 SynthV 平滑过渡。首音符默认从 1.0 s 开始；不再强制归 0。
- **SynthV 渲染**：`tools/synthv_automation.py` 用 Win32 键鼠 + Windows UI Automation 操作 SynthV 2.3.1（文件 → 导出 → 导出音频渲染面板 → 填路径/文件名 → 导出）。`client/worker.py` 做了包装：
  - **中性声库检查**：`worker.svp_has_voicebank()` 要求 `mainRef.database` 和所有 `NoteGroup.database` 都有非空 `name` + `backendType`；默认生成的中性工程未绑定声库，`render_with_synthv` 立即抛 `NO_VOICE_MESSAGE`（不启动 SynthV）；GUI 对“生成并渲染 WAV”的该情况单独提示并跳过渲染。显式绑定声库的工程（测试用 `DEFAULT_VOICE` 诗岸 AI 2）才会进入自动导出。
  - 若 SynthV 已打开同一个工程，直接复用；
  - 若打开的是别的**无未保存修改**工程，先正常关闭再启动新工程；
  - 若 SynthV 正在编辑另一个**有未保存修改**的工程（标题带 `*`），拒绝渲染并提示先保存，避免丢失用户工作；
  - 渲染完成不关闭 SynthV，方便查看工程。
- **播放**：`sounddevice` + `soundfile`；若设备采样率不支持 48 kHz，会自动重采样到 44.1 kHz 再播。

### 轻量目录结构

```
D:\tool\nn_singerTTS
├─ app.py                     PySide6 入口
├─ start_client.cmd           无控制台启动（pythonw）
├─ start_client_debug.cmd     调试启动（python、保留控制台）
├─ client\                    GUI 代码（main_window / worker / widgets / audio / theme / paths）
├─ src\svspeak\               前端、模型、特征、曲线开关/缩放、TTS 工程格式与 .svp 生成（随客户端复制）
├─ models\prosody_v2.pt       v2 模型（5.10 MB）+ 指标 / 评估 JSON
├─ tools\                     SynthV 自动化与 UIA 辅助
├─ docs\                      研究文档与界面截图
├─ outputs\                   生成结果（含 v2 demo_zh / demo_en 与你的历史输出）
├─ logs\                      运行日志
├─ smoke_test.py              完整端到端 GUI 冒烟测试（需要空闲的 SynthV）
├─ smoke_test_offline.py      不碰 SynthV 的 GUI 生成/播放/截图检查（可加载预渲染 WAV）
├─ requirements.txt
└─ nn_singerTTS.ico           应用图标
```

## 5. 实测与验证

v1.4.0 更新后的本机验证（正版 SynthV Studio 2 Pro 2.3.1；模型为 v2；生成文件默认中性声库，测试渲染时显式或手动使用诗岸 AI 2）：

- **核心 pytest：33 passed**（原 28 项 + 新增 `tests/test_pitch.py`：整体音高数学、分数半音 detune、整体变换与仅曲线缩放叠加；`test_default_project_has_no_voicebank_selected` 检查默认中性声库与显式诗岸完整 database；TTS 工程中心/缩放/平移字段及旧工程缺省回填）。项目源码与客户端 `src/svspeak` 已同步。
- **GUI 离线冒烟（`smoke_test_offline.py`，不触碰 SynthV）**：启动时文本框为空且 `placeholderText() == "在这里输入要“说”的字"`、无示例按钮、无声库/诗岸标签；“在 SynthV 中打开”按钮位于右侧输出卡片（紧贴“仅生成 .svp 工程”下方，结果区底栏不再有它），生成前禁用、生成后可用；生成的 `outputs/demo_zh.svp` / `demo_en.svp` 中不含 `MEDIUM5` / `Shian`，`mainRef.database` 与 `NoteGroup.database` 均为中性占位且字段风格一致。离线渲染加载预生成 WAV 后波形、曲线、音节表、状态、播放检查正常（`playing during check: True`）；新截图见 `docs/client_screenshot_{waveform,contour,table}.png`（窗口显示 v1.4.0）。
- **整体音高 GUI 端到端探针**（`client/main_window.py` 控件 → `client.worker.generate_svp` → `.svp` / `.ttsproj.json`）：文本“测试整体音高和曲线缩放。”基准 11 个音符 MIDI `[64, 62, 56, 55, 61, 63, 59, 61, 60, 61, 60]`；设中心 60、缩放 1.50×、平移 +1.0 半音、仅曲线 pitchDelta 缩放 0.50 后重新生成：音符 MIDI 变为预期 `[67, 64, 55, 54, 63, 66, 60, 63, 61, 63]`，无法整除的基准用 `detune=-50` 等 cents 补偿；pitchDelta 曲线相对“基准 ×0.75”最大偏差 1e-5（写入五舍五入），证实先整体变换再叠加仅曲线缩放；`.ttsproj.json` 记录 `pitch_center:60.0, pitch_scale:1.5, pitch_shift:1.0`，重新载入后三个控件及曲线缩放 0.50 全部恢复。基准/变换两个 SVP 的声库名均为空。
- **中性声库 + 正版 SynthV 实测**：从 `work/voice_probe` 的中性工程（mainRef/NoteGroup database 为空占位）启动 SynthV 2.3.1：轨道显示“（未设置默认歌声）”，右侧面板显示“选择歌声…”且控件暂不可用；在 SynthV 中手动点开“选择歌声…”并选“五维介质·诗岸 AI 2”后，右侧声库显示“五维介质·诗岸 AI 2”、版本 205、语言“汉语普通话”，钢琴卷帘与声像/参数曲线出现，播放/导出可用。该状态导出得到 `neutral_selected_MixDown.wav`（483,432 字节，约 472 KB，与原先诗岸测试 WAV 同量级）。说明每个用户只需在 SynthV 内选自己已安装的声库即可，客户端无需预设诗岸；该探针的未保存修改已放弃，磁盘上的中性 `.svp` 未被改写。
- **`detune` 语义实测（完整音高缩放的必要条件）**：显式绑定诗岸的测试 SVP 含 4 个同 MIDI=60、`detune = [0, +50, 0, -50]` 的音符，并清空 pitchDelta 曲线。正版 SynthV 导出后 `pyworld.harvest` 测各音符中位 F0：singing 为 261.2 / 268.8 / 261.3 / 254.0 Hz → 相对首音 0 / +50.0 / +0.4 / −48.6 cents；rap 为 253.5 / 260.6 / 252.8 / 245.4 Hz → 0 / +47.7 / −4.5 / −56.1 cents（rap 自带语调波动）。确认 SynthV 实际采纳 `notes[].detune` 的 cents 偏移，整体缩放的分数半音不会被忽略。测试文件在 `work/detune_probe`（仅测试，不随客户端输出）。
- **未绑定声库的自动渲染保护**：`render_with_synthv` 对中性工程立即抛出 `NO_VOICE_MESSAGE`，不启动 SynthV；GUI 探针点击“生成并渲染 WAV”后 `.svp` 已生成、未产生 WAV，弹出“请选择虚拟歌姬”提示并把状态设为“已生成”，没有超时或异常；显式绑定诗岸的测试工程仍可自动导出（见下“历史验证”中的渲染桥接数据）。
- **TTS 工程自动生成与恢复**：`demo_zh.ttsproj.json` / `demo_en.ttsproj.json` 已由 v1.4.0 重新生成，`pitch_center/scale/shift` 默认 60.0 / 1.0 / 0.0；测试中把中心、缩放、平移、曲线缩放、说唱模式等改成其他值后载入工程，全部恢复保存值（`TTS project UI reload: OK`）。旧 v1.3.x 工程没有中心/缩放字段时，载入回填 60.0 / 1.0，`pitch_shift` 保留原值作为整体平移。

以下为 v1.3.1 及更早的历史验证（仍是有效的能力证据；当时生成器显式写入诗岸声库）：

- **音符面板修复（v1.3.1）**：对照 SynthV 保存的参考工程，修复后生成文件的 `tracks[0].groups[0].database` 与参考字段一致（`name/language/backendType/version/languageOverride`）。正版 SynthV 2.3.1 打开修复后的混排工程并选中音符：右栏“音符→模式”中“说唱”高亮、“演绎 2D”可选、“说唱声调/语调/音调”和“AI 重唱”均可操作，语言显示“汉语普通话（默认）”；修复前的旧生成工程（NoteGroup database 为空）在同一位置这些控件保持灰禁。
- **旧文件补全**：`D:\tool\nn_singerTTS\outputs` 下的旧生成工程 `demo_zh.svp` / `demo_en.svp` / `speech_*.svp` / `《春》.svp` 以及项目 `outputs/demo_*.svp` 已就地补全 `NoteGroup.database`（只改这一个字段，保留用户手动编辑过的音符/曲线；修改前备份在 `E:\workspace\model_workspace\nn_singertts\work\svp_groupfix_backup`）。参考文件 `说唱模式和多语言.svp` 自带完整 database，未改动。重新生成时新 builder 会直接写出正确字段。
- **GUI（v1.3.1 历史）**（`smoke_test_offline.py`，不干扰 SynthV）：用 v2 模型与当时代码生成 `demo_zh` / `demo_en`（rap 模式），加载 v2 渲染 WAV 后波形、曲线、音节表、状态、日志均正常；`playing during check: True`。v1.4.0 已重新运行并更新截图与上述断言。
- **TTS 工程恢复（v1.3.1 历史）**：故意把文本、文件名、语速、说唱模式、曲线缩放、响度开关改成别的值，再载入工程全部恢复；工程文件不存输出路径。v1.4.0 在此基础上增加了音高中心/缩放/平移字段。
- **自定义曲线实测（v1.3.1 历史）**（GUI 控制 → worker → SVP，不渲染）：设置 pitchDelta 开×0.50、breathiness 关（×0.70）、loudness 开×1.50、vibratoEnv 关（×2.00）后生成 `curve_probe`：
  * `.ttsproj.json` 记录了完全一致的开关/缩放；
  * `.svp` 参数点数：`pitchDelta` 212 点、`loudness` 113 点、`breathiness` 0 点、`vibratoEnv` 0 点；
  * `.plan.json` 的 `curve_points` 为 `pitchDelta 212`、`loudness 113`，与导出的 SVP 一致；
  * 日志包含“曲线导出：…”和“TTS 工程已保存…”；
  * 写入的 pitchDelta 值 clamp 在 ±1200 内、loudness 在 -48..+12 dB 内，音符仍全部为 rap。
- **核心 pytest（v1.3.1 时）**：当时 **28** 项全部通过；v1.4.0 已增至 **33** 项（见上）。
- **参考文件复刻**：你的 `outputs/说唱模式和多语言.svp` 里所有音符均为 `rap`，英文音符带 `phoneset:"xsampa"` + `languageOverride:"english"`、中文默认；本客户端生成的 `demo_zh.svp` / `demo_en.svp` 与 `demo_mixed.svp` 逐项复现了这些字段（`demo_zh` 无英语覆盖、`demo_en` group 级 english、`demo_mixed` 逐音符 english 覆盖），X-SAMPA 音素一致（`to th u`、`listening l I s / n I N`、`喜 s\ i` 等）。
- **渲染桥接（v1.3.1 历史数据；当时工程显式绑定诗岸 AI 2）**（`client.worker.render_with_synthv`，与 GUI 渲染按钮共用同一函数）：v2 的 4 个示例在 **rap + 多语言** 格式下均成功打开、导出 WAV：

| 示例（rap 默认） | 计划时长 → WAV 时长（有声） | F0 r | F0 中位绝对误差 | F0 MAE |
|---|---|---|---|---|
| demo_zh_normal | 4.966 s → 5.035 s（3.211 s） | 0.935 | 82.1 c | 102.9 c |
| demo_zh_fast (1.3×) | 3.951 s → 4.011 s（2.482 s） | 0.913 | 89.2 c | 106.0 c |
| demo_en_normal | 6.692 s → 7.083 s（4.667 s） | 0.882 | 83.5 c | 109.3 c |
| demo_mixed | 4.273 s → 4.523 s（2.953 s） | 0.916 | 88.9 c | 121.7 c |

- **说明（rap vs singing）**：同一批示例切回 singing 时，模型 `pitchDelta` 被更严格地跟随（中位绝对误差 18–40 c，r 0.80–0.92；数据见 `docs/model.md` §6.3）。rap 模式下 SynthV 自己的说话/说唱语调占主导，所以对模型音高曲线的逐帧误差变大（82–89 c），但用户试听反馈 **rap 的 TTS 听感更好**，因此默认 rap；本客户端默认仍保留模型 `pitchDelta`，参考文件则基本清空了音高曲线，如需完全照参考文件可手动清除。
- **模型指标（v2，test）**：时长 MAE 中文 20.45 ms / 英文 33.21 ms（v1：22.16 / 42.91 ms）；F0 RMSE 中文 241.1 c / 英文 353.3 c（v1：250.0 / 376.6 c）；F0 r 中文 0.807 / 英文 0.526（v1：0.790 / 0.438）；响度 3.29 dB、气声 MAE 0.147、voicing F1 0.959。
- **默认设置文件检查（v1.5.2 历史）**：rap `.svp` 中 `loudness` 点数为 0；v1.5.2 时 `pitchDelta`/`breathiness` 在停顿内只有 0 锚点、音符外点数为 0；v1.5.3 起改为保持起止值/停顿桥接（`smoke_test_offline.py` 已同步断言首音符 1.0 s 与预览曲线从 0 s 起点）；相邻音符无 blick 重叠；所有音符 `musicalType:"rap"` + `phoneset:"xsampa"`。
- 注：v1.4.0 的 GUI 主验证使用不触碰 SynthV 的 `smoke_test_offline.py`；声库选择、`detune` 与导出用正版 SynthV + 诗岸单独实测（仅测试，不改变客户端默认不绑定任何声库的行为）。完整 `smoke_test.py` 的 GUI 内自动渲染流程仍保留，但它需要工程已绑定声库（当前生成默认中性，自动渲染会被保护性跳过），待后续按需调整。

> 已知限制：没有主观听感 / MOS 评测；英文 F0 仍明显弱于中文（r 0.526，缺少重音/句法标注，文本→F0 本身信息不足）；气声是谱平坦度代理；rap 模式下 SynthV 自身语调使模型 `pitchDelta` 跟踪变松（见上，听感取舍来自用户反馈）；v2 帧模型 dev 在第 6 epoch 后过拟合（最终使用 epoch 6 的最佳权重）；文本规范化仍为基础版。详见项目 `docs/model.md`。

## 6. 常见问题

1. **需要 WAV / 想在 SynthV 里试听**：v1.5.1 起客户端只生成 `.svp`，不再提供“生成并渲染”和试听按钮。点“在 SynthV 中打开”，在 SynthV 里选择你已安装的歌声后播放/导出 WAV。若提示“SynthV 正在编辑另一个有未保存更改的工程”，先保存/关闭 SynthV 里的工程再试。
2. **渲染超时 / 找不到 SynthV**：手动启动一次 SynthV，关掉可能出现的“自动恢复 / 导入 / 提示”弹窗，确认 `C:\Program Files\Synthesizer V Studio 2 Pro\synthv-studio.exe` 存在后再试。生成好的 `.svp` 不会丢。
3. **播放没声音**：检查系统默认输出设备；客户端会优先使用 PortAudio 默认设备。也可直接双击 `outputs` 里的 WAV。`sounddevice` 输出设备问题不影响生成/渲染。
4. **换电脑 / 改路径**：编辑 `start_client.cmd` 中 `PYW=...` 指向装了依赖的 `pythonw.exe`；如果没安装依赖，用该 Python 执行 `pip install -r requirements.txt`。
5. **选声库 / 每个用户用不同的歌姬**：客户端不预设、不选择虚拟歌姬。生成的 `.svp` 里 mainRef 和每个 NoteGroup 都是完整一致的中性占位（声库名/后端为空、version `-2`）；SynthV 打开时显示“（未设置默认歌声）/选择歌声…”，点它选择本机已安装/已购买的任何声库即可（有多个时按你想用的选）。选完后 SynthV 会填充并显示声库/版本/语言，音符与语言面板恢复正常；保存工程则会把所选声库写入该文件。测试时使用诗岸 AI 2 仅为了验证，不要求每个用户安装诗岸。
6. **整体音高与曲线缩放的区别**：“整体音高”的中心/缩放/平移会同时改 `notes[].pitch`/`detune` 基准与 `pitchDelta` 曲线，完整轮廓按 `center + scale×(原音高−center) + shift` 变化；曲线区的“音高曲线 pitchDelta（仅曲线）×”只乘 `pitchDelta` 数值，不改基准 MIDI/detune。两者可叠加（曲线最终 ×整体缩放 ×曲线缩放）。完整音高变换按 MIDI/半音对数轴工作，并用整数 cents 的 `detune` 保留分数半音（正版 SynthV 实测采纳）。
7. **觉得默认值不好 / 想对比唱歌与说唱**：取消“说唱模式（rap，推荐）”可切回 singing（系统音素、无 phoneset 属性）；在“曲线导出”区可逐条关闭曲线（例如关掉 pitchDelta、breathiness 或 vibratoEnv）并用 `×` 缩放框调整强度；在“整体音高”区可调中心/缩放/平移；展开“高级参数”可调气声增益、气声中心；“恢复默认”会重置以上全部。rap 与去掉响度后的听感改善来自用户反馈，仍建议 A/B 试听。
8. **TTS 工程文件怎么复用 / 能不能删**：每次生成会自动写 `<名字>.ttsproj.json`，不想要可删（不影响已有 `.svp`/WAV）；下次点“打开 TTS 工程”选它即可恢复设置继续改。它只存输入与选项（含中心/缩放/平移与曲线缩放），不存生成的音符、声库或音频；删除它不会让客户端崩溃。手动改 JSON 时保持 `format`/`version` 不变、`text` 非空，数值会被限制到支持范围（中心 24–96、缩放 0.50–2.00、平移 ±12 半音），格式/版本/非数值错误会在加载时被拒绝并弹出提示。

## 7. 来源与许可

- 客户端沿用 `E:\workspace\model_workspace\nn_singertts` 的训练成果；v2 训练使用 BZNSYP 9,775 条 + LJSpeech（含 Zenodo IPA 对齐）13,045 条；数据集许可说明见项目文档 `docs/dataset.md`、`docs/model.md`。客户端本身不附带数据集。
- 依赖许可证：PySide6（LGPLv3）、Python 包各自许可；SynthV Studio 2 Pro 及用户自行安装的第三方声库均为相应权利人的商业软件/声库，请使用正版授权。客户端不附带任何声库；测试中使用的诗岸 AI 2 仅用于本机验证，不是运行必需项。
- 本客户端不绕过 SynthV 的任何授权或渲染引擎，只负责生成 `.svp` 并驱动本机已安装的正版 SynthV 导出音频。
