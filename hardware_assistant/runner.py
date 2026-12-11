"""Safe, read-only, allow-listed system inspection runner.

No arbitrary shell execution is permitted:
- Every command is looked up in ALLOWED_COMMANDS (fixed argv tuples).
- subprocess.run is always called with shell=False and stdin=DEVNULL.
- /proc and /sys reads are restricted to explicit allow-listed prefixes.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from typing import Literal

Status = Literal["ok", "permission_denied", "missing_tool", "timeout", "error", "disallowed"]


@dataclass(frozen=True)
class CommandResult:
    ok: bool
    status: Status
    stdout: str = ""
    stderr: str = ""
    returncode: int | None = None
    command: tuple[str, ...] = ()
    note: str = ""


# Fixed, read-only command allow-list. No user/LLM-supplied arguments are interpolated.
ALLOWED_COMMANDS: dict[str, tuple[str, ...]] = {
    "lscpu": ("lscpu", "-J"),
    "lscpu_text": ("lscpu",),
    "free": ("free", "-b"),
    "lsblk": ("lsblk", "-J", "-o", "NAME,SIZE,TYPE,MOUNTPOINT,MODEL,TRAN,ROTA,RM"),
    "lspci": ("lspci", "-vmm"),
    "lsusb": ("lsusb",),
    "dmidecode_memory": ("dmidecode", "-t", "memory"),
    "dmidecode_system": ("dmidecode", "-t", "system"),
    "uname": ("uname", "-a"),
    "sensors": ("sensors", "-j"),
    "upower_battery": ("upower", "-i", "/org/freedesktop/UPower/devices/battery_BAT0"),
}

ALLOWED_SYS_PREFIXES: tuple[str, ...] = (
    "/proc/cpuinfo",
    "/proc/meminfo",
    "/proc/version",
    "/sys/class/dmi/id/",
    "/sys/class/thermal/",
    "/sys/class/power_supply/",
    "/sys/block/",
)


def _is_permission_error(stderr: str, returncode: int | None) -> bool:
    lowered = stderr.lower()
    return (
        returncode in (1, 13)
        and any(
            marker in lowered
            for marker in (
                "permission denied",
                "operation not permitted",
                "/dev/mem",
                "are you root",
                "must be root",
            )
        )
    )


def run_safe_command(name: str, timeout: float = 5.0) -> CommandResult:
    """Execute an allow-listed read-only system command."""
    argv = ALLOWED_COMMANDS.get(name)
    if argv is None:
        return CommandResult(
            ok=False,
            status="disallowed",
            note=f"Command '{name}' is not in the read-only allow-list.",
        )

    try:
        proc = subprocess.run(
            argv,
            shell=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError:
        return CommandResult(
            ok=False,
            status="missing_tool",
            command=argv,
            note=f"Tool '{argv[0]}' is not installed on this system.",
        )
    except PermissionError as exc:
        return CommandResult(
            ok=False,
            status="permission_denied",
            command=argv,
            stderr=str(exc),
            note=f"Permission denied running '{' '.join(argv)}'.",
        )
    except subprocess.TimeoutExpired:
        return CommandResult(
            ok=False,
            status="timeout",
            command=argv,
            note=f"Command '{' '.join(argv)}' timed out after {timeout}s.",
        )
    except OSError as exc:
        return CommandResult(
            ok=False,
            status="error",
            command=argv,
            stderr=str(exc),
            note=f"OS error running '{' '.join(argv)}': {exc}",
        )

    if proc.returncode == 0:
        return CommandResult(
            ok=True,
            status="ok",
            stdout=proc.stdout,
            stderr=proc.stderr,
            returncode=0,
            command=argv,
        )

    if _is_permission_error(proc.stderr, proc.returncode):
        return CommandResult(
            ok=False,
            status="permission_denied",
            stdout=proc.stdout,
            stderr=proc.stderr,
            returncode=proc.returncode,
            command=argv,
            note=(
                f"'{ ' '.join(argv) }' requires elevated privileges (root). "
                "Run with sudo if you want full hardware details, or rely on non-root fallbacks."
            ),
        )

    return CommandResult(
        ok=False,
        status="error",
        stdout=proc.stdout,
        stderr=proc.stderr,
        returncode=proc.returncode,
        command=argv,
        note=f"Command exited with code {proc.returncode}.",
    )


def read_safe_sysfs(path: str, max_bytes: int = 16384) -> CommandResult:
    """Read an allow-listed /proc or /sys file safely."""
    normalized = os.path.normpath(path).replace("\\", "/")
    if not any(normalized == p or normalized.startswith(p) for p in ALLOWED_SYS_PREFIXES):
        return CommandResult(
            ok=False,
            status="disallowed",
            note=f"Path '{path}' is outside the /proc and /sys allow-list.",
        )

    try:
        with open(normalized, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read(max_bytes)
        return CommandResult(ok=True, status="ok", stdout=content, command=("read", normalized))
    except FileNotFoundError:
        return CommandResult(
            ok=False,
            status="missing_tool",
            note=f"Path '{normalized}' does not exist on this system.",
        )
    except PermissionError as exc:
        return CommandResult(
            ok=False,
            status="permission_denied",
            stderr=str(exc),
            note=f"Permission denied reading '{normalized}'.",
        )
    except OSError as exc:
        return CommandResult(
            ok=False,
            status="error",
            stderr=str(exc),
            note=f"Error reading '{normalized}': {exc}",
        )
