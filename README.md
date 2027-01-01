# nn_singerTTS

求star

文字 + 语速 → Synthesizer V Studio 2 / 1 工程。约 127 万参数的本地小模型，CPU 即可运行，解压即用或一行命令启动。

![客户端界面](docs/client_screenshot_contour.png)

## 下载

- **Windows 便携版（推荐）**：[Releases](https://github.com/66760/nn_singerTTS/releases) 下载 `nn_singerTTS-v1.6.3-windows-x64-portable.zip`，解压后运行 `nn_singerTTS/nn_singerTTS.exe`，无需安装 Python。
- **源码**：本仓库或 Release 的 `nn_singerTTS-v1.6.3-source.zip`。需要 Python 3.10：`pip install -r requirements.txt`，然后 `python app.py`。
- 仓库：<https://github.com/66760/nn_singerTTS>

发布包只包含客户端和推理模型，不含训练数据集、训练器、SynthV 软件或任何声库。

## 怎么用

1. 输入中文 / 英文 / 中英混排文本，调整语速。
2. 点 **生成 .svp 工程**（默认文件名 `未命名`）。每次会同时写出 SV2 工程 `.svp` 和 SV1 兼容版 `<名字>_sv1.svp`。
3. 首次使用先点右上角 **设置**，分别选择 SynthV 2 和 SynthV 1 的 `.exe` 位置（初始为空，需要自行定位）。
4. 点 **在 SynthV 2 中打开** 或 **在 SynthV 1 中打开**，在 SynthV 中选择已安装的声库，试听或导出 WAV。

每次生成都会保存同名 `.plan.json` 和 `.ttsproj.json`；后者可用“打开 TTS 工程”载回继续调整。

## 特点

- 右上角“设置”可配置 SynthV 2 / SV1 的 `.exe` 路径；路径只保存在本机，留空时点击打开会提示设置。
- 中文前端：多音字、一/不/三声变调、轻声、句内韵律。
- 所有导出音符 MIDI 固定 `C4 = 60`，音高曲线仍按模型预测的 F0 生成；第一声母默认从约 1.0 s 起音（SV2 补偿后音符块起点会略微后移）。
- SV2 中文多音素音符会做音素提前补偿：首辅音保持在原音节起点附近，相邻音符自动补齐为连续；SV1 保持原始音符时间。
- 曲线首尾保持真实计算值、停顿平滑桥接，不再插入 0 锚点。
- 可选“诗岸 Rap 音高补偿（+55 音分）”；使用其他声库或 singing 模式建议关闭。
- “自动修补音符间小空隙（< 0.05 s）”默认开启，可在界面上关闭以保留模型原始音符时间；对 SV2 和 SV1 工程同时生效。
- SV1 兼容版使用 SynthV 1 的格式 134 和 singing 音符；SV1 不支持 Rap 音符，因此不加诗岸 +55 音分补偿。SV2 工程保持 rap/singing 设置与补偿。
- 客户端不自动渲染或播放音频，声音由 SynthV 和所选声库生成。
- 详细技术文档见 [docs/](docs/)。

## 说明

- 生成的 `.svp` 默认不绑定声库；SynthV 需自行安装并选择声库。
- 词典、音素表等第三方资源版权归各自所有者；详见 [docs/](docs/)。

## 许可

本项目采用 [MIT License](LICENSE)。
