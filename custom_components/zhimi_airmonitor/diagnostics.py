"""Read-only, on-demand diagnostics. Never export raw miIO.info or entry data."""
import re

from .client import MODEL, MethodUnavailable, MonitorError


def _read(device, method):
    try:
        value = device.call(method, [])
    except MethodUnavailable:
        return "unsupported"
    except (OSError, MonitorError):
        return "unavailable"
    if isinstance(value, list) and len(value) == 1:
        return value[0]
    return value


def _diagnose(device):
    info = _read(device, "miIO.info")
    if not isinstance(info, dict) or info.get("model") != MODEL:
        return {"error": "could_not_confirm_model"}
    report = {"model": MODEL}
    for key in ("fw_ver", "hw_ver"):
        value = info.get(key)
        if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9._-]{1,24}", value):
            report[key] = value
    state = _read(device, "miIO.get_ota_state")
    report["ota_state"] = state if state in (
        "idle", "downloading", "downloaded", "installing", "installed",
        "failed", "busy", "unsupported", "unavailable"
    ) else "unknown"
    if state in ("downloading", "installing"):
        progress = _read(device, "miIO.get_ota_progress")
        if type(progress) is int and 0 <= progress <= 100:
            report["ota_progress"] = progress
    try:
        props = device.status()
    except (OSError, MonitorError):
        return report
    if props.get("usb_state") in ("on", "off"):
        report["usb_state"] = props["usb_state"]
    battery = props.get("battery")
    if type(battery) is int and 0 <= battery <= 100:
        report["battery"] = battery
    return report


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    async with coordinator.lock:
        return await hass.async_add_executor_job(_diagnose, coordinator.device)
