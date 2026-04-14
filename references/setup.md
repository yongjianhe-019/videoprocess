# Setup

## Python

建议 Python 版本：

- `>=3.11`

## Python dependencies

```bash
python -m pip install yt-dlp faster-whisper onnxruntime edge-tts
```

## System dependencies

- `ffmpeg`
- `ffprobe`

## LLM configuration

如果需要 `summary` 或完整 `pipeline`，需要配置 OpenAI-compatible LLM：

```bash
export VIDEOPROCESS_LLM_API_KEY="..."
export VIDEOPROCESS_LLM_BASE_URL="https://api.openai.com/v1"
export VIDEOPROCESS_LLM_MODEL="gpt-4.1-mini"
```

可选：

```bash
export VIDEOPROCESS_LLM_TEMPERATURE="0.2"
export VIDEOPROCESS_LLM_MAX_TOKENS="6000"
```

## Entry

```bash
python scripts/videoprocess_skill.py --help
```
