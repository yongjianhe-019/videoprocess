from __future__ import annotations

import subprocess
from pathlib import Path


def resolve_render_output_dir(output_dir: str | None) -> str:
    resolved = Path(output_dir or "render").resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return str(resolved)


def replace_video_audio_track(
    video_path: str,
    audio_path: str,
    *,
    output_dir: str | None = None,
    ffmpeg_binary: str = "ffmpeg",
) -> dict:
    source_video = Path(video_path)
    source_audio = Path(audio_path)
    if not source_video.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if not source_audio.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    resolved_output_dir = resolve_render_output_dir(output_dir)
    output_path = str(Path(resolved_output_dir) / f"{source_video.stem}.rendered.mp4")
    command = [
        ffmpeg_binary,
        "-y",
        "-i",
        str(source_video),
        "-i",
        str(source_audio),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-shortest",
        output_path,
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "ffmpeg audio replacement failed")
    return {"video_path": str(source_video), "audio_path": str(source_audio), "rendered_video_path": output_path}


def clean_bottom_subtitle_band(
    video_path: str,
    *,
    output_dir: str | None = None,
    ffmpeg_binary: str = "ffmpeg",
) -> dict:
    source_video = Path(video_path)
    if not source_video.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    resolved_output_dir = resolve_render_output_dir(output_dir)
    output_path = str(Path(resolved_output_dir) / f"{source_video.stem}.cleaned.mp4")
    filter_graph = (
        "[0:v]split=2[base][blur_src];"
        "[blur_src]crop=iw:ih*0.18:0:ih*0.82,"
        "gblur=sigma=12[band];"
        "[base][band]overlay=0:H-h"
    )
    command = [
        ffmpeg_binary,
        "-y",
        "-i",
        str(source_video),
        "-filter_complex",
        filter_graph,
        "-c:a",
        "copy",
        output_path,
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "ffmpeg bottom subtitle band cleanup failed")
    return {"video_path": str(source_video), "cleaned_video_path": output_path}


def probe_media_duration(media_path: str, *, ffprobe_binary: str = "ffprobe") -> float:
    command = [
        ffprobe_binary,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        media_path,
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "ffprobe duration probe failed")
    return float(completed.stdout.strip() or "0")


def write_srt_from_text(text: str, *, audio_duration_seconds: float, output_path: str) -> str:
    normalized = str(text).strip()
    if not normalized:
        raise ValueError("subtitle text must not be empty")
    sentences = _split_subtitle_sentences(normalized)
    total_chars = sum(len(sentence) for sentence in sentences) or len(sentences)
    current_start = 0.0
    lines: list[str] = []
    for index, sentence in enumerate(sentences, start=1):
        weight = len(sentence) / total_chars
        duration = audio_duration_seconds * weight
        end = audio_duration_seconds if index == len(sentences) else current_start + duration
        lines.extend([str(index), f"{_format_srt_timestamp(current_start)} --> {_format_srt_timestamp(end)}", sentence, ""])
        current_start = end
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    return str(target)


def burn_subtitles_into_video(
    video_path: str,
    subtitle_path: str,
    *,
    output_dir: str | None = None,
    ffmpeg_binary: str = "ffmpeg",
) -> dict:
    source_video = Path(video_path)
    source_subtitle = Path(subtitle_path)
    resolved_output_dir = resolve_render_output_dir(output_dir)
    output_path = str(Path(resolved_output_dir) / f"{source_video.stem}.subtitled.mp4")
    subtitle_filter = f"subtitles=filename='{_escape_subtitle_filter_path(str(source_subtitle.resolve()))}'"
    command = [
        ffmpeg_binary,
        "-y",
        "-i",
        str(source_video),
        "-vf",
        subtitle_filter,
        "-c:a",
        "copy",
        output_path,
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "ffmpeg subtitle burn-in failed")
    return {"video_path": str(source_video), "subtitle_path": str(source_subtitle), "subtitled_video_path": output_path}


def render_video_with_replaced_audio_and_hardcoded_subtitles(
    video_path: str,
    audio_path: str,
    subtitle_text: str,
    *,
    output_dir: str | None = None,
    ffmpeg_binary: str = "ffmpeg",
    ffprobe_binary: str = "ffprobe",
) -> dict:
    rendered = replace_video_audio_track(video_path, audio_path, output_dir=output_dir, ffmpeg_binary=ffmpeg_binary)
    cleaned = clean_bottom_subtitle_band(rendered["rendered_video_path"], output_dir=output_dir, ffmpeg_binary=ffmpeg_binary)
    resolved_output_dir = resolve_render_output_dir(output_dir)
    subtitle_path = str(Path(resolved_output_dir) / f"{Path(video_path).stem}.english.srt")
    audio_duration = probe_media_duration(audio_path, ffprobe_binary=ffprobe_binary)
    written_subtitle_path = write_srt_from_text(subtitle_text, audio_duration_seconds=audio_duration, output_path=subtitle_path)
    subtitled = burn_subtitles_into_video(cleaned["cleaned_video_path"], written_subtitle_path, output_dir=resolved_output_dir, ffmpeg_binary=ffmpeg_binary)
    return {
        **rendered,
        "cleaned_video_path": cleaned["cleaned_video_path"],
        "subtitle_path": written_subtitle_path,
        "subtitled_video_path": subtitled["subtitled_video_path"],
    }


def _split_subtitle_sentences(text: str) -> list[str]:
    sentences: list[str] = []
    buffer = ""
    for char in text:
        buffer += char
        if char in ".!?;。！？；\n":
            sentence = buffer.strip()
            if sentence:
                sentences.append(sentence)
            buffer = ""
    if buffer.strip():
        sentences.append(buffer.strip())
    return sentences or [text.strip()]


def _format_srt_timestamp(seconds: float) -> str:
    total_milliseconds = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(total_milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{milliseconds:03d}"


def _escape_subtitle_filter_path(path: str) -> str:
    return path.replace("\\", "\\\\").replace("'", r"\'")
