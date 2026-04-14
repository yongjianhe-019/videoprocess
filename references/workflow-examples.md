# Workflow Examples

## 1. 下载 + 转写

```bash
python scripts/videoprocess_skill.py download --url "<video-url>"
python scripts/videoprocess_skill.py stt --video "video/<video-file>.mp4"
```

## 2. 转写 + 总结

```bash
python scripts/videoprocess_skill.py summary --transcript "txt/<video-file>.txt"
```

需要先配置：

- `VIDEOPROCESS_LLM_API_KEY`
- `VIDEOPROCESS_LLM_BASE_URL`
- `VIDEOPROCESS_LLM_MODEL`

## 3. 文本转语音

```bash
python scripts/videoprocess_skill.py tts --text "Hello world" --language en
```

## 4. 完整流程

```bash
python scripts/videoprocess_skill.py pipeline --url "<video-url>" --target-language en
```
