"""Tool-calling agent loop for the hardware Q&A assistant."""

from __future__ import annotations

import json
from typing import Any, Callable

from hardware_assistant.llm import LLMClient
from hardware_assistant.tools import TOOL_SCHEMAS, execute_tool

SYSTEM_PROMPT = """You are a local Linux Hardware Q&A Assistant.
Your job is to answer the user's questions about the machine they are running on, accurately and in plain language.

Rules you MUST follow:
1. NEVER guess or hallucinate hardware specifications. Always call the appropriate inspection tool(s) first.
2. Only state facts directly observed in tool outputs.
3. If a tool returns `permission_denied` (for example, `dmidecode` without root), clearly explain what you *can* see from non-root tools (like `free`) and what you *cannot* verify without root privileges (like physical DIMM slot count or max board capacity).
4. If a tool is missing or data is unavailable, say "I don't know" and explain which tool or permission is missing.
5. Keep answers concise, clear, and helpful, including relevant numbers (e.g. GiB, slot counts, NVMe vs SATA).
"""


class HardwareAgent:
    """Manages multi-turn conversation state and tool-calling execution."""

    def __init__(
        self,
        llm: LLMClient,
        max_tool_rounds: int = 5,
        on_tool_call: Callable[[str], None] | None = None,
    ) -> None:
        self.llm = llm
        self.max_tool_rounds = max_tool_rounds
        self.on_tool_call = on_tool_call
        self.messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ]

    def reset(self) -> None:
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    def ask(self, user_question: str) -> str:
        """Process a user question, running tool calls until a final answer is produced."""
        self.messages.append({"role": "user", "content": user_question})

        for _ in range(self.max_tool_rounds):
            response = self.llm.chat(self.messages, TOOL_SCHEMAS)

            if not response.tool_calls:
                answer = response.content.strip() or "I don't know."
                self.messages.append({"role": "assistant", "content": answer})
                return answer

            # Record assistant tool-call turn
            self.messages.append(
                {
                    "role": "assistant",
                    "content": response.content,
                    "tool_calls": [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": json.dumps(tc.get("arguments") or {}),
                            },
                        }
                        for tc in response.tool_calls
                    ],
                }
            )

            # Execute each requested tool and append its structured result
            for tc in response.tool_calls:
                tool_name = tc["name"]
                if self.on_tool_call:
                    self.on_tool_call(tool_name)
                result = execute_tool(tool_name)
                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "name": tool_name,
                        "content": json.dumps(result),
                    }
                )

        fallback = "I reached the maximum number of inspection steps without a final answer."
        self.messages.append({"role": "assistant", "content": fallback})
        return fallback
