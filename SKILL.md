---
name: videoprocess
description: Use when handling Bilibili or Douyin videos with a self-contained video processing workflow that downloads videos, runs STT, generates summaries, synthesizes TTS audio, replaces audio tracks, or runs the full pipeline through the bundled skill scripts.
---

# VideoProcess

这个 skill 对外提供一套独立的视频处理能力。  
任何第一次使用这个 skill 的人，都先按下面的 SOP 执行。

## Start Here

### 1. 先做初始化检查

先运行：

```bash
python scripts/check_env.py
```

如果检查失败，再阅读：

- [references/setup.md](references/setup.md)

完成依赖安装、`ffmpeg/ffprobe` 准备，以及可选的 LLM 环境变量配置后，再继续。

### 2. 再确认主入口可用

```bash
python scripts/videoprocess_skill.py --help
```

### 3. 再按功能执行

这个 skill 只认下面这个主入口：

```bash
python scripts/videoprocess_skill.py ...
```

不要假设宿主环境已经安装了仓库主项目的 `videoprocess` console script。

## 适用场景

- 下载 B 站或抖音视频
- 把视频转成 transcript
- 基于 transcript 生成总结
- 把文本转成中文、英文或粤语音频
- 把新音频回写到原视频
- 跑完整处理链路

## 命令入口

```bash
python scripts/videoprocess_skill.py download
python scripts/videoprocess_skill.py stt
python scripts/videoprocess_skill.py summary
python scripts/videoprocess_skill.py tts
python scripts/videoprocess_skill.py render
python scripts/videoprocess_skill.py pipeline
```

## SOP

### A. 只做下载

直接运行：

```bash
python scripts/videoprocess_skill.py download --url "<video-url>"
```

产物：

- `video/*.mp4`

### B. 下载后转写

先下载，再运行：

```bash
python scripts/videoprocess_skill.py stt --video "video/<video-file>.mp4"
```

产物：

- `txt/*.txt`

### C. 基于 transcript 做总结

先确认：

- `python scripts/check_env.py`
- `references/setup.md` 中的 LLM 配置已经完成

再运行：

```bash
python scripts/videoprocess_skill.py summary --transcript "txt/<video-file>.txt"
```

如果你要理解这一步的 prompt 和输出结构，再看：

- [agents/summary-agent.md](agents/summary-agent.md)

这个 agent 只负责生成结构化总结内容。  
真实落盘和后续流程仍由 skill 自带 Python 工具完成。

产物：

- `summary/*.summary.json`
- `summary/*.summary.md`

### D. 直接做文本转语音

运行：

```bash
python scripts/videoprocess_skill.py tts --text "Hello world" --language en
```

或者：

```bash
python scripts/videoprocess_skill.py tts --text-file "txt/<file>.txt" --language yue
```

产物：

- `audio/*.mp3`
- `audio/*.split_*.mp3`

### E. 把音频回写到视频

运行：

```bash
python scripts/videoprocess_skill.py render --video "video/<video-file>.mp4" --audio "audio/<audio-file>.mp3"
```

如果已有字幕文件：

```bash
python scripts/videoprocess_skill.py render --video "video/<video-file>.mp4" --audio "audio/<audio-file>.mp3" --subtitle-file "render/<file>.srt"
```

产物：

- `render/*.rendered.mp4`
- `render/*.rendered.cleaned.mp4`
- `render/*.english.srt`
- `render/*.rendered.cleaned.subtitled.mp4`

### F. 跑完整流程

先确认：

- `python scripts/check_env.py`
- `references/setup.md` 中的依赖和 LLM 配置已完成

再运行：

```bash
python scripts/videoprocess_skill.py pipeline --url "<video-url>" --target-language en
```

如果你要理解完整链路的调用顺序，再看：

- [references/workflow-examples.md](references/workflow-examples.md)
- [agents/tts-writer-agent.md](agents/tts-writer-agent.md)

这个 agent 只负责生成 `{language, text}`。  
真实音频生成要继续调用：

```bash
python scripts/videoprocess_skill.py tts ...
```

### 3. tts 只做文本转语音

`tts` 命令不负责翻译。  
如果目标语言是：

- `zh`：输入普通话文本
- `en`：输入英文文本
- `yue`：输入粤语文本

### 4. 当前字幕处理不是 OCR

当前字幕处理是：

- 底部固定字幕带的局部模糊/平滑清理
- 再烧录英文硬字幕

不是 OCR 识别后精准删除。
