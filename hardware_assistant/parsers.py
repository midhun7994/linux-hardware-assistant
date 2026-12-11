"""Parsers that normalize raw Linux command outputs into structured dicts."""

from __future__ import annotations

import json
import re
from typing import Any


def _bytes_to_gib(num_bytes: int) -> float:
    return round(num_bytes / (1024 ** 3), 2)


def parse_lscpu_json(raw: str) -> dict[str, Any]:
    """Parse `lscpu -J` output into normalized CPU fields."""
    data = json.loads(raw)
    fields: dict[str, str] = {}
    for entry in data.get("lscpu", []):
        key = str(entry.get("field", "")).rstrip(":").strip()
        val = str(entry.get("data", "")).strip()
        if key:
            fields[key] = val

    return {
        "architecture": fields.get("Architecture"),
        "model_name": fields.get("Model name"),
        "vendor_id": fields.get("Vendor ID"),
        "cpus": int(fields["CPU(s)"]) if fields.get("CPU(s)", "").isdigit() else fields.get("CPU(s)"),
        "cores_per_socket": fields.get("Core(s) per socket"),
        "threads_per_core": fields.get("Thread(s) per core"),
        "sockets": fields.get("Socket(s)"),
        "max_mhz": fields.get("CPU max MHz"),
        "virtualization": fields.get("Virtualization"),
    }


def parse_free_bytes(raw: str) -> dict[str, Any]:
    """Parse `free -b` output into normalized memory/swap sizes in bytes and GiB."""
    result: dict[str, Any] = {}
    for line in raw.splitlines():
        parts = line.split()
        if not parts:
            continue
        label = parts[0].rstrip(":").lower()
        if label == "mem" and len(parts) >= 4:
            total = int(parts[1])
            used = int(parts[2])
            free = int(parts[3])
            available = int(parts[6]) if len(parts) >= 7 else free
            result["memory"] = {
                "total_bytes": total,
                "total_gib": _bytes_to_gib(total),
                "used_bytes": used,
                "used_gib": _bytes_to_gib(used),
                "available_bytes": available,
                "available_gib": _bytes_to_gib(available),
            }
        elif label == "swap" and len(parts) >= 4:
            total = int(parts[1])
            used = int(parts[2])
            result["swap"] = {
                "total_bytes": total,
                "total_gib": _bytes_to_gib(total),
                "used_bytes": used,
                "used_gib": _bytes_to_gib(used),
            }
    return result


def parse_lsblk_json(raw: str) -> dict[str, Any]:
    """Parse `lsblk -J` output into a flat list of block devices."""
    data = json.loads(raw)
    devices: list[dict[str, Any]] = []

    def _walk(items: list[dict[str, Any]], parent: str | None = None) -> None:
        for item in items:
            tran = item.get("tran")
            rota = item.get("rota")
            is_nvme = (tran == "nvme") or str(item.get("name", "")).startswith("nvme")
            devices.append(
                {
                    "name": item.get("name"),
                    "parent": parent,
                    "size": item.get("size"),
                    "type": item.get("type"),
                    "mountpoint": item.get("mountpoint"),
                    "model": (item.get("model") or "").strip() or None,
                    "transport": tran,
                    "rotational": rota,
                    "is_nvme": is_nvme,
                    "removable": item.get("rm"),
                }
            )
            children = item.get("children") or []
            if children:
                _walk(children, parent=item.get("name"))

    _walk(data.get("blockdevices", []))
    return {"devices": devices}


def parse_lspci_vmm(raw: str) -> dict[str, Any]:
    """Parse `lspci -vmm` output into structured PCI device records."""
    devices: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in raw.splitlines():
        if not line.strip():
            if current:
                devices.append(current)
                current = {}
            continue
        if ":" in line:
            key, val = line.split(":", 1)
            current[key.strip().lower()] = val.strip()
    if current:
        devices.append(current)

    gpus = [
        d
        for d in devices
        if any(
            k in d.get("class", "").lower()
            for k in ("vga", "3d", "display", "graphics")
        )
    ]
    return {"devices": devices, "gpus": gpus}


def parse_dmidecode_memory(raw: str) -> dict[str, Any]:
    """Parse `dmidecode -t memory` output for capacity, slots, and DIMMs."""
    max_capacity: str | None = None
    num_slots: int | None = None
    dimms: list[dict[str, Any]] = []

    blocks = re.split(r"\nHandle\s+0x[0-9A-Fa-f]+", raw)
    for block in blocks:
        if "Physical Memory Array" in block:
            m_cap = re.search(r"Maximum Capacity:\s*(.+)", block)
            m_slots = re.search(r"Number Of Devices:\s*(\d+)", block)
            if m_cap:
                max_capacity = m_cap.group(1).strip()
            if m_slots:
                num_slots = int(m_slots.group(1))
        elif "Memory Device" in block:
            size_m = re.search(r"Size:\s*(.+)", block)
            loc_m = re.search(r"Locator:\s*(.+)", block)
            type_m = re.search(r"Type:\s*(.+)", block)
            speed_m = re.search(r"Speed:\s*(.+)", block)
            size_val = size_m.group(1).strip() if size_m else "Unknown"
            installed = not size_val.lower().startswith("no module")
            dimms.append(
                {
                    "locator": loc_m.group(1).strip() if loc_m else None,
                    "size": size_val,
                    "installed": installed,
                    "type": type_m.group(1).strip() if type_m else None,
                    "speed": speed_m.group(1).strip() if speed_m else None,
                }
            )

    installed_count = sum(1 for d in dimms if d["installed"])
    return {
        "max_capacity": max_capacity,
        "total_slots": num_slots if num_slots is not None else len(dimms),
        "slots_used": installed_count,
        "slots_free": (
            (num_slots - installed_count)
            if num_slots is not None
            else max(0, len(dimms) - installed_count)
        ),
        "dimms": dimms,
    }
