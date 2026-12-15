from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from .entity import MonitorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([UsbPower(entry.runtime_data, "usb_state")])


class UsbPower(MonitorEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.POWER

    @property
    def is_on(self):
        return {"on": True, "off": False}.get(self.coordinator.data[self.key])
