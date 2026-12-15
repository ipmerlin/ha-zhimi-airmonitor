from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN
from .client import MODEL


class MonitorEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        did = str(coordinator.device.did)
        self.key = key
        self._attr_unique_id = f"{did}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, did)}, manufacturer="Xiaomi",
            model=MODEL, name="Zhimi Air Monitor",
        )
