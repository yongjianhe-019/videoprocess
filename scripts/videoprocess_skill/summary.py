from __future__ import annotations

import json
from pathlib import Path

from .llm import chat_json, load_llm_config
from .prompts import SUMMARY_PROMPT


RETRY_MAX_TOKENS = (6000, 9000, 12000)


def generate_summary_from_text_path(text_path: str, *, output_dir: str | None = None) -> dict:
    transcript_text = Path(text_path).read_text(encoding="utf-8").strip()
    config = load_llm_config(default_max_tokens=6000)
    last_error: Exception | None = None
    result: dict | None = None
    for max_tokens in RETRY_MAX_TOKENS:
        try:
            result = chat_json(
                prompt=SUMMARY_PROMPT.format(text=transcript_text),
                system_prompt="你是一个视频内容总结助手。",
                config=config,
                max_tokens=max_tokens,
            )
            break
        except Exception as exc:
            last_error = exc
    if result is None:
        raise RuntimeError(f"Summary generation failed: {last_error}") from last_error

    normalized = _normalize_summary_result(result)
    written = write_summary_artifacts(
        text_path,
        content_type=normalized["content_type"],
        overview=normalized["overview"],
        article_sections=normalized["article_sections"],
        key_takeaways=normalized["key_takeaways"],
        practical_advice=normalized["practical_advice"],
        viewer_takeaway=normalized["viewer_takeaway"],
        markdown=normalized["markdown"],
        output_dir=output_dir,
    )
    return {
        "json_path": written["json_path"],
        "markdown_path": written["markdown_path"],
        "content_type": normalized["content_type"],
        "overview": normalized["overview"],
        "article_sections": normalized["article_sections"],
        "key_takeaways": normalized["key_takeaways"],
        "practical_advice": normalized["practical_advice"],
        "viewer_takeaway": normalized["viewer_takeaway"],
    }


def write_summary_artifacts(
    text_path: str,
    *,
    content_type: str,
    overview: str,
    article_sections: list[dict[str, str]],
    key_takeaways: list[str],
    practical_advice: list[str],
    viewer_takeaway: str,
    markdown: str,
    output_dir: str | None = None,
) -> dict:
    resolved_output_dir = resolve_summary_output_dir(output_dir)
    stem = Path(text_path).stem
    json_path = str(Path(resolved_output_dir) / f"{stem}.summary.json")
    markdown_path = str(Path(resolved_output_dir) / f"{stem}.summary.md")
    json_payload = {
        "source_text_path": str(Path(text_path)),
        "summary_markdown_path": markdown_path,
        "content_type": content_type,
        "overview": overview,
        "article_sections": article_sections,
        "key_takeaways": key_takeaways,
        "practical_advice": practical_advice,
        "viewer_takeaway": viewer_takeaway,
        "summary": overview,
        "highlights": [section["title"] for section in article_sections],
        "educational_summary": overview,
        "knowledge_points": key_takeaways,
    }
    Path(json_path).write_text(json.dumps(json_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(markdown_path).write_text(str(markdown).strip() + "\n", encoding="utf-8")
    return {"json_path": json_path, "markdown_path": markdown_path}


def resolve_summary_output_dir(output_dir: str | None) -> str:
    resolved = Path(output_dir or "summary").resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return str(resolved)


def _normalize_summary_result(result: dict) -> dict:
    return {
        "content_type": str(result.get("content_type") or "mixed").strip(),
        "overview": str(result.get("overview") or "").strip(),
        "article_sections": _normalize_sections(result.get("article_sections")),
        "key_takeaways": [str(item).strip() for item in list(result.get("key_takeaways") or []) if str(item).strip()],
        "practical_advice": [str(item).strip() for item in list(result.get("practical_advice") or []) if str(item).strip()],
        "viewer_takeaway": str(result.get("viewer_takeaway") or "").strip(),
        "markdown": str(result.get("markdown") or "").strip(),
    }


def _normalize_sections(value: object) -> list[dict[str, str]]:
    sections: list[dict[str, str]] = []
    for item in list(value or []):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        content = str(item.get("content") or "").strip()
        if title and content:
            sections.append({"title": title, "content": content})
    return sections
