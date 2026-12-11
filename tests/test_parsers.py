"""Tests for Linux command output parsers."""

from hardware_assistant.parsers import (
    parse_dmidecode_memory,
    parse_free_bytes,
    parse_lsblk_json,
    parse_lscpu_json,
    parse_lspci_vmm,
)


def test_parse_lscpu_json():
    raw = """
    {
      "lscpu": [
        {"field": "Architecture:", "data": "x86_64"},
        {"field": "Model name:", "data": "AMD Ryzen 7 7840U"},
        {"field": "CPU(s):", "data": "16"},
        {"field": "Core(s) per socket:", "data": "8"}
      ]
    }
    """
    parsed = parse_lscpu_json(raw)
    assert parsed["architecture"] == "x86_64"
    assert parsed["model_name"] == "AMD Ryzen 7 7840U"
    assert parsed["cpus"] == 16


def test_parse_free_bytes():
    raw = (
        "               total        used        free      shared  buff/cache   available\n"
        "Mem:     17179869184  4294967296  8589934592   134217728  4294967296 12884901888\n"
        "Swap:     4294967296           0  4294967296\n"
    )
    parsed = parse_free_bytes(raw)
    assert parsed["memory"]["total_gib"] == 16.0
    assert parsed["memory"]["available_gib"] == 12.0
    assert parsed["swap"]["total_gib"] == 4.0


def test_parse_lsblk_json():
    raw = """
    {
      "blockdevices": [
        {
          "name": "nvme0n1",
          "size": "931.5G",
          "type": "disk",
          "mountpoint": null,
          "model": "Samsung SSD 980 PRO 1TB",
          "tran": "nvme",
          "rota": false,
          "rm": false,
          "children": [
            {"name": "nvme0n1p1", "size": "931G", "type": "part", "mountpoint": "/"}
          ]
        }
      ]
    }
    """
    parsed = parse_lsblk_json(raw)
    assert len(parsed["devices"]) == 2
    disk = parsed["devices"][0]
    assert disk["is_nvme"] is True
    assert disk["model"] == "Samsung SSD 980 PRO 1TB"


def test_parse_lspci_vmm():
    raw = (
        "Slot:\t00:02.0\n"
        "Class:\tVGA compatible controller\n"
        "Vendor:\tIntel Corporation\n"
        "Device:\tIris Xe Graphics\n\n"
        "Slot:\t00:14.0\n"
        "Class:\tUSB controller\n"
        "Vendor:\tIntel Corporation\n"
        "Device:\tTiger Lake-LP USB 3.2\n"
    )
    parsed = parse_lspci_vmm(raw)
    assert len(parsed["devices"]) == 2
    assert len(parsed["gpus"]) == 1
    assert parsed["gpus"][0]["device"] == "Iris Xe Graphics"


def test_parse_dmidecode_memory():
    raw = """
Handle 0x0010, DMI type 16, 23 bytes
Physical Memory Array
\tMaximum Capacity: 64 GB
\tNumber Of Devices: 2

Handle 0x0011, DMI type 17, 92 bytes
Memory Device
\tSize: 16 GB
\tLocator: DIMM A
\tType: DDR5
\tSpeed: 5600 MT/s

Handle 0x0012, DMI type 17, 92 bytes
Memory Device
\tSize: No Module Installed
\tLocator: DIMM B
"""
    parsed = parse_dmidecode_memory(raw)
    assert parsed["max_capacity"] == "64 GB"
    assert parsed["total_slots"] == 2
    assert parsed["slots_used"] == 1
    assert parsed["slots_free"] == 1
