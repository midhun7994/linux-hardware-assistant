"""Tool definitions and dispatchers for the hardware Q&A assistant."""

from __future__ import annotations

from typing import Any, Callable

from hardware_assistant.parsers import (
    parse_dmidecode_memory,
    parse_free_bytes,
    parse_lsblk_json,
    parse_lscpu_json,
    parse_lspci_vmm,
)
from hardware_assistant.runner import read_safe_sysfs, run_safe_command


def get_cpu_info() -> dict[str, Any]:
    res = run_safe_command("lscpu")
    if res.ok:
        return {"status": "ok", "source": "lscpu -J", "data": parse_lscpu_json(res.stdout)}

    # Fallback to /proc/cpuinfo if lscpu is missing or failed
    proc_res = read_safe_sysfs("/proc/cpuinfo")
    if proc_res.ok:
        return {
            "status": "ok",
            "source": "/proc/cpuinfo",
            "note": f"lscpu unavailable ({res.status}); returning raw /proc/cpuinfo.",
            "raw": proc_res.stdout[:4000],
        }
    return {"status": res.status, "error": res.note}


def get_memory_info() -> dict[str, Any]:
    output: dict[str, Any] = {"status": "ok"}

    free_res = run_safe_command("free")
    if free_res.ok:
        output["runtime_memory"] = parse_free_bytes(free_res.stdout)
    else:
        meminfo = read_safe_sysfs("/proc/meminfo")
        output["runtime_memory"] = (
            {"raw_meminfo": meminfo.stdout[:2000]} if meminfo.ok else {"status": free_res.status, "note": free_res.note}
        )

    dmi_res = run_safe_command("dmidecode_memory")
    if dmi_res.ok:
        output["hardware_slots"] = parse_dmidecode_memory(dmi_res.stdout)
    else:
        output["hardware_slots"] = {
            "status": dmi_res.status,
            "note": dmi_res.note or "Unable to read physical DIMM slots or max board capacity.",
        }

    return output


def get_storage_info() -> dict[str, Any]:
    res = run_safe_command("lsblk")
    if res.ok:
        return {"status": "ok", "source": "lsblk -J", "data": parse_lsblk_json(res.stdout)}
    return {"status": res.status, "error": res.note}


def get_gpu_and_pci_info() -> dict[str, Any]:
    res = run_safe_command("lspci")
    if res.ok:
        return {"status": "ok", "source": "lspci -vmm", "data": parse_lspci_vmm(res.stdout)}
    return {"status": res.status, "error": res.note}


def get_usb_devices() -> dict[str, Any]:
    res = run_safe_command("lsusb")
    if res.ok:
        lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
        return {"status": "ok", "source": "lsusb", "devices": lines}
    return {"status": res.status, "error": res.note}


def get_system_info() -> dict[str, Any]:
    uname_res = run_safe_command("uname")
    vendor_res = read_safe_sysfs("/sys/class/dmi/id/sys_vendor")
    product_res = read_safe_sysfs("/sys/class/dmi/id/product_name")
    return {
        "status": "ok" if uname_res.ok else uname_res.status,
        "uname": uname_res.stdout.strip() if uname_res.ok else uname_res.note,
        "sys_vendor": vendor_res.stdout.strip() if vendor_res.ok else None,
        "product_name": product_res.stdout.strip() if product_res.ok else None,
    }


def get_battery_and_thermals() -> dict[str, Any]:
    sensors_res = run_safe_command("sensors")
    battery_res = run_safe_command("upower_battery")
    return {
        "sensors": sensors_res.stdout[:3000] if sensors_res.ok else {"status": sensors_res.status, "note": sensors_res.note},
        "battery": battery_res.stdout[:3000] if battery_res.ok else {"status": battery_res.status, "note": battery_res.note},
    }


TOOL_REGISTRY: dict[str, Callable[[], dict[str, Any]]] = {
    "get_cpu_info": get_cpu_info,
    "get_memory_info": get_memory_info,
    "get_storage_info": get_storage_info,
    "get_gpu_and_pci_info": get_gpu_and_pci_info,
    "get_usb_devices": get_usb_devices,
    "get_system_info": get_system_info,
    "get_battery_and_thermals": get_battery_and_thermals,
}

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_cpu_info",
            "description": "Inspect CPU model, architecture, cores, threads, and virtualization support.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_memory_info",
            "description": "Inspect installed RAM, available memory, swap, physical DIMM slots, and max supported capacity.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_storage_info",
            "description": "Inspect disks, partitions, SSD/NVMe vs HDD status, transport, model, and mountpoints.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_gpu_and_pci_info",
            "description": "Inspect GPUs (integrated/discrete) and PCIe devices.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_usb_devices",
            "description": "List connected USB devices.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_info",
            "description": "Inspect OS kernel, architecture, and laptop vendor/model.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_battery_and_thermals",
            "description": "Inspect battery health/charge and temperature sensors.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


def execute_tool(name: str) -> dict[str, Any]:
    """Execute a registered hardware inspection tool by name."""
    fn = TOOL_REGISTRY.get(name)
    if fn is None:
        return {"status": "error", "error": f"Unknown tool: {name}"}
    return fn()
