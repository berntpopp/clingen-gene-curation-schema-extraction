"""Provider-agnostic, vision-capable LLM client for rule extraction.

The default backend is the Anthropic SDK (Claude). The client is a thin
``Protocol`` so the extractor can be unit-tested with a fake that returns canned
JSON — no network in unit tests. Live calls require ``ANTHROPIC_API_KEY`` and
are exercised only under the ``llm`` test marker.
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any, Protocol

from clingen_sop_extract.logging_config import get_logger

logger = get_logger(__name__)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _strip_fences(text: str) -> str:
    """Remove Markdown code fences an LLM may wrap JSON in."""
    return _FENCE_RE.sub("", text).strip()


def parse_json_response(text: str) -> dict[str, Any]:
    """Parse a JSON object from an LLM text response, tolerating fences/prose."""
    cleaned = _strip_fences(text)
    try:
        parsed: dict[str, Any] = json.loads(cleaned)
        return parsed
    except json.JSONDecodeError:
        # Fall back to the outermost {...} span.
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start != -1 and end > start:
            span: dict[str, Any] = json.loads(cleaned[start : end + 1])
            return span
        raise


class LLMClient(Protocol):
    """Returns the model's text given a system prompt, user text, and images."""

    def complete(self, *, system: str, user_text: str, image_paths: list[Path]) -> str: ...


class AnthropicVisionClient:
    """Anthropic Claude backend. Sends matrix images + text, returns the response text."""

    def __init__(
        self,
        *,
        model: str = "claude-opus-4-8",
        max_tokens: int = 32000,
        effort: str = "high",
        api_key: str | None = None,
    ) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self.effort = effort
        self._api_key = api_key

    def complete(self, *, system: str, user_text: str, image_paths: list[Path]) -> str:
        import anthropic  # lazy: only needed when actually calling the API

        client = (
            anthropic.Anthropic(api_key=self._api_key) if self._api_key else anthropic.Anthropic()
        )

        content: list[dict[str, Any]] = []
        for path in image_paths:
            data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
            content.append(
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/png", "data": data},
                }
            )
        content.append({"type": "text", "text": user_text})

        logger.info(
            "llm_call", model=self.model, images=len(image_paths), max_tokens=self.max_tokens
        )
        # Cache the (large, stable) system prompt; stream to avoid HTTP timeouts on big outputs.
        # kwargs is typed Any so the SDK's TypedDicts don't reject our plain dicts.
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": self.effort},
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": content}],
        }
        with client.messages.stream(**kwargs) as stream:
            message = stream.get_final_message()

        if message.stop_reason == "refusal":
            raise RuntimeError("LLM refused the extraction request (stop_reason=refusal).")
        return "".join(block.text for block in message.content if block.type == "text")
