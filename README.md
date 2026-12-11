# Linux Hardware Q&A Assistant

A command-line assistant that answers questions about a Linux machine using
read-only hardware inspection tools and a tool-capable language model. It uses
Ollama by default and also supports OpenAI-compatible endpoints.

## Requirements

- Linux and Python 3.10 or newer.
- An Ollama server with a tool-capable model available (default: `llama3.1`),
  or an OpenAI-compatible API endpoint.
- Standard Linux utilities such as `lscpu`, `free`, and `lsblk`. Optional
  utilities include `lspci`, `lsusb`, `dmidecode`, `sensors`, and `upower`.
  Availability and permissions vary by machine; unavailable information is
  reported instead of guessed. Physical memory details may require elevated
  privileges. Do not run the assistant as root unless you understand the risks.

## Installation and use

From the project directory on Linux:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
hw-ask
```

Start Ollama and make the chosen model available before asking a question. To
select a model, endpoint, or ask a single question:

```sh
hw-ask --model llama3.1 --ask "What CPU does this machine have?"
hw-ask --provider openai --model MODEL --base-url URL
```

For an authenticated OpenAI-compatible endpoint, set `OPENAI_API_KEY` in the
environment. Hardware details sent to a remote endpoint leave the machine;
use a local endpoint if that is not appropriate. In interactive mode, `/help`
lists commands and `/exit` quits.

The assistant inspects the environment where it runs. A virtual machine or
container may expose only part of the host hardware. Windows is not a
supported environment for these Linux-specific inspections.

## Tests

Install pytest in your development environment and run `pytest -q`. Passing
the tests does not replace an end-to-end check on the target Linux machine.
