from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from .download import download_video
from .render import (
    burn_subtitles_into_video,
    clean_bottom_subtitle_band,
    render_video_with_replaced_audio_and_hardcoded_subtitles,
    replace_video_audio_track,
)
from .stt import transcribe_video_to_text
from .summary import generate_summary_from_text_path
from .tts import synthesize_text_to_speech
from .tts_writer import generate_tts_audio_from_message


FFMPEG_FULL_BINARY = Path("/usr/local/opt/ffmpeg-full/bin/ffmpeg")
FFPROBE_FULL_BINARY = Path("/usr/local/opt/ffmpeg-full/bin/ffprobe")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="videoprocess-skill")
    subparsers = parser.add_subparsers(dest="command", required=True)

    download_parser = subparsers.add_parser("download", help="Download a video")
    download_parser.add_argument("--url", required=True)

    stt_parser = subparsers.add_parser("stt", help="Transcribe a video")
    stt_parser.add_argument("--video", required=True)

    summary_parser = subparsers.add_parser("summary", help="Summarize a transcript")
    summary_parser.add_argument("--transcript", required=True)

    tts_parser = subparsers.add_parser("tts", help="Synthesize speech")
    tts_input = tts_parser.add_mutually_exclusive_group(required=True)
    tts_input.add_argument("--text")
    tts_input.add_argument("--text-file")
    tts_parser.add_argument("--language", required=True, choices=["zh", "en", "yue"])

    render_parser = subparsers.add_parser("render", help="Render a video")
    render_parser.add_argument("--video", required=True)
    render_parser.add_argument("--audio", required=True)
    render_subtitles = render_parser.add_mutually_exclusive_group()
    render_subtitles.add_argument("--subtitle-text")
    render_subtitles.add_argument("--subtitle-file")

    pipeline_parser = subparsers.add_parser("pipeline", help="Run the full pipeline")
    pipeline_parser.add_argument("--url", required=True)
    pipeline_parser.add_argument("--target-language", required=True, choices=["zh", "en", "yue"])

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 1

    try:
        if args.command == "download":
            result = download_video(args.url)
        elif args.command == "stt":
            result = run_stt_command(Path(args.video))
        elif args.command == "summary":
            result = run_summary_command(Path(args.transcript))
        elif args.command == "tts":
            result = run_tts_command(text=args.text, text_file=Path(args.text_file) if args.text_file else None, language=args.language)
        elif args.command == "render":
            result = run_render_command(
                video_path=Path(args.video),
                audio_path=Path(args.audio),
                subtitle_text=args.subtitle_text,
                subtitle_file=Path(args.subtitle_file) if args.subtitle_file else None,
            )
        elif args.command == "pipeline":
            result = run_pipeline_command(args.url, args.target_language)
        else:
            parser.error(f"Unsupported command: {args.command}")
            return 2
    except Exception as exc:
        print(f"error={exc}", file=sys.stderr)
        return 1

    print_result_paths(result)
    return 0


def run_stt_command(video_path: Path) -> dict[str, object]:
    _require_existing_file(video_path, label="Video")
    ffmpeg_binary, ffprobe_binary = resolve_ffmpeg_binaries()
    transcript_path = transcribe_video_to_text(str(video_path), ffmpeg_binary=ffmpeg_binary, ffprobe_binary=ffprobe_binary)
    return {"transcript_path": transcript_path}


def run_summary_command(transcript_path: Path) -> dict[str, object]:
    _require_existing_file(transcript_path, label="Transcript")
    result = generate_summary_from_text_path(str(transcript_path))
    return {"summary_json_path": result["json_path"], "summary_md_path": result["markdown_path"]}


def run_tts_command(*, text: str | None, text_file: Path | None, language: str) -> dict[str, object]:
    resolved_text = _resolve_tts_input_text(text=text, text_file=text_file)
    ffmpeg_binary, _ = resolve_ffmpeg_binaries()
    result = synthesize_text_to_speech(resolved_text, language=language, ffmpeg_binary=ffmpeg_binary)
    return _select_keys(result, "audio_path", "segment_count", "segment_paths", "language", "voice")


def run_render_command(
    *,
    video_path: Path,
    audio_path: Path,
    subtitle_text: str | None,
    subtitle_file: Path | None,
) -> dict[str, object]:
    _require_existing_file(video_path, label="Video")
    _require_existing_file(audio_path, label="Audio")
    if subtitle_file is not None:
        _require_existing_file(subtitle_file, label="Subtitle")
    ffmpeg_binary, ffprobe_binary = resolve_ffmpeg_binaries()

    if subtitle_text is not None:
        if not subtitle_text.strip():
            raise ValueError("Subtitle text must not be empty")
        result = render_video_with_replaced_audio_and_hardcoded_subtitles(
            str(video_path),
            str(audio_path),
            subtitle_text,
            ffmpeg_binary=ffmpeg_binary,
            ffprobe_binary=ffprobe_binary,
        )
        return _select_keys(result, "rendered_video_path", "cleaned_video_path", "subtitle_path", "subtitled_video_path")

    rendered = replace_video_audio_track(str(video_path), str(audio_path), ffmpeg_binary=ffmpeg_binary)
    if not subtitle_file:
        return _select_keys(rendered, "rendered_video_path")

    cleaned = clean_bottom_subtitle_band(rendered["rendered_video_path"], ffmpeg_binary=ffmpeg_binary)
    subtitled = burn_subtitles_into_video(cleaned["cleaned_video_path"], str(subtitle_file), ffmpeg_binary=ffmpeg_binary)
    return {
        "rendered_video_path": rendered["rendered_video_path"],
        "cleaned_video_path": cleaned["cleaned_video_path"],
        "subtitle_path": subtitled["subtitle_path"],
        "subtitled_video_path": subtitled["subtitled_video_path"],
    }


def run_pipeline_command(url: str, target_language: str) -> dict[str, object]:
    ffmpeg_binary, ffprobe_binary = resolve_ffmpeg_binaries()
    download_result = download_video(url)
    transcript_path = transcribe_video_to_text(download_result["video_path"], ffmpeg_binary=ffmpeg_binary, ffprobe_binary=ffprobe_binary)
    summary_result = generate_summary_from_text_path(transcript_path)
    transcript_text = Path(transcript_path).read_text(encoding="utf-8").strip()
    tts_result = generate_tts_audio_from_message(_build_tts_writer_message(transcript_text, target_language), ffmpeg_binary=ffmpeg_binary)
    render_result = render_video_with_replaced_audio_and_hardcoded_subtitles(
        download_result["video_path"],
        tts_result["audio_path"],
        tts_result["final_text"],
        ffmpeg_binary=ffmpeg_binary,
        ffprobe_binary=ffprobe_binary,
    )
    return {
        "video_path": download_result["video_path"],
        "transcript_path": transcript_path,
        "summary_json_path": summary_result["json_path"],
        "summary_md_path": summary_result["markdown_path"],
        "audio_path": tts_result["audio_path"],
        "subtitle_path": render_result["subtitle_path"],
        "rendered_video_path": render_result["rendered_video_path"],
        "cleaned_video_path": render_result["cleaned_video_path"],
        "subtitled_video_path": render_result["subtitled_video_path"],
        "language": tts_result["language"],
        "segment_count": tts_result["segment_count"],
    }


def print_result_paths(result: dict[str, object]) -> None:
    for key, value in result.items():
        if value is None:
            continue
        if isinstance(value, list):
            for item in value:
                print(f"{key}={item}")
            continue
        print(f"{key}={value}")


def resolve_ffmpeg_binaries() -> tuple[str, str]:
    if FFMPEG_FULL_BINARY.exists() and FFPROBE_FULL_BINARY.exists():
        return str(FFMPEG_FULL_BINARY), str(FFPROBE_FULL_BINARY)
    ffmpeg_binary = shutil.which("ffmpeg") or "ffmpeg"
    ffprobe_binary = shutil.which("ffprobe") or "ffprobe"
    return ffmpeg_binary, ffprobe_binary


def _resolve_tts_input_text(*, text: str | None, text_file: Path | None) -> str:
    if text is not None:
        if not text.strip():
            raise ValueError("Text must not be empty")
        return text
    if text_file is None:
        raise ValueError("Either text or text_file is required")
    _require_existing_file(text_file, label="Text")
    return text_file.read_text(encoding="utf-8")


def _build_tts_writer_message(transcript_text: str, target_language: str) -> str:
    instructions = {
        "zh": "请把下面这份 STT 全文整理成适合直接普通话朗读的中文音频文本，不要输出解释，只保留普通话中文版本，尽量自然连贯：",
        "en": "请把下面这份 STT 全文整理成适合直接英文朗读的英文音频文本，不要输出解释，只保留英文版本，尽量自然连贯：",
        "yue": "请把下面这份 STT 全文整理成适合直接粤语朗读的粤语音频文本，不要输出解释，只保留粤语版本，尽量自然连贯：",
    }
    return f"{instructions[target_language]}\n\n{transcript_text.strip()}"


def _select_keys(result: dict[str, object], *keys: str) -> dict[str, object]:
    return {key: result[key] for key in keys if key in result and result[key] is not None}


def _require_existing_file(path: Path, *, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"{label} file not found: {path}")
