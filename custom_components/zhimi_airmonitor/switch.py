from homeassistant.components.switch import SwitchEntity
from .entity import MonitorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([MonitorSwitch(entry.runtime_data, key) for key in ("power", "time_state")])


class MonitorSwitch(MonitorEntity, SwitchEntity):
    @property
    def is_on(self):
        return {"on": True, "off": False}.get(self.coordinator.data[self.key])

    async def _set(self, value):
        await self.coordinator.command(self.coordinator.device.set, f"set_{self.key}", [value])

    async def async_turn_on(self, **kwargs):
        await self._set("on")

    async def async_turn_off(self, **kwargs):
        await self._set("off")
