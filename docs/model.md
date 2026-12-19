# 小型韵律模型说明（v2 · 全量数据 GPU 训练）

实现：`src/svspeak/models/prosody.py`、`src/svspeak/train.py`、`src/svspeak/synth.py`。  
v2 默认 checkpoint：`work/checkpoints/prosody_v2.pt`（`svspeak.config.DEFAULT_CHECKPOINT`）。  
总参数量 **1,270,421** = 时长模型 535,345（共享编码器 510,576 + 时长头 24,769）+ 帧解码器 735,076。v1（CPU、8.5 h 数据）为 643,412 参数；v2 数据扩到 35.4 h，模型约翻倍。GPU 训练，CPU 也可推理。

## 1. 任务分解

```text
文本 + 语速
  └─ 前端 (src/svspeak/text)
       ├─ 中文：CC-CEDICT 最长词匹配 → 拼音(带调) → SynthV 音素
       ├─ 英文：CMUdict ARPAbet → SynthV 音素 → 最大音节首切分
       └─ 输出音节序列 Unit(text, phones, tone/stress, word_pos/len, pause_after, lang)

音节序列 ──► UnitEncoder ──► DurationModel ──► 每个音节时长(秒)
                  │  (按真实音节长度 pack，批内 padding 不参与 BiGRU)
                  └─(帧阶段冻结)─► 按预测时长展开为 10 ms 帧
                                    │
                                    ▼
                              FrameDecoder ──► F0(相对说话人中位, MIDI/半音) / voicing / 响度(dB) / 气声代理
                                                  │
                                                  ▼
                              .svp：音符 + 相对 pitchDelta(cents) / breathiness + vibratoEnv=0
                                    （loudness 默认不写；停顿处写 0 锚点）
```

## 2. UnitEncoder + DurationModel（535,345 参数）

* 输入（每音节）：音素嵌入均值、元音核嵌入、语言、声调/重音、词内位置、词长、词边界、停顿等级、句首/句尾标记、`log(语速)`；默认词/音素嵌入 32、语言/声调/位置 8、停顿 4，输入维度 98。
* 编码器：线性投影到 128 维 → 2 层双向 GRU（hidden 128，out 256，dropout 0.12）。v2 用 `pack_padded_sequence` 按真实音节数打包，`is_last` 也用真实长度而不是批内最大长度；v1 的这两处 padding 泄漏已修复。
* 时长头：`Linear(256→96) → GELU → Linear(96→1)`，输出 log 秒数。
* 训练目标：`log(duration) - log(rate)`（rate=1.3 表示加快 30% → 时长除以 1.3）。训练时以 0.5 概率随机采样 `log_rate ∈ [-0.35, 0.35]`，使模型学会语速控制；验证/测试固定 rate=1。
* 训练：AdamW，lr 1.5e-3，weight decay 1e-4，cosine 退火，梯度裁剪 1.0，批大小 64，SmoothL1（β=1.0）。计划 28 epoch；按 dev 选 best checkpoint，dev 在约第 13 epoch 达到平台后提前进入帧阶段（见日志 `work/train_v2.log`）。
* 数据：中文 8,614 + 英文 11,445 条训练句，dev 1,374 条；全量音节数约 20 万+。 

## 3. FrameDecoder（735,076 参数）

* 输入（每 10 ms 帧）：展开后的音节上下文（256 维）+ 当前音素嵌入 32 + 声调 8 + 语言 8 + 5 个标量（音节内进度、音素内进度、是否元音、是否浊音音素、`log_rate`）。
* 网络：1×1 卷积投影到 128 维 → **6 个门控空洞卷积残差块**（kernel 3，膨胀 `[1, 2, 4, 8, 16, 1]`，hidden 128，dropout 0.08，LayerNorm）→ 1×1 卷积输出 4 个头。v2 隐藏宽度由 96 增到 128、块数由 5 增到 6，接收野更大。
* 输出：
  * `f0`：相对该语言 train 中位 F0（MIDI）的半音偏移（MIDI 是对数频率轴；不是线性 Hz）；
  * `voicing_logit`：帧浊音概率；
  * `loud`：相对该句活跃帧均值的 dB（辅助目标，默认不写入 SVP）；
  * `breath_logit`：气声代理 logit（sigmoid → [0,1]）。
* Padding 修复：输入帧在进入卷积前乘 `frame_mask`，每块与输出再乘 mask，避免短句尾部的 padding 激活泄漏到真实帧。
* 训练：时长编码器冻结（只训练 FrameDecoder，加载的单句编码器在帧阶段也使用相同的 pack 逻辑）；教师强制音节/音素对齐帧（来自 `features/*.npz`），不预测时长。批大小 16、`frame_budget=16384` 帧/批、AdamW lr 1.2e-3、weight decay 1e-4、cosine 退火、dropout 0.08。
* 损失（`frame_losses`）：
  * F0：仅标注浊音帧的 SmoothL1（β=0.5 半音），权重 1.0；
  * voicing：BCE，权重 0.12；
  * 响度：SmoothL1（β=1.5 dB），权重 **0.04**（v1 为 0.15；v2 不导出响度曲线，只做轻量辅助）；
  * 气声：BCE，权重 0.08。
* Dev 选优分数：`f0_rmse_cents/100 + 0.1*loud_mae_db + 0.8*breath_mae + 0.5*(1-voicing_f1)`（响度权重由 0.35 降为 0.1）。
* 帧模型只覆盖音节/音素有声段；停顿在合成阶段按标点等级插入（逗号 0.14 s、分句 0.28 s、句末 0.45 s，随语速缩放）。训练数据中**没有停顿帧**。

## 4. 推理与导出（`ProsodyModel.predict`）

1. `plan_text` 生成音节序列。
2. 时长模型一次前向得到所有音节时长，裁剪 `[0.075, 1.1] s`，按 `pause_after` 与语速排时间轴。
3. 每个音节按固定权重（元音 1.0、滑音 0.35、韵尾 0.55、声母 0.6）生成音素边界（训练时使用真实音素时长对齐）。
4. 帧解码器输出整句 10 ms 曲线；每个音节的音符音高 = 该音节浊音概率 > 0.5 的帧 F0 中位数（四舍五入到 MIDI）。
5. 写 `.svp`：每音节一个音符（`pitch` = 四舍五入中位 F0），`pitchDelta = (f0_midi - pitch) * 100`，即**叠加在 MIDI 音符上的相对 cents**；音乐音高按指数关系 `f = 440 * 2 ** ((pitch + detune/100 + pitchDelta/100 - 69)/12)` 计算，F0 回归也是在对数频率/MIDI 轴上做的，不会把绝对 Hz 写进曲线叠加。`breathiness = clip((proxy - 0.30) * 1.25, -0.9, 0.9)`；`vibratoEnv=0`（只在首音符起点到末音符终点之间）关闭自动颤音。
6. `loudness` **默认不导出**：SynthV 声库本身按音符/音素/力度计算音量动态，再叠加模型响度曲线会重复计算，试听反馈去掉后更自然。保留帧级预测用于分析与可选实验；设置 `include_loudness=True`（CLI `--write-loudness`，客户端高级参数中的实验勾选框）才写入。
7. 静音/停顿处理：导出把每条曲线限制在音符内部；间隔 >30 ms 的相邻音符在两端各写 4 个 0 锚点（`+1/+4 ms` 与 `-4/-1 ms`，pitchDelta/breathiness/loudness 各自的 0 值），避免 cubic 插值把音高/气声/响度拖过停顿；首音符前与末音符后不写点。数据集本身没有停顿帧，这一修复解决的是导出插值造成的“静音区也有变化曲线”。
8. **v2 默认写说唱（rap）音符 + 单音轨多语言**（依据用户提供的 `outputs/说唱模式和多语言.svp`）：`synth_to_svp`/`speak`/CLI/GUI 默认 `musical_type="rap"`，音符写 `musicalType: "rap"`、`attributes.phoneset: "xsampa"`，音素按语言用 `phoneme-table.tsv` 从系统音素映射到 X-SAMPA（`l ih s → l I s`、`t uw → th u`、`x i → s\ i`、`h ua -n → x ua :n`）。混排项目在同一个 NoteGroup 内给非默认语言音符写 `attributes.languageOverride`（英语 `english`、中文 `mandarin`），不再需要按语言另开音轨；纯英文项目仍用 group `languageOverride: "english"`。可用 `musical_type="singing"` 切回原来的唱歌音符/系统音素格式。

## 5. 数据与训练配置

* 中文：BZNSYP，**全量 9,775 条 / 11.58 h**（train 8,614 / dev 579 / test 582），9,775 个特征文件。
* 英文：LJSpeech + Zenodo IPA，**全量 13,045 条 / 23.81 h**（train 11,445 / dev 795 / test 805），13,045 个特征文件；可用 13,084 条，39 条被跳过。
* 合计 **22,820 条 / 35.4 h** 特征；相比 v1（5,000 条中文 + 1,353 条英文，约 8.5 h），数据量约 **4.2×**。
* F0 偏移（train 中位 MIDI，`work/features/stats.json`）：中文 **58.734**（243.18 Hz；2,816,180 浊音帧），英文 **55.583**（202.72 Hz；5,988,478 浊音帧）。
* 特征：10 ms，F0 来自 WORLD Harvest；响度/气声定义见 `dataset.md`。帧只覆盖音节内部，无停顿帧（各抽 800 条：`loud_db<-45 dB` 仅中文 0.44% / 英文 0.05%）。
* 设备：Tesla V100-SXM2-16GB（CUDA 12.1，torch 2.5.1+cu121）；训练日志 `work/train_v2.log`、`work/train_v2_frame.log`；checkpoint `work/checkpoints/prosody_v2.pt`。

## 6. 实测结果（v2，全量数据、V100）

训练日志：`work/train_v2.log`（时长，实际到第 13 epoch 提前停止，最佳 dev 在第 13 epoch，约 7 min）、`work/train_v2_frame.log`（帧，计划 18 epoch，最佳 dev 在第 6 epoch，之后过拟合，最终 checkpoint 使用 epoch 6 的 decoder；checkpoint 内 `trained_seconds=2129.1` 只计帧阶段，约 35.5 min）。两阶段合计约 43 min。评估文件：`work/checkpoints/prosody_v2.eval.json`、`work/checkpoints/f0_diagnostics.json`。

> 中途保存 hook 说明：训练过程中发现 `on_frame_best` 没有把训练中的 decoder 放进 holder，导致中途 best checkpoint 会序列化随机 decoder（v1 也有此问题，最终保存不受影响）；已修复 `scripts/train_small.py`，本最终模型来自训练结束后的 best decoder 保存。

### 6.1 时长模型（dev / test）

| 数据 | 时长 MAE（中位） | 相对 MAE | log-Huber |
|---|---|---|---|
| dev 全部（30,441 音节） | 28.96 ms（19.44 ms） | 13.8% | 0.0180 |
| dev 中文（9,396） | 20.29 ms（16.41 ms） | 10.0% | 0.0082 |
| dev 英文（21,045） | 32.84 ms（21.37 ms） | 15.5% | 0.0224 |
| test 中文（9,572） | 20.45 ms（16.75 ms） | 10.1% | 0.0084 |
| test 英文（21,668） | 33.21 ms（21.57 ms） | 15.5% | 0.0224 |
| test 全部（31,240） | 29.30 ms（19.79 ms） | 13.8% | 0.0181 |

语速控制（test 前 400 句，模型实际预测总时长的比值）：

| 语速 rate | 0.75 | 0.90 | 1.00 | 1.10 | 1.30 |
|---|---|---|---|---|---|
| 预测总时长相对 rate=1 比值 | 1.346 | 1.116 | 1.000 | 0.907 | 0.768 |
| 理想 1/rate | 1.333 | 1.111 | 1.000 | 0.909 | 0.769 |

语速控制误差约 1% 以内，说明 log-rate 条件增强有效。

### 6.2 帧模型（dev / test，对比原始 10 ms 声学目标）

| 数据 | F0 RMSE / MAE（音分） | 响度 MAE（dB） | 气声代理 MAE | voicing F1 / 准确率 |
|---|---|---|---|---|
| dev 全部（669,460 帧） | 325.0 / 245.0 | 3.29 | 0.148 | 0.959 / 0.925 |
| dev 中文（198,306 帧） | 243.1 / 176.0 | 2.52 | 0.156 | 0.982 / 0.965 |
| dev 英文（471,154 帧） | 356.3 / 276.7 | 3.61 | 0.144 | 0.949 / 0.908 |
| test 全部（690,863 帧） | 322.6 / 243.2 | 3.29 | 0.147 | 0.959 / 0.925 |
| test 中文（201,937 帧） | 241.1 / 174.0 | 2.55 | 0.157 | 0.982 / 0.965 |
| test 英文（488,926 帧） | 353.3 / 274.4 | 3.59 | 0.144 | 0.949 / 0.909 |

**如何读 F0 指标**：这是纯文本到 F0 的预测，没有输入原声；目标里包含大量不可从文本恢复的微观语调与 Harvest 估计噪声。与“永远预测说话人 train 中位 F0”的常数基线比较（test，只统计浊音帧）：

| 语言 | 模型 F0 RMSE | 常数基线 RMSE | 相对基线降低 | Pearson r | 预测/目标标准差（音分） |
|---|---|---|---|---|---|
| 中文 | 241.1 c | 406.3 c | 40.7% | **0.807** | 354.2 / 406.3 |
| 英文 | 353.3 c | 413.5 c | 14.6% | **0.526** | 255.1 / 412.8 |

与同语言 v1 相比（不同测试集规模，旧数字仅作量级参考）：中文 F0 RMSE 251.1→241.1、r 0.794→0.807；英文 RMSE 389.8→353.3、r 0.437→0.526。英文仍有较大提升空间，但 4.2× 数据 + 更大模型 + padding 修复带来了可见改进。

### 6.3 合成 .svp 在正版 SynthV 2.3.1 中的渲染验收

`scripts/generate_demos.py` 生成 6 个示例工程（v2 默认不写 loudness、使用 rap 模式 + 多语言覆盖）；用 `client.worker.render_with_synthv`（与客户端同一自动化）驱动正版 SynthV 2.3.1（诗岸 AI 2）导出 WAV，并用 `scripts/verify_render.py` 对比“模型预测 F0”与“SynthV 导出音频的 WORLD F0”。先在 **singing** 模式下验证（切回系统的 R3 唱歌合成）：

| 示例（singing 模式） | 语速 | 计划总时长 | WAV 时长 | 有声时长 | F0 相关 r | F0 中位绝对误差 | F0 MAE / RMSE | 浊音覆盖率 |
|---|---|---|---|---|---|---|---|---|
| `demo_zh_normal` | 1.0 | 4.966 s | 5.035 s | 3.234 s | 0.882 | 25.7 c | 73.3 / 172.7 c | 100% |
| `demo_zh_fast` | 1.3 | 3.951 s | 4.011 s | 2.487 s | 0.924 | 29.0 c | 60.8 / 106.7 c | 100% |
| `demo_en_normal` | 1.0 | 6.692 s | 7.083 s | 4.612 s | 0.915 | 18.0 c | 47.5 / 92.0 c | 100% |
| `demo_mixed` | 1.0 | 4.273 s | 4.523 s | 2.647 s | 0.803 | 40.2 c | 123.3 / 220.4 c | 100% |

随后切到 **v2 默认的 rap 模式**（`musicalType: "rap"` + X-SAMPA + 多语言覆盖）渲染同一批工程：

| 示例（rap 模式，当前默认） | 计划总时长 | WAV 时长 | 有声时长 | F0 相关 r | F0 中位绝对误差 | F0 MAE / RMSE | 浊音覆盖率 |
|---|---|---|---|---|---|---|---|
| `demo_zh_normal` | 4.966 s | 5.035 s | 3.211 s | 0.935 | 82.1 c | 102.9 / 134.8 c | 100% |
| `demo_zh_fast` | 3.951 s | 4.011 s | 2.482 s | 0.913 | 89.2 c | 106.0 / 132.8 c | 99.3% |
| `demo_en_normal` | 6.692 s | 7.083 s | 4.667 s | 0.882 | 83.5 c | 109.3 / 146.4 c | 99.6% |
| `demo_mixed` | 4.273 s | 4.523 s | 2.953 s | 0.916 | 88.9 c | 121.7 / 160.7 c | 99.4% |

* 对齐最佳全局偏移均为 -5 ms（10 ms 模型帧中心与 5 ms 渲染帧网格的半帧差）。
* 计划时长含句首/停顿/句尾；SynthV 渲染会按自身气口与辅音前导增减。
* **rap 与 singing 的差别**：在 SynthV 的 rap 模式下，引擎自身会对说话/说唱语调建模，对我们写入的 `pitchDelta` 跟随得比唱歌模式“松”——相关系数仍为 0.88–0.94，但中位绝对误差由 18–40 c 增至 82–89 c，有声时长也不同，说明它启用了另一套合成行为（不是相同音频加标签）。用户试听反馈是 **rap 模式 TTS 效果更好**；它更贴近自然说话，代价是逐帧音高轨迹不再像 singing 模式那样严格等于模型曲线。生成器默认仍保留模型 `pitchDelta`；参考文件 `outputs/说唱模式和多语言.svp` 的 pitchDelta 已被用户清到只剩边界点（基本为 0）。
* 英文 singing 模式渲染验证相比 v1 明显改善：r 0.828→0.915、F0 中位绝对误差 17.8→18.0 c、MAE 57.3→47.5 c、RMSE 137.7→92.0 c；中文短句因 v2 预测更短、停顿更少，逐帧指标略低（中位绝对误差 20.5→25.7 c），但测试集整句 F0 指标是改善的。
* 写出的 `.svp` 里 `loudness` 曲线点数为 0；`pitchDelta`/`breathiness` 在音符间隙内只包含值为 0 的锚点，音符外点数为 0（程序化检查；rap 工程的音符带 `phoneset: "xsampa"`，英文音符带 `languageOverride: "english"`，中文默认音符不带，与用户参考文件一致）。
* 指标基于客观声学测量，**未做主观听感/MOS 评测**；rap 模式与去掉响度后的实际听感改善来自用户反馈，仍建议继续人工试听确认。

### 6.4 v1 vs v2 同一测试集对比

用旧 checkpoint（v1，仅用 5,000 条中文 + 1,353 条英文训练）在同一份扩展测试集上重新评估（`work/checkpoints/prosody_small_newtest.eval.json`）：

| 指标 | v1（旧） | v2（全量） | 变化 |
|---|---|---|---|
| 时长 MAE 中文 / 英文 / 全部 | 22.16 / 42.91 / 36.55 ms | **20.45 / 33.21 / 29.30 ms** | -7.7% / -22.6% / -19.8% |
| F0 RMSE 中文 / 英文 / 全部 | 250.01 / 376.60 / 342.30 c | **241.13 / 353.26 / 322.62 c** | -3.6% / -6.2% / -5.7% |
| F0 MAE 中文 / 英文 / 全部 | 183.67 / 298.50 / 262.80 c | **173.97 / 274.39 / 243.20 c** | -5.3% / -8.1% / -7.5% |
| 响度 MAE / 气声 MAE / voicing F1（test 全部） | 3.42 dB / 0.150 / 0.96 | **3.29 dB / 0.147 / 0.959** | 基本持平或略好 |
| 评估帧数（test 全部） | 690,863 | 690,863 | 同一测试集 |
| F0 r 中文 / 英文（`f0_diagnostics`） | 0.790 / 0.438 | **0.807 / 0.526** | +0.017 / +0.088 |

v2 在时长（尤其英文）和 F0 上均优于 v1；模型容量翻倍 + 全量 35.4 h 数据 + padding/打包修复带来了稳定但有限的 F0 改善。由于英文语音 F0 变化与文本的对应本来就弱（无重音标注、句内语义不可见），英文 F0 r 只从约 0.44 提到 0.526，仍是主要短板。

## 7. 复现命令

```powershell
$env:PYTHONPATH = "E:\workspace\model_workspace\nn_singertts\src"
$py = "E:\workspace\model_workspace\nnsinger\.venv\Scripts\python.exe"
& $py scripts\prepare_data.py --rebuild-en --en-seconds 0
& $py scripts\extract_features.py --workers 14 --zh-limit 0 --langs zh,en
& $py scripts\train_small.py --out work\checkpoints\prosody_v2.pt --device cuda
& $py scripts\evaluate_checkpoint.py --checkpoint work\checkpoints\prosody_v2.pt
& $py scripts\f0_diagnostics.py --checkpoint work\checkpoints\prosody_v2.pt
& $py scripts\generate_demos.py
& $py tools\render_svp.py --svp outputs\demo_zh_normal.svp --out-dir outputs --name demo_zh_normal
& $py scripts\verify_render.py --text "你好，世界！今天天气真不错，我们出去走走吧。" --rate 1.0 --wav outputs\demo_zh_normal_MixDown.wav --plot outputs\demo_zh_normal_f0_check.png
```
