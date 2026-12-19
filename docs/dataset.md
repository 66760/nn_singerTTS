# 数据集与特征说明

## 1. 中文：BZNSYP（标贝中文）

* 位置：`database/BZNSYP`
* 内容：`Wave/` 10,000 条 48 kHz/16-bit 单声道 WAV（约 12 h）；`PhoneLabeling/` 对应 10,000 个音素边界 `.interval`；`ProsodyLabeling/000001-010000.txt` 提供文本、拼音与韵律边界（`#1`–`#4`）。
* 读取：`src/svspeak/data/bznsyp.py`
  * BZNSYP 的 `.interval` 标注是**拼音式声韵母**（如 `k a2`、`uai4`、`uen1`），不是 SynthV 内部音素；本读取器只把标注用于**音节边界和时长**，模型输入音素统一由 `mandarin-dict.txt` 的拼音→SynthV 音素映射得到（如 `wai4 → w ai?` 实际为 `w ua -i`）。
  * 拼音以 `y/w` 开头时，BZNSYP 标注省略声母，读取器已按此规则对齐；声调变调差异不影响边界。
  * 2.25% 的句子（225/10,000）因文本字数与拼音音节数不一致（儿化合并、数字等）被跳过。
* 结果：保留 **9,775 条 / 11.58 h**；按 utterance id 的 MD5 确定性划分 train 8,614 / dev 579 / test 582（88/6/6）。
* 特征提取：GPU 扩展训练使用**全量 9,775 条**（`work/features/zh` 9,775 个 npz；不再使用 5,000 条子集）。

## 2. 英文：LJSpeech + LJ Speech – Aligned IPA Transcriptions

* 音频：**LJSpeech-1.1**（public domain，13,100 条 22.05 kHz WAV，24 h；`database/LJSpeech_IPA/LJSpeech-1.1/`）。音频由用户下载。
* 标注：**LJ Speech - Aligned IPA transcriptions**（Zenodo DOI [10.5281/zenodo.7499098](https://doi.org/10.5281/zenodo.7499098)，MIT；Stefan Taubert）。`grids.zip` 解压出 13,100 个 TextGrid，每个含 `words` / `phonemes` / `transcription` 三层。`phonemes` 层带重音符号（ˈ ˌ）和时长符号（˘ ˑ ː），本读取器剥掉这些符号并映射为 SynthV 英文音素。
* 读取：`src/svspeak/data/ljspeech.py`
  * GPU 扩展训练改为**全量使用**（`LJSPEECH_SUBSET_SECONDS=0`，不再按 2.5 h 截断）；音频和 13,100 个 TextGrid 原样保留在 `database/LJSpeech_IPA`，未修改。
  * 词边界来自 `words` 层；每个词内按 IPA 元音核与最大音节首原则切分音节（与推理端共用 `syllabify_phones`）。
  * 可用音频/标注 **13,084 条 = 23.89 h**，经对齐与音素映射后保留 **13,045 条 / 23.81 h**（39 条被跳过）；划分 train 11,445 / dev 795 / test 805。
* 标注符号特例：`ər/ɚ/ɝ/ɜr` 统一为 SynthV `er`；`ɔr/ɛr/ɪr/ʊr/ʌr` 拆为“元音 + r”；`ɡ`→`g`、`ɹ`→`r`、`ɫ`→`l`、`ʔ`→`q`、`ɾ`→`dx`；`SIL0/1/2/3` 与 `—` 丢弃。

## 3. 声学特征（10 ms 帧）

实现：`src/svspeak/data/features.py`；每个句子保存一个 `work/features/<lang>/<id>.npz`。

| 目标 | 提取方式 | 说明 |
|---|---|---|
| F0 | WORLD Harvest，`f0_floor=65 Hz, f0_ceil=600 Hz, frame_period=10 ms` | 浊音帧给 MIDI；围绕句内中位数折叠八度离群；训练目标为 `MIDI - 说话人偏移` |
| 浊音 | Harvest `f0 > 0` 且 RMS > -55 dBFS | 作为 F0 损失掩码与 voicing 头监督 |
| 响度 | 25 ms 窗 RMS dB，减去该句活跃帧均值 | 目标为相对 dB；SynthV `loudness` 直接用 dB |
| 气声代理 | 300–5000 Hz 功率谱平坦度 flatness → `clip((log10(flat)+2.2)/1.8, 0, 1)` | **声学代理**，不是听感标签；元音偏低、清辅音/气声偏高 |

数据统计（`work/features/stats.json`，仅用 train split；全量 22,820 个特征文件）：

| 语言 | 训练集语料 | 说话人 F0 中位（train） | 浊音/非静音情况（各抽 800 条） |
|---|---|---|---|
| 中文 zh | 9,775 条 / 11.58 h（train 8,614） | MIDI 58.73 ≈ **243.2 Hz**（2,816,180 个浊音帧） | 浊音帧 95.2%，非浊音帧 4.8%，`loud_db < -45` 仅 0.44% |
| 英文 en | 13,045 条 / 23.81 h（train 11,445） | MIDI 55.58 ≈ **202.7 Hz**（5,988,478 个浊音帧） | 浊音帧 87.5%，非浊音帧 12.5%，`loud_db < -45` 仅 0.05% |

音节时长分布（全量抽样）：中文中位 0.206 s；英文中位 0.200 s。中文 `loud_db < -45` 的 0.44% 是音节边界附近的清音/闭合帧，不是句间静音。

### 帧与停顿的拼接约定

训练帧是**按音节拼接的**（跳过停顿/静音）：每个音节产生 `max(1, round(duration/0.01))` 帧，帧在音节内均匀分布；音节内音素按实际时长（中文/英文标注）分配到各帧。训练好的帧模型只预测“有声段”的曲线，推理时再按预测时长与规则停顿把各音节曲线放回时间轴。这样避免了在静音帧上浪费模型容量，也无需训练停顿检测。

**“没说话的地方也有曲线”的排查结论**：

* 数据集本身**没有**停顿帧。按音节拼接意味着 `frame_unit` 只覆盖音节区间；各抽 800 条特征（中文 277,638 帧、英文 479,748 帧）中，`loud_db < -45 dB` 的近似静音帧仅占 0.44%（中文）/0.05%（英文），且这些是音节边界附近的清音/闭合帧，不是句间静音。
* SynthV 里看到停顿/句首句尾也有高低变化的曲线，是**导出时的曲线点插值**：参数曲线在相邻控制点之间做 cubic 插值；若只在音节内有帧点，SynthV 会把前一个音节的最后一个值与后一个音节的第一个值跨停顿连起来。声码器不会在真静音处发声，但曲线画面上会出现“静音区有曲线”。
* 修复：导出时把 `pitchDelta` / `breathiness`（以及可选 `loudness`）限制在音符内部，并在 >30 ms 的停顿两端写 `0` 锚点；首音符之前、末音符之后不写点。`tests/test_model.py` 会检查生成 SVP 中停顿区间内的曲线点全部为 0，`tests` 里的 `add_gap_anchors` 单测覆盖同一逻辑。另外，`loudness` 默认不导出（SynthV 自带动态），只有显式开启才写。

## 4. 资源与许可

* 随包复制的字典（`src/svspeak/resources/`）：
  * `cmudict-07b.txt`：CMUdict 0.07b，取自本机 SynthV `clf-data2`，CMU 类 BSD 许可。
  * `phoneme-table.tsv`、`mandarin-dict.txt`：SynthV 自带音素表 / 拼音→音素表（用于音素名对齐）。
  * `cedict.txt`：CC-CEDICT（CC BY-SA 3.0），用于中文最长词匹配消歧。
* BZNSYP 仅用于研究/非商用；LJSpeech 为公有领域；Zenodo IPA 标注为 MIT。再分发模型/数据前请按各自许可确认。
