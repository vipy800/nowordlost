# 一字不落 · NoWordLost

Windows 上开箱即用的本地离线音视频转字幕工具。批量导入，自动识别、智能断句、可选双语翻译、说话人分离，输出 SRT / VTT / ASS / Markdown / JSON，也能把字幕直接压进视频。

Audio & video to subtitles, fully offline on Windows — batch transcription, smart line breaking, optional bilingual translation, and speaker diarization. No cloud, no account, no upload.

![platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6)
![python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-3776AB)
![offline](https://img.shields.io/badge/offline-100%25-3DDC97)
![license](https://img.shields.io/badge/license-MIT-green)

**简体中文** ｜ [English](#english)

## 目录

- [下载](#下载) · [它解决什么问题](#它解决什么问题) · [功能](#功能) · [怎么选配置](#怎么选配置)
- [界面](#界面) · [从源码运行](#从源码运行) · [命令行](#命令行) · [目录结构](#目录结构)
- [配置项](#配置项) · [调参建议](#调参建议) · [常见问题](#常见问题) · [技术实现](#技术实现) · [已知限制](#已知限制) · [English](#english)

## 下载

Windows 10/11 64 位，解压即用，**不需要安装 Python、CUDA Toolkit 或任何依赖**——包内已带便携运行时和 large-v3 模型（约 3.1 GB）。

- **夸克网盘**：<https://pan.quark.cn/s/8f58fd4c32d6>
- **迅雷网盘**：<https://pan.xunlei.com/s/VP8Ipwiy0-bYoTObQ6tqcRRKA1?pwd=d8k9>　提取码 `d8k9`

解压到固定目录（别在压缩包里直接双击），双击 `启动.bat` 就能用：有 N 卡自动走 GPU，没有就自动切 CPU + int8。想确认环境状态，双击 `自检.bat`，它会逐项检查 Python、依赖、ffmpeg、模型、显卡。

![主界面](docs/screen-night.png)

## 它解决什么问题

现成的转字幕工具大致分两类：在线的要上传、要登录、按时长收费；离线的要么只会"语音转文字"这一件事，长句一刀切、没有断句、没有说话人、界面上世纪。一字不落把这条链路上真正影响可用性的几件事做完：**断句、说话人、批量、失败可恢复**。

- **纯本地**：音频视频不出本机，断网可用（只有下载模型时需要一次网络）。
- **断句像人写的**：按标点、显示宽度、时长、停顿四个维度重排，不会把"产品发布会"切成"产／品发布会"。
- **知道谁在说话**：本地声纹聚类，自动标注「说话人1/2」，另出一份按人合并的对话稿。
- **批量不卡界面**：任务队列 + 实时字幕预览 + 单文件进度 + 中途停止 + 失败重试。
- **不挑机器**：有 N 卡走 GPU float16，没有就自动切 CPU int8，不会甩一个红色报错给你。
- **能改**：纯 Python 源码，没有加密打包，模块边界清楚。

## 功能

**识别**
- faster-whisper（CTranslate2）后端，支持 large-v3-turbo / large-v3 / medium / small
- 30+ 种语言可选 + 自动检测，中文识别默认简体输出
- VAD 静音过滤、词级时间戳、热词／领域提示、beam 搜索宽度可调
- 模型可下载、可导入本地目录、可删除，多模型共存随时切换

**字幕**
- 四维断句：标点优先级、中文按显示宽度、单条最长时长、语义停顿
- 繁转简、术语替换（`人工智能=>AI`，每行一条）、半角标点归一化
- 输出 TXT / SRT / VTT / ASS / Markdown / JSON（含词级时间戳与说话人字段）
- 可选把 SRT 烧录进视频，输出 `*_字幕版.mp4`（需 ffmpeg）

**翻译（可选）**
- 任意 OpenAI 兼容接口：硅基流动、DeepSeek、智谱、本地 vLLM 都行
- 双行字幕（原文 + 译文）或只留译文；说话人前缀不参与翻译

**说话人分离（可选，默认关闭）**
- pyannote segmentation + 3D-Speaker 中文声纹 + sherpa-onnx，纯 CPU，不需要 HuggingFace token
- 自动判断人数，也可固定 2–6 人；聚类阈值可调
- 字幕行自动加「说话人N：」，同时输出 `*_对话稿.txt`

**交互**
- 拖拽导入文件或整个文件夹，17 种音视频格式
- 夜航 / 便当两套皮肤，无边框窗口，实时字幕面板，运行日志
- 快捷键：`Ctrl+O` 添加文件、`Ctrl+Enter` 开始、`F5` 换肤、`Esc` 停止

## 怎么选配置

不想逐项调参，按自己的场景对号入座，改完点「保存设置」：

| 你要的结果 | 推荐设置 |
| --- | --- |
| 只要一份文字稿 | 输出格式只勾 `TXT`；不用管字幕参数 |
| 字幕导入剪映 / PR | 勾 `SRT`（或 `ASS` 保留样式），每行 14–18 字，单条最长 4–6 秒 |
| 会议、访谈要分清谁在说 | 打开「启用说话人分离」，人数留「自动判断」，勾「说话人前缀」，会额外输出 `*_对话稿.txt` |
| 中英双语字幕 | 勾「启用翻译」，输出方式选「原文 + 译文（双行）」；接口用硅基流动，设置页有注册按钮 |
| 课程、讲座整理成笔记 | 勾 `SRT` + `MD`，「热词提示」里填人名、公司名、专业术语 |
| 直接把字幕烧进视频 | 勾「生成压制字幕的视频」（需 ffmpeg），输出 `*_字幕版.mp4` |
| 老机器 / 没独显 | 计算精度改 `int8`，模型换 `medium` 或 `large-v3-turbo` |
| 服务器 / 定时批处理 | 走命令行，见 [命令行](#命令行) |

## 界面

| 任务队列与实时字幕 | 说话人分离设置 |
| --- | --- |
| ![任务](docs/screen-tasks.png) | ![分离](docs/screen-diarize.png) |

| 模型管理 | 便当皮肤 |
| --- | --- |
| ![模型](docs/screen-models.png) | ![便当](docs/screen-bento.png) |

## 从源码运行

已经下载了上面的免安装包就不用看这节，直接双击 `启动.bat`。

```bash
git clone https://github.com/vipy800/nowordlost.git
cd nowordlost
python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
python main.py
```

要求 Python 3.10–3.12（3.12 实测最稳）。Windows 上也可以直接双击 `安装依赖.bat`，它会自动找 Python、镜像失败自动回退、最后跑一遍自检。

### 模型放哪里

程序不绑定模型，`models/` 下每个子目录放一个 faster-whisper 模型即可（需含 `model.bin`、`config.json`、`tokenizer.json`、`vocabulary.txt`）。

| 模型 | 大小 | 来源 |
| --- | --- | --- |
| large-v3 | 2.9 GB | [Systran/faster-whisper-large-v3](https://huggingface.co/Systran/faster-whisper-large-v3) |
| large-v3-turbo | 1.6 GB | [deepdml/faster-whisper-large-v3-turbo-ct2](https://huggingface.co/deepdml/faster-whisper-large-v3-turbo-ct2) |
| 说话人分离 | 117 MB | 程序「模型」页一键下载，或从 [ModelScope](https://modelscope.cn/models/himyworld/videotrans) 取 `seg_model.onnx` 与 `3dspeaker_speech_eres2net_large_sv_zh-cn_3dspeaker_16k.onnx` 放进 `models/speaker/` |

国内直连 HuggingFace 慢时，程序默认走 `hf-mirror.com`；也可以在「模型」页点「导入本地模型」，把已经下好的目录指过去。

## 命令行

适合服务器、批处理和定时任务，GUI 与 CLI 共用同一套参数和配置。

```bash
python main.py --cli <输入路径...> [选项]

-o, --out            输出目录
-m, --model          模型目录（默认自动选 models 下最优模型）
-l, --lang           识别语言，默认 zh，auto 自动检测
-d, --device         cuda / cpu
-c, --compute-type   float16 / int8 / float32
-b, --beam           beam size，默认 5
-f, --formats        srt txt vtt ass md json（可多选）
--max-chars          单行字数上限，默认 18
--max-duration       单条字幕最长秒数，默认 6
--no-vad             关闭静音过滤
--vad-ms             静音判定毫秒，默认 500
--prompt             热词 / 领域提示
--no-words           关闭词级时间戳
--burn               把字幕压进视频
--translate          启用翻译（读 config.json 的接口配置）
--diarize            启用说话人分离
--speakers N         指定人数，0 = 自动
--diar-threshold     聚类阈值，默认 0.5
--no-speaker-prefix  字幕不加「说话人N：」前缀
--save-settings      把本次参数写回 config.json
--doctor             打印环境自检报告
```

例：整个目录跑一遍，出 SRT 和 TXT，带说话人分离

```bash
python main.py --cli "D:\课程\第03讲" -f srt txt --lang zh --diarize
```

## 目录结构

```
nowordlost/
├─ main.py                 # 入口：GUI / --cli / --doctor / --shot
├─ app/
│  ├─ config.py            # 配置与默认参数
│  ├─ engine.py            # faster-whisper 封装（懒加载、GPU→CPU 回退）
│  ├─ segmenter.py         # 断句、繁简、术语替换、标点归一
│  ├─ diarize.py           # 说话人分离：分割 + 声纹聚类 + 对话稿
│  ├─ translator.py        # OpenAI 兼容翻译
│  ├─ formats.py           # TXT/SRT/VTT/ASS/MD/JSON 写出
│  ├─ media.py             # 扫描、时长、ffmpeg 压制、音频解码
│  ├─ models.py            # 模型下载 / 删除 / 校验
│  ├─ pipeline.py          # 单文件流水线
│  ├─ runtime_env.py       # CUDA DLL 注册 + 环境自检
│  ├─ cli.py               # 命令行
│  └─ ui/                  # PySide6 界面（skins / widgets / main_window）
├─ models/                 # 模型（不入库）
├─ runtime/                # 便携 Python（仅免安装包附带）
├─ output/                 # 默认输出
└─ docs/                   # 截图
```

## 配置项

图形界面里改完保存即可，配置文件是根目录的 `config.json`。常改的几个：

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `model_dir` | 自动 | 模型目录，留空自动挑 |
| `device` / `compute_type` | `cuda` / `float16` | 无 N 卡会自动改成 `cpu` / `int8` |
| `language` | `zh` | `auto` 为自动检测 |
| `max_chars` | `18` | 中文单行字数上限 |
| `out_formats` | `["txt","srt","vtt","json"]` | 输出格式 |
| `diarize_enabled` | `false` | 「谁在说话」总开关 |
| `diarize_max_speakers` | `0` | 0 = 自动判断人数 |
| `diarize_threshold` | `0.5` | 越小越容易分出更多人 |
| `translate_base_url` / `translate_model` | 硅基流动 / Qwen3-8B | 任意 OpenAI 兼容接口 |

## 调参建议

- **速度优先**：large-v3-turbo + `float16`，VAD 开，beam 5。
- **准确率优先**：large-v3 + `float16`，beam 8，把人名、公司名、专业词写进「热词提示」。
- **显存不足**：`int8`，或换 medium / small。
- **字幕太长或太碎**：调「每行字数」（中文 14–18，英文 30–40）与「单条最长」。
- **出现重复句**：确认「结合前文」是关闭状态。
- **只分出 1 个说话人**：阈值降到 0.40–0.45，或直接指定人数。
- **一个人被拆成好几个**：阈值提到 0.55–0.65。

## 常见问题

**没有 N 卡能用吗？**
能。启动时检测不到 CUDA 会自动切 CPU + int8 并写回配置，速度约为 GPU 的 1/3 到 1/5。

**提示缺少 VCRUNTIME140.dll / api-ms-win-crt**
装一次 [Microsoft Visual C++ 2015–2022 运行库（x64）](https://aka.ms/vs/17/release/vc_redist.x64.exe)。免安装包里的 `runtime` 已自带该 DLL。

**字幕压制失败**
需要 ffmpeg。把 `ffmpeg.exe` 放到程序根目录或加入 PATH；识别本身不依赖 ffmpeg。

**翻译没生效**
设置里要同时填接口地址、API Key、模型名，并勾选「启用翻译」；只填 Key 不勾选不会触发。

**翻译要用谁家的 API Key？**
不用 Key 也能用——识别、断句、说话人分离全部本地。只有「双语翻译」需要，且任何兼容 OpenAI `chat/completions` 的服务都行：硅基流动、DeepSeek、智谱、阿里百炼、Moonshot、OpenAI，或者本机跑的 Ollama / LM Studio / vLLM（本地部署不用真 Key，随便填一个字符即可）。地址填到 `/v1`、`/v4` 或完整的 `/chat/completions` 都能识别：

| 服务 | 接口地址 | 模型名示例 |
| --- | --- | --- |
| 硅基流动 | `https://api.siliconflow.cn/v1` | `Qwen/Qwen3-8B` |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| 智谱 | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` |
| 阿里百炼 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| 本地 Ollama | `http://127.0.0.1:11434/v1` | `qwen2.5:7b` |

选模型只有一个要求：能稳定按「JSON 字符串数组」返回、条数不增不减。小模型偶尔不听话，程序会重试一次，仍失败就保留原文、不中断任务。Key 以明文存在 `config.json` 里，分享整个文件夹前记得清空或删掉该文件。

设置页翻译卡片底部有「还没有 Key？」两个按钮，点一下直接打开硅基流动 / 智谱的注册页，返回后把 Key 粘进去、勾选「启用翻译」即可；如果接口地址还停在别家，程序会自动帮你换好。

**分离模型下载失败**
手动下 `seg_model.onnx` 和 `3dspeaker_eres2net_large_zh.onnx` 放进 `models/speaker/` 后重启，设置页会显示「分离引擎就绪」。

## 技术实现

- 识别：`faster-whisper 1.2` + CTranslate2 4.9，模型常驻内存，同一批文件只加载一次；`cuda → cpu`、`float16 → int8` 均有自动回退。
- 断句：基于词级时间戳重建，遇到字数上限时先向前看几个字，若即将出现标点就多等一步，避免从词中间切开。
- 分离：`sherpa-onnx` 加载 pyannote segmentation-3.0（ONNX）做语音活动切分，再用 3D-Speaker ERes2Net 中文声纹提取嵌入，FastClustering 聚类；按时间重叠把说话人映射回字幕行。
- 界面：PySide6 无边框窗口 + 自绘皮肤（QSS 注入），后台 QThread 跑流水线，主线程只收信号。

## 已知限制

- 仅 Windows（开发与测试都在 Win10/11 x64）。核心逻辑不依赖 Windows API，移植 macOS/Linux 主要改 `media.py` 的进程调用和界面细节。
- 两人重叠抢话、嗓音极近、强背景音乐时，说话人可能标错；字幕文本本身不受影响。
- 说话人编号按出场顺序生成，不是真实姓名（可用术语替换映射成「张总」）。
- 长音频按段处理。36 秒素材实测：GPU 约 7 秒（模型已驻留）、CPU int8 约 20 秒；1 小时会议按此推算为数分钟量级，尚未做严格压测。

## 致谢

[faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [CTranslate2](https://github.com/OpenNMT/CTranslate2) · [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) · [pyannote](https://github.com/pyannote/pyannote-audio) · [3D-Speaker](https://github.com/modelscope/3D-Speaker) · [PySide6](https://doc.qt.io/qtforpython/) · [ffmpeg](https://ffmpeg.org/)

## 许可证

代码以 MIT 协议开源，见 [LICENSE](LICENSE)。模型与第三方库遵循各自许可证（faster-whisper MIT、CTranslate2 MIT、sherpa-onnx Apache-2.0、3D-Speaker Apache-2.0、PySide6 LGPLv3），商用前请自行确认合规性。

## English

**NoWordLost** turns audio and video into subtitles entirely offline on Windows. Recognition, line breaking and speaker diarization all run on your own machine — nothing is uploaded, no account, no quota. Only the optional bilingual translation talks to a network API (any OpenAI-compatible endpoint).

**Download** — Windows 10/11 x64, no Python or CUDA Toolkit required (portable runtime and the large-v3 model are bundled, ~3.1 GB):

- Quark: <https://pan.quark.cn/s/8f58fd4c32d6>
- Xunlei: <https://pan.xunlei.com/s/VP8Ipwiy0-bYoTObQ6tqcRRKA1?pwd=d8k9>　code `d8k9`

Unzip to a fixed folder and double-click `启动.bat`. An NVIDIA GPU is used automatically when present; otherwise it falls back to CPU int8.

**Features**

- faster-whisper (CTranslate2) with large-v3 / large-v3-turbo / medium / small, 30+ languages, VAD, word timestamps, hot-word prompting
- Four-way line breaking — punctuation priority, CJK display width, max duration, semantic pauses — so phrases are not cut mid-word
- Output TXT / SRT / VTT / ASS / Markdown / JSON; optional burn-in to `*_字幕版.mp4` (needs ffmpeg)
- Speaker diarization with sherpa-onnx + 3D-Speaker Chinese embeddings + FastClustering, pure CPU, no HuggingFace token; extra `*_对话稿.txt` merged by speaker
- Bilingual subtitles through any OpenAI-compatible API; speaker prefixes are excluded from translation and restored afterwards
- Batch queue, live subtitle preview, per-file progress, stop and retry, two UI skins

**Run from source**

```bash
git clone https://github.com/vipy800/nowordlost.git
cd nowordlost
python -m pip install -r requirements.txt
python main.py
```

Python 3.10–3.12. Each model lives in `models/<name>/` and must contain `model.bin` and `config.json`; the Models tab can download them for you.

**CLI**

```bash
python main.py --cli "D:\lectures" --lang zh -f srt txt --diarize
```

`--doctor` prints an environment report, `--shot out.png` saves a window screenshot.

**License** MIT. Bundled models and third-party libraries keep their own licenses.

[返回中文](#下载)
