from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class TranscriptChunk:
    index: int
    start_seconds: int
    end_seconds: int


class FasterWhisperProvider:
    def __init__(
        self,
        *,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
        cpu_threads: int = 4,
        num_workers: int = 1,
        beam_size: int = 1,
    ) -> None:
        self._model_size = model_size
        self._device = device
        self._compute_type = compute_type
        self._cpu_threads = cpu_threads
        self._num_workers = num_workers
        self._beam_size = beam_size
        self._model = None

    def transcribe(self, audio_path: str) -> list[dict]:
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise RuntimeError("faster-whisper is not installed in the current Python environment.") from exc
            self._model = WhisperModel(
                self._model_size,
                device=self._device,
                compute_type=self._compute_type,
                cpu_threads=self._cpu_threads,
                num_workers=self._num_workers,
            )
        segments, _ = self._model.transcribe(audio_path, beam_size=self._beam_size)
        return [
            {"start": float(segment.start), "end": float(segment.end), "text": segment.text.strip()}
            for segment in segments
            if segment.text.strip()
        ]


def transcribe_video_to_text(
    video_path: str,
    *,
    output_dir: str | None = None,
    ffmpeg_binary: str = "ffmpeg",
    ffprobe_binary: str = "ffprobe",
    chunk_seconds: int = 300,
    overlap_seconds: int = 15,
) -> str:
    resolved_output_dir = resolve_text_output_dir(output_dir)
    providers = [FasterWhisperProvider(model_size="base"), FasterWhisperProvider(model_size="tiny")]
    audio_path = extract_audio_from_video(video_path, ffmpeg_binary=ffmpeg_binary)
    duration_seconds = probe_audio_duration(audio_path, ffprobe_binary=ffprobe_binary)

    if duration_seconds <= chunk_seconds:
        text = _render_plain_text(_transcribe_with_fallback(audio_path, providers))
    else:
        chunks = build_audio_chunks(duration_seconds, chunk_seconds=chunk_seconds, overlap_seconds=overlap_seconds)
        chunk_paths = split_audio_into_chunks(audio_path, chunks, ffmpeg_binary=ffmpeg_binary)
        chunk_texts = [
            {"index": chunk.index, "text": _render_plain_text(_transcribe_with_fallback(chunk_path, providers))}
            for chunk, chunk_path in zip(chunks, chunk_paths, strict=False)
        ]
        text = merge_transcript_chunks(chunk_texts)

    output_path = derive_text_output_path(video_path, resolved_output_dir)
    Path(output_path).write_text(text, encoding="utf-8")
    return output_path


def resolve_text_output_dir(output_dir: str | None) -> str:
    resolved = Path(output_dir or "txt").resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return str(resolved)


def derive_text_output_path(video_path: str, output_dir: str) -> str:
    return str(Path(output_dir) / f"{Path(video_path).stem}.txt")


def extract_audio_from_video(video_path: str, *, ffmpeg_binary: str = "ffmpeg") -> str:
    source = Path(video_path)
    if not source.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    with TemporaryDirectory(prefix="videoprocess-skill-stt-") as temp_dir:
        output_path = Path(temp_dir) / f"{source.stem}.wav"
        command = [
            ffmpeg_binary,
            "-y",
            "-i",
            str(source),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            str(output_path),
        ]
        completed = subprocess.run(command, check=False, capture_output=True, text=True)
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr.strip() or "ffmpeg audio extraction failed")
        persistent_output_path = source.parent / f"{source.stem}.wav"
        persistent_output_path.write_bytes(output_path.read_bytes())
        return str(persistent_output_path)


def probe_audio_duration(audio_path: str, *, ffprobe_binary: str = "ffprobe") -> int:
    command = [
        ffprobe_binary,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        audio_path,
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "ffprobe duration probe failed")
    return max(1, int(float(completed.stdout.strip() or "0")))


def build_audio_chunks(duration_seconds: int, *, chunk_seconds: int = 300, overlap_seconds: int = 15) -> list[TranscriptChunk]:
    if duration_seconds <= 0:
        return []
    if overlap_seconds >= chunk_seconds:
        raise ValueError("overlap_seconds must be smaller than chunk_seconds")
    chunks: list[TranscriptChunk] = []
    start_seconds = 0
    index = 0
    step_seconds = chunk_seconds - overlap_seconds
    while start_seconds < duration_seconds:
        end_seconds = min(start_seconds + chunk_seconds, duration_seconds)
        chunks.append(TranscriptChunk(index=index, start_seconds=start_seconds, end_seconds=end_seconds))
        if end_seconds >= duration_seconds:
            break
        start_seconds += step_seconds
        index += 1
    return chunks


def split_audio_into_chunks(audio_path: str, chunks: list[TranscriptChunk], *, ffmpeg_binary: str = "ffmpeg") -> list[str]:
    source = Path(audio_path)
    output_paths: list[str] = []
    for chunk in chunks:
        output_path = source.parent / f"{source.stem}.part{chunk.index}{source.suffix}"
        command = [
            ffmpeg_binary,
            "-y",
            "-i",
            str(source),
            "-ss",
            str(chunk.start_seconds),
            "-to",
            str(chunk.end_seconds),
            str(output_path),
        ]
        completed = subprocess.run(command, check=False, capture_output=True, text=True)
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr.strip() or "ffmpeg audio chunking failed")
        output_paths.append(str(output_path))
    return output_paths


def merge_transcript_chunks(chunks: list[dict]) -> str:
    merged_lines: list[str] = []
    for chunk in sorted(chunks, key=lambda item: int(item["index"])):
        lines = _normalize_lines(str(chunk["text"]))
        if not lines:
            continue
        if merged_lines:
            overlap = _find_line_overlap(merged_lines, lines)
            lines = lines[overlap:]
        merged_lines.extend(lines)
    if not merged_lines:
        return ""
    return "\n".join(merged_lines) + "\n"


def _transcribe_with_fallback(audio_path: str, providers: list[FasterWhisperProvider]) -> list[dict]:
    last_error: Exception | None = None
    for provider in providers:
        try:
            return provider.transcribe(audio_path)
        except Exception as exc:
            last_error = exc
            continue
    raise RuntimeError(f"All STT providers failed: {last_error}") from last_error


def _render_plain_text(segments: list[dict]) -> str:
    lines = [str(segment["text"]).strip() for segment in segments if str(segment["text"]).strip()]
    if not lines:
        return ""
    return "\n".join(lines) + "\n"


def _normalize_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _find_line_overlap(existing_lines: list[str], new_lines: list[str], *, max_overlap: int = 6) -> int:
    max_size = min(len(existing_lines), len(new_lines), max_overlap)
    for size in range(max_size, 0, -1):
        if existing_lines[-size:] == new_lines[:size]:
            return size
    return 0
