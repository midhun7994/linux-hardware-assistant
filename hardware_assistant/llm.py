"""Lightweight, zero-dependency LLM clients (Ollama local-first + OpenAI-compatible)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass
class LLMResponse:
    content: str
    tool_calls: list[dict[str, Any]]


class LLMClient(Protocol):
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse: ...


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str] | None = None, timeout: float = 60.0) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"LLM HTTP {exc.code}: {err_body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach LLM endpoint {url}: {exc.reason}") from exc


class OllamaClient:
    """Local Ollama /api/chat client (keeps all hardware data on-device)."""

    def __init__(self, model: str = "llama3.1", base_url: str = "http://localhost:11434") -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMResponse:
        # Ollama /api/chat expects tool_call function.arguments to be a dict, not a JSON string.
        normalized_messages: list[dict[str, Any]] = []
        for m in messages:
            if m.get("role") == "assistant" and m.get("tool_calls"):
                fixed_calls = []
                for tc in m["tool_calls"]:
                    fn = dict(tc.get("function", {}))
                    args = fn.get("arguments", {})
                    if isinstance(args, str):
                        try:
                            args = json.loads(args) if args.strip() else {}
                        except json.JSONDecodeError:
                            args = {}
                    fn["arguments"] = args
                    fixed_calls.append({**tc, "function": fn})
                normalized_messages.append({**m, "tool_calls": fixed_calls})
            else:
                normalized_messages.append(m)

        payload = {
            "model": self.model,
            "messages": normalized_messages,
            "tools": tools,
            "stream": False,
        }
        data = _post_json(f"{self.base_url}/api/chat", payload)
        msg = data.get("message", {})
        raw_calls = msg.get("tool_calls") or []
        tool_calls = []
        for idx, tc in enumerate(raw_calls):
            fn = tc.get("function", {})
            tool_calls.append(
                {
                    "id": tc.get("id") or f"call_{idx}",
                    "name": fn.get("name", ""),
                    "arguments": fn.get("arguments") or {},
                }
            )
        return LLMResponse(content=msg.get("content") or "", tool_calls=tool_calls)


class OpenAICompatibleClient:
    """OpenAI-compatible /v1/chat/completions client (works with OpenAI, vLLM, LM Studio)."""

    def __init__(
        self,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        api_key: str | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMResponse:
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
        }
        data = _post_json(f"{self.base_url}/chat/completions", payload, headers=headers)
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message", {})
        raw_calls = msg.get("tool_calls") or []
        tool_calls = []
        for tc in raw_calls:
            fn = tc.get("function", {})
            args = fn.get("arguments", "{}")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            tool_calls.append(
                {
                    "id": tc.get("id", ""),
                    "name": fn.get("name", ""),
                    "arguments": args,
                }
            )
        return LLMResponse(content=msg.get("content") or "", tool_calls=tool_calls)
