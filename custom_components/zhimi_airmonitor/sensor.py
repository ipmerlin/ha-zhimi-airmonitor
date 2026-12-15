from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from .entity import MonitorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([AirQuality(entry.runtime_data, "aqi"), Battery(entry.runtime_data, "battery")])


class Reading(MonitorEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        return self.coordinator.data[self.key]


class AirQuality(Reading):
    _attr_device_class = SensorDeviceClass.AQI


class Battery(Reading):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
