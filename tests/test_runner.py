"""Tests for safe, allow-listed command execution and /proc,/sys reads."""

import subprocess
from unittest.mock import patch

from hardware_assistant.runner import read_safe_sysfs, run_safe_command


def test_disallowed_command_is_rejected():
    res = run_safe_command("rm -rf /")
    assert not res.ok
    assert res.status == "disallowed"


def test_disallowed_sysfs_path_is_rejected():
    res = read_safe_sysfs("/etc/passwd")
    assert not res.ok
    assert res.status == "disallowed"


def test_path_traversal_is_rejected():
    res = read_safe_sysfs("/proc/../../etc/shadow")
    assert not res.ok
    assert res.status == "disallowed"


def test_missing_tool_returns_missing_tool_status():
    with patch("hardware_assistant.runner.subprocess.run", side_effect=FileNotFoundError):
        res = run_safe_command("lscpu")
    assert not res.ok
    assert res.status == "missing_tool"


def test_permission_denied_detected_for_dmidecode():
    fake_proc = subprocess.CompletedProcess(
        args=("dmidecode", "-t", "memory"),
        returncode=1,
        stdout="",
        stderr="/dev/mem: Permission denied",
    )
    with patch("hardware_assistant.runner.subprocess.run", return_value=fake_proc):
        res = run_safe_command("dmidecode_memory")
    assert not res.ok
    assert res.status == "permission_denied"
    assert "root" in res.note.lower()
