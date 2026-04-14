from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import build_opener


URL_PATTERN = re.compile(r"https?://[^\s]+", re.IGNORECASE)


def download_video(
    url: str,
    *,
    output_dir: str | None = None,
    cookies_from_browser: str | None = None,
    cookies_file: str | None = None,
) -> dict:
    try:
        import yt_dlp
    except ImportError as exc:
        raise RuntimeError("yt-dlp is required for video download.") from exc

    normalized = normalize_video_url(url)
    resolved_output_dir = resolve_output_dir(output_dir)
    outtmpl = str(Path(resolved_output_dir) / "%(title)s [%(id)s].%(ext)s")

    options: dict[str, object] = {
        "outtmpl": outtmpl,
        "noprogress": True,
        "restrictfilenames": False,
        "merge_output_format": "mp4",
    }
    if cookies_from_browser:
        options["cookiesfrombrowser"] = (cookies_from_browser,)
    if cookies_file:
        options["cookiefile"] = cookies_file

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(normalized["url"], download=True)
        output_path = _resolve_downloaded_path(Path(ydl.prepare_filename(info)))

    return {
        "status": "success",
        "platform": normalized["platform"],
        "message": "Video download completed.",
        "video_path": str(output_path),
    }


def resolve_output_dir(output_dir: str | None) -> str:
    resolved = Path(output_dir or "video").resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return str(resolved)


def normalize_video_url(raw_input: str) -> dict[str, str]:
    extracted_url = _extract_first_url(raw_input)
    parsed = urlparse(extracted_url)
    host = parsed.netloc.lower()

    resolved_url = extracted_url
    if "b23.tv" in host or "v.douyin.com" in host:
        resolved_url = _resolve_short_link(extracted_url)

    parsed = urlparse(resolved_url)
    host = parsed.netloc.lower()

    if "bilibili.com" in host:
        match = re.search(r"/video/(BV[0-9A-Za-z]+|av\d+)", parsed.path, re.IGNORECASE)
        if not match:
            raise ValueError(f"Unsupported bilibili URL path: {parsed.path}")
        return {"platform": "bilibili", "url": f"https://www.bilibili.com/video/{match.group(1)}"}

    if "douyin.com" in host:
        path_match = re.search(r"/video/(\d+)", parsed.path)
        if path_match:
            video_id = path_match.group(1)
        else:
            modal_ids = parse_qs(parsed.query).get("modal_id")
            if not modal_ids:
                raise ValueError(f"Unsupported douyin URL path: {parsed.geturl()}")
            video_id = modal_ids[0]
        return {"platform": "douyin", "url": f"https://www.douyin.com/video/{video_id}"}

    raise ValueError(f"Unsupported video platform for URL: {resolved_url}")


def _extract_first_url(raw_input: str) -> str:
    match = URL_PATTERN.search(raw_input)
    if not match:
        raise ValueError("No URL found in input text.")
    return match.group(0).rstrip(".,)")


def _resolve_short_link(url: str) -> str:
    opener = build_opener()
    with opener.open(url) as response:
        return response.geturl()


def _resolve_downloaded_path(candidate: Path) -> Path:
    if candidate.exists():
        return candidate
    siblings = sorted(candidate.parent.glob(f"{candidate.stem}*"))
    for sibling in siblings:
        if sibling.is_file():
            return sibling
    raise FileNotFoundError(f"Downloaded file not found for {candidate}")
