from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4


DEFAULT_VOICES = {
    "zh": "zh-CN-XiaoxiaoNeural",
    "en": "en-US-EmmaNeural",
    "yue": "zh-HK-HiuGaaiNeural",
}


def synthesize_text_to_speech(
    text: str,
    *,
    language: str,
    voice: str | None = None,
    output_dir: str | None = None,
    file_stem: str | None = None,
    max_chars: int = 500,
    ffmpeg_binary: str = "ffmpeg",
) -> dict:
    if language not in DEFAULT_VOICES:
        raise ValueError(f"Unsupported tts language: {language}")
    resolved_output_dir = resolve_audio_output_dir(output_dir)
    output_path = derive_audio_output_path(resolved_output_dir, file_stem=file_stem)
    chunks = split_text_for_tts(text, max_chars=max_chars)
    if not chunks:
        raise ValueError("text must not be empty")

    chosen_voice = voice or DEFAULT_VOICES[language]
    if len(chunks) == 1:
        _save_audio(text=chunks[0], voice=chosen_voice, output_path=output_path)
        return {
            "audio_path": output_path,
            "language": language,
            "voice": chosen_voice,
            "segment_count": 1,
            "segment_paths": [output_path],
        }

    segment_paths: list[str] = []
    for index, chunk in enumerate(chunks, start=1):
        segment_path = _derive_segment_output_path(output_path, index=index)
        _save_audio(text=chunk, voice=chosen_voice, output_path=segment_path)
        segment_paths.append(segment_path)
    merge_audio_segments(segment_paths, output_path, ffmpeg_binary=ffmpeg_binary)
    return {
        "audio_path": output_path,
        "language": language,
        "voice": chosen_voice,
        "segment_count": len(segment_paths),
        "segment_paths": segment_paths,
    }


def resolve_audio_output_dir(output_dir: str | None) -> str:
    resolved = Path(output_dir or "audio").resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return str(resolved)


def derive_audio_output_path(output_dir: str, *, file_stem: str | None = None) -> str:
    stem = file_stem or f"tts-{uuid4().hex[:12]}"
    return str(Path(output_dir) / f"{stem}.mp3")


def split_text_for_tts(text: str, *, max_chars: int = 500) -> list[str]:
    normalized = str(text).strip()
    if not normalized:
        return []
    chunks: list[str] = []
    current = ""
    for sentence in _split_into_sentences(normalized):
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_split_long_sentence(sentence, max_chars=max_chars))
            continue
        if current and len(current) + len(sentence) > max_chars:
            chunks.append(current)
            current = sentence
            continue
        current += sentence
    if current:
        chunks.append(current)
    return chunks


def merge_audio_segments(segment_paths: list[str], output_path: str, *, ffmpeg_binary: str = "ffmpeg") -> None:
    with TemporaryDirectory(prefix="videoprocess-skill-tts-merge-") as temp_dir:
        concat_path = Path(temp_dir) / "segments.txt"
        concat_path.write_text("\n".join(f"file '{Path(path).resolve()}'" for path in segment_paths), encoding="utf-8")
        command = [
            ffmpeg_binary,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_path),
            "-c",
            "copy",
            output_path,
        ]
        completed = subprocess.run(command, check=False, capture_output=True, text=True)
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr.strip() or "ffmpeg audio merge failed")


def _save_audio(*, text: str, voice: str, output_path: str) -> None:
    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError("edge-tts is required for TTS synthesis.") from exc
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(edge_tts.Communicate(text=text, voice=voice).save(output_path))


def _split_into_sentences(text: str) -> list[str]:
    sentences: list[str] = []
    buffer = ""
    for char in text:
        buffer += char
        if char in "。！？；.!?;\n":
            sentence = buffer.strip()
            if sentence:
                sentences.append(sentence)
            buffer = ""
    if buffer.strip():
        sentences.append(buffer.strip())
    return sentences


def _split_long_sentence(sentence: str, *, max_chars: int) -> list[str]:
    parts: list[str] = []
    current = ""
    for char in sentence:
        current += char
        if len(current) >= max_chars and char in "，、：,:":
            parts.append(current.strip())
            current = ""
    if current.strip():
        if len(current) > max_chars:
            parts.extend([current[i : i + max_chars].strip() for i in range(0, len(current), max_chars) if current[i : i + max_chars].strip()])
        else:
            parts.append(current.strip())
    return parts


def _derive_segment_output_path(output_path: str, *, index: int) -> str:
    path = Path(output_path)
    return str(path.with_name(f"{path.stem}.split_{index}{path.suffix}"))
