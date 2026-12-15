"""Zhimi Air Monitor Local."""
import asyncio
from datetime import timedelta
import logging

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import Monitor, MonitorError, TimezoneUnavailable

DOMAIN = "zhimi_airmonitor"
PLATFORMS = ["sensor", "binary_sensor", "switch", "button"]


class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN,
                         config_entry=entry, update_interval=timedelta(seconds=30))
        self.device = Monitor(entry.data["host"], entry.data["token"], int(entry.unique_id))
        self.lock = asyncio.Lock()
        self.ota_active = False

    async def _async_update_data(self):
        async with self.lock:
            try:
                return await self.hass.async_add_executor_job(self.device.status)
            except (MonitorError, OSError) as exc:
                raise UpdateFailed(str(exc)) from exc

    async def command(self, func, *args):
        async with self.lock:
            if self.ota_active:
                raise HomeAssistantError("OTA in progress")
            try:
                await self.hass.async_add_executor_job(func, *args)
            except TimezoneUnavailable as exc:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="timezone_unavailable",
                    translation_placeholders={"firmware": exc.firmware},
                ) from exc
            except (MonitorError, OSError) as exc:
                raise HomeAssistantError(str(exc)) from exc
        await self.async_request_refresh()


async def async_setup_entry(hass, entry):
    coordinator = Coordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    if entry.runtime_data.ota_active:
        return False
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
