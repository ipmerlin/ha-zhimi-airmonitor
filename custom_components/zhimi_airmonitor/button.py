from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from .entity import MonitorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([SetTimezone(entry.runtime_data, "timezone")])


class SetTimezone(MonitorEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:clock-check-outline"

    async def async_press(self):
        await self.coordinator.command(self.coordinator.device.timezone, self.hass.config.time_zone)
