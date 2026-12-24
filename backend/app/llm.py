"""One streaming client for any OpenAI-style chat API, with a backup provider."""

import json
import logging
from collections.abc import AsyncIterator

import httpx2

from .config import LLM_PROVIDERS

log = logging.getLogger("genie.llm")
TIMEOUT = httpx2.Timeout(25, connect=10)  # 25 s without a new byte means the provider is stuck.


class LLMUnavailable(Exception):
    """No provider could answer: missing keys, used-up quota or an outage."""


class Model:
    """The provider in use for one turn. Moves to the next one if a call fails."""

    def __init__(self):
        self.providers = [p for p in LLM_PROVIDERS if p["key"]]
        self.usage = {"llm_calls": 0, "input_tokens": 0, "output_tokens": 0, "models": []}

    async def stream(self, messages: list[dict], tools: list[dict]) -> AsyncIterator[tuple[str, object]]:
        """Yields ("text", piece) while writing, then one ("message", full_message)."""
        attempts: dict[str, int] = {}
        while self.providers:
            provider = self.providers[0]
            started = False
            attempts[provider["model"]] = attempts.get(provider["model"], 0) + 1
            try:
                async for event in self._call(provider, messages, tools):
                    started = True
                    yield event
                return
            except (httpx2.HTTPError, ValueError, KeyError) as error:
                detail = f"HTTP {error.response.status_code}" if isinstance(error, httpx2.HTTPStatusError) else f"{type(error).__name__} {error}"[:300]
                log.warning("%s failed: %s", provider["model"], detail)
                if started:  # Half an answer is already on screen; do not start a second one.
                    raise LLMUnavailable(detail) from error
                # A garbled answer is worth one retry. A used-up quota or a timeout is not.
                if not isinstance(error, ValueError) or attempts[provider["model"]] > 1:
                    self.providers.pop(0)
        raise LLMUnavailable("no provider left")

    async def _call(self, provider: dict, messages: list[dict], tools: list[dict]):
        body = {
            "model": provider["model"], "messages": for_provider(messages, provider["model"]),
            "tools": allow_null(tools) if provider["name"] == "groq" else tools,
            "stream": True, "stream_options": {"include_usage": True}, "reasoning_effort": "low",
        }
        text, calls, usage = "", [], None
        headers = {"Authorization": f"Bearer {provider['key']}"}
        async with httpx2.AsyncClient(timeout=TIMEOUT) as http, http.stream("POST", provider["url"], json=body, headers=headers) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                    continue
                chunk = json.loads(line[5:])
                if chunk.get("error"):
                    raise ValueError(f"error in stream: {chunk['error']}")
                usage = chunk.get("usage") or usage
                for choice in chunk.get("choices") or []:
                    delta = choice.get("delta") or {}
                    if delta.get("content"):
                        text += delta["content"]
                        yield "text", delta["content"]
                    for piece in delta.get("tool_calls") or []:
                        merge_tool_call(calls, piece)
        if not text and not calls:
            raise ValueError("empty answer")
        self.usage["llm_calls"] += 1
        self.usage["input_tokens"] += (usage or {}).get("prompt_tokens", 0)
        self.usage["output_tokens"] += (usage or {}).get("completion_tokens", 0)
        if provider["model"] not in self.usage["models"]:
            self.usage["models"].append(provider["model"])
        message = {"role": "assistant", "content": text or None}
        if calls:
            message["tool_calls"] = [{k: v for k, v in c.items() if k != "index"} for c in calls]
            message["model"] = provider["model"]
        yield "message", message


def allow_null(tools: list[dict]) -> list[dict]:
    """Groq checks arguments against the schema, and its models send null for unused options."""
    tools = json.loads(json.dumps(tools))
    for tool in tools:
        schema = tool["function"]["parameters"]
        for name, field in schema.get("properties", {}).items():
            if name not in schema.get("required", []) and isinstance(field.get("type"), str):
                field["type"] = [field["type"], "null"]
                if "enum" in field:
                    field["enum"] = [*field["enum"], None]
    return tools


def merge_tool_call(calls: list[dict], piece: dict) -> None:
    """Tool calls arrive in pieces. A new id starts a new call; the rest is appended."""
    function = piece.get("function") or {}
    same = [c for c in calls if c["index"] == piece.get("index", 0) and piece.get("id") in (None, "", c["id"])]
    if not same:
        # Keep unknown fields: Gemini needs its extra_content sent back unchanged.
        calls.append(piece | {
            "index": piece.get("index", 0), "id": piece.get("id") or f"call_{len(calls)}", "type": "function",
            "function": {"name": function.get("name") or "", "arguments": function.get("arguments") or ""},
        })
        return
    same[-1]["function"]["name"] += function.get("name") or ""
    same[-1]["function"]["arguments"] += function.get("arguments") or ""


def for_provider(messages: list[dict], model: str) -> list[dict]:
    """Drop our own marker, and drop vendor fields when another model wrote the message."""
    result = []
    for message in messages:
        clean = {k: v for k, v in message.items() if k != "model"}
        if "tool_calls" in clean and message.get("model") != model:
            clean["tool_calls"] = [{k: c[k] for k in ("id", "type", "function")} for c in clean["tool_calls"]]
        result.append(clean)
    return result
