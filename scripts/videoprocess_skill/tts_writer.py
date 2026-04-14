from __future__ import annotations

from .llm import chat_json, load_llm_config
from .prompts import TTS_WRITER_PROMPT
from .tts import synthesize_text_to_speech


RETRY_MAX_TOKENS = (3000, 5000, 7000)


def generate_tts_audio_from_message(user_message: str, *, output_dir: str | None = None, ffmpeg_binary: str = "ffmpeg") -> dict:
    config = load_llm_config(default_max_tokens=3000)
    last_error: Exception | None = None
    result: dict | None = None
    for max_tokens in RETRY_MAX_TOKENS:
        try:
            result = chat_json(
                prompt=TTS_WRITER_PROMPT.format(message=user_message.strip()),
                system_prompt="你是一个TTS朗读文本整理助手。",
                config=config,
                max_tokens=max_tokens,
            )
            break
        except Exception as exc:
            last_error = exc
    if result is None:
        raise RuntimeError(f"TTS writer generation failed: {last_error}") from last_error
    language = str(result.get("language") or "").strip()
    text = str(result.get("text") or "").strip()
    if language not in {"zh", "en", "yue"}:
        raise RuntimeError(f"TTS writer returned unsupported language: {language}")
    if not text:
        raise RuntimeError("TTS writer returned empty text")
    synthesized = synthesize_text_to_speech(text, language=language, output_dir=output_dir, ffmpeg_binary=ffmpeg_binary)
    return {
        "language": language,
        "final_text": text,
        "audio_path": synthesized["audio_path"],
        "voice": synthesized["voice"],
        "segment_count": synthesized["segment_count"],
        "segment_paths": synthesized["segment_paths"],
    }
