from __future__ import annotations

import importlib.util
import os
import shutil
import sys


def _check_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def main() -> int:
    required_modules = {
        "yt_dlp": "yt-dlp",
        "faster_whisper": "faster-whisper",
        "onnxruntime": "onnxruntime",
        "edge_tts": "edge-tts",
    }
    required_bins = ["ffmpeg", "ffprobe"]
    optional_llm_env = [
        "VIDEOPROCESS_LLM_API_KEY",
        "VIDEOPROCESS_LLM_BASE_URL",
        "VIDEOPROCESS_LLM_MODEL",
    ]

    failed = False

    print("== Python modules ==")
    for module_name, package_name in required_modules.items():
        ok = _check_module(module_name)
        print(f"{package_name}={'ok' if ok else 'missing'}")
        if not ok:
            failed = True

    print("\n== System binaries ==")
    for binary in required_bins:
        ok = shutil.which(binary) is not None or shutil.which(f"/usr/local/opt/ffmpeg-full/bin/{binary}") is not None
        print(f"{binary}={'ok' if ok else 'missing'}")
        if not ok:
            failed = True

    print("\n== Optional LLM env for summary/pipeline ==")
    for name in optional_llm_env:
        ok = bool(os.environ.get(name))
        print(f"{name}={'set' if ok else 'unset'}")

    if failed:
        print("\nresult=failed")
        print("hint=read references/setup.md and install missing dependencies first")
        return 1

    print("\nresult=ok")
    print("hint=download/stt/tts/render can run now; summary/pipeline still need LLM env")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
