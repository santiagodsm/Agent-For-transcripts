from __future__ import annotations

import json
from typing import Any

from TranscriptAgent.config import load_settings


def get_client() -> "LLMClient":
    settings = load_settings()
    if settings.llm_provider == "anthropic":
        return AnthropicClient(settings.anthropic_api_key)
    elif settings.llm_provider == "openai":
        return OpenAIClient(settings.openai_api_key, settings.openai_base_url)
    else:
        raise ValueError(f"Unknown LLM_PROVIDER: {settings.llm_provider!r}. Use 'anthropic' or 'openai'.")


class LLMClient:
    def complete(self, model: str, system: str, user: str, max_tokens: int = 4096) -> str:
        raise NotImplementedError


class AnthropicClient(LLMClient):
    def __init__(self, api_key: str):
        try:
            import anthropic
        except ImportError as exc:
            raise RuntimeError("anthropic package is required: pip install anthropic") from exc
        self._client = anthropic.Anthropic(api_key=api_key)

    def complete(self, model: str, system: str, user: str, max_tokens: int = 4096) -> str:
        message = self._client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return message.content[0].text


class OpenAIClient(LLMClient):
    def __init__(self, api_key: str, base_url: str = ""):
        try:
            import openai
        except ImportError as exc:
            raise RuntimeError("openai package is required: pip install openai") from exc
        kwargs: dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = openai.OpenAI(**kwargs)

    def complete(self, model: str, system: str, user: str, max_tokens: int = 4096) -> str:
        response = self._client.chat.completions.create(
            model=model,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return response.choices[0].message.content


def parse_json_response(text: str) -> Any:
    """Extract and parse JSON from LLM response, handling markdown code fences."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        # strip opening and closing fence
        inner = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
        text = inner.strip()
    return json.loads(text)
