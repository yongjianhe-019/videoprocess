from __future__ import annotations

import json
import os
from dataclasses import dataclass
from urllib import request


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    base_url: str
    model: str
    temperature: float
    max_tokens: int


def load_llm_config(*, default_max_tokens: int) -> LLMConfig:
    api_key = _first_env("VIDEOPROCESS_LLM_API_KEY", "OPENAI_API_KEY")
    base_url = _first_env("VIDEOPROCESS_LLM_BASE_URL", "OPENAI_BASE_URL") or "https://api.openai.com/v1"
    model = _first_env("VIDEOPROCESS_LLM_MODEL", "OPENAI_MODEL")
    if not api_key:
        raise RuntimeError("Missing VIDEOPROCESS_LLM_API_KEY or OPENAI_API_KEY")
    if not model:
        raise RuntimeError("Missing VIDEOPROCESS_LLM_MODEL or OPENAI_MODEL")
    temperature = float(_first_env("VIDEOPROCESS_LLM_TEMPERATURE") or "0.2")
    max_tokens = int(_first_env("VIDEOPROCESS_LLM_MAX_TOKENS") or str(default_max_tokens))
    return LLMConfig(
        api_key=api_key,
        base_url=base_url.rstrip("/"),
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
    )


def chat_json(
    *,
    prompt: str,
    system_prompt: str,
    config: LLMConfig,
    max_tokens: int | None = None,
) -> dict:
    payload = {
        "model": config.model,
        "temperature": config.temperature,
        "max_tokens": max_tokens or config.max_tokens,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
    }
    req = request.Request(
        f"{config.base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        },
        method="POST",
    )
    try:
        with request.urlopen(req) as response:
            body = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"LLM request failed: {exc}") from exc
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"Unexpected LLM response: {body}") from exc
    if not isinstance(content, str):
        raise RuntimeError(f"Unexpected LLM message content: {content!r}")
    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"LLM returned invalid JSON: {content!r}") from exc


def _first_env(*names: str) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return None
