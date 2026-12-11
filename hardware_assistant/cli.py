"""CLI chat interface for the local Linux Hardware Q&A Assistant."""

from __future__ import annotations

import argparse
import sys

from hardware_assistant.agent import HardwareAgent
from hardware_assistant.llm import LLMClient, OllamaClient, OpenAICompatibleClient
from hardware_assistant.tools import TOOL_REGISTRY


def build_client(provider: str, model: str | None, base_url: str | None) -> LLMClient:
    if provider == "ollama":
        return OllamaClient(
            model=model or "llama3.1",
            base_url=base_url or "http://localhost:11434",
        )
    if provider == "openai":
        return OpenAICompatibleClient(
            model=model or "gpt-4o-mini",
            base_url=base_url or "https://api.openai.com/v1",
        )
    raise ValueError(f"Unsupported provider: {provider}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="hw-ask",
        description="Local-first Linux Hardware Q&A Assistant",
    )
    parser.add_argument(
        "--provider",
        choices=["ollama", "openai"],
        default="ollama",
        help="LLM backend (default: ollama for local privacy)",
    )
    parser.add_argument("--model", help="Model name for the selected provider")
    parser.add_argument("--base-url", help="Custom API base URL")
    parser.add_argument("--ask", help="Ask a single question and exit")
    args = parser.parse_args(argv)

    client = build_client(args.provider, args.model, args.base_url)
    agent = HardwareAgent(
        llm=client,
        on_tool_call=lambda name: print(f"  [inspecting: {name}]", file=sys.stderr),
    )

    if args.ask:
        try:
            print(agent.ask(args.ask))
            return 0
        except RuntimeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    print("Linux Hardware Q&A Assistant (type /help for commands, /exit to quit)")
    while True:
        try:
            user_input = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0

        if not user_input:
            continue
        if user_input in ("/exit", "/quit"):
            print("Goodbye.")
            return 0
        if user_input == "/clear":
            agent.reset()
            print("Conversation cleared.")
            continue
        if user_input == "/tools":
            print("Available read-only tools:", ", ".join(sorted(TOOL_REGISTRY)))
            continue
        if user_input == "/help":
            print("Commands: /tools (list tools), /clear (reset chat), /exit (quit)")
            continue

        try:
            answer = agent.ask(user_input)
            print(f"\nAssistant: {answer}")
        except RuntimeError as exc:
            print(f"\nError: {exc}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
