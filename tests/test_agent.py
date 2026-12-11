"""Tests for the HardwareAgent tool-calling loop and follow-up handling."""

from unittest.mock import patch

from hardware_assistant.agent import HardwareAgent
from hardware_assistant.llm import LLMResponse


class FakeLLM:
    def __init__(self, responses: list[LLMResponse]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def chat(self, messages, tools):
        resp = self._responses[self.calls]
        self.calls += 1
        return resp


def test_agent_executes_tool_and_handles_followup():
    llm = FakeLLM(
        [
            LLMResponse(
                content="",
                tool_calls=[{"id": "c1", "name": "get_memory_info", "arguments": {}}],
            ),
            LLMResponse(
                content="You have 16 GiB of RAM in 1 of 2 slots, up to 64 GB max.",
                tool_calls=[],
            ),
            LLMResponse(
                content="",
                tool_calls=[{"id": "c2", "name": "get_gpu_and_pci_info", "arguments": {}}],
            ),
            LLMResponse(
                content="Your GPU is an Intel Iris Xe Graphics.",
                tool_calls=[],
            ),
        ]
    )

    called_tools: list[str] = []
    agent = HardwareAgent(llm=llm, on_tool_call=called_tools.append)

    with patch(
        "hardware_assistant.agent.execute_tool",
        side_effect=[
            {"status": "ok", "runtime_memory": {"memory": {"total_gib": 16.0}}},
            {"status": "ok", "data": {"gpus": [{"device": "Iris Xe Graphics"}]}},
        ],
    ):
        ans1 = agent.ask("Can I add more RAM, and how much?")
        ans2 = agent.ask("and what about the GPU?")

    assert "16 GiB" in ans1
    assert "Iris Xe" in ans2
    assert called_tools == ["get_memory_info", "get_gpu_and_pci_info"]
