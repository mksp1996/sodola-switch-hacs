"""Ethernet link and administrative status."""
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.entity import EntityCategory
from .entity import SodolaEntity, discover_entities

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data

    def build():
        return [PortStatus(coordinator, idx, port["name"], key)
                for idx, port in coordinator.data["ports"].items()
                for key in ("link", "admin") if port.get(key) is not None]

    discover_entities(entry, coordinator, async_add_entities, build)

class PortStatus(SodolaEntity, BinarySensorEntity):
    def __init__(self, coordinator, idx, name, key):
        super().__init__(coordinator, f"port_{idx}_{key}")
        self.idx, self.key = idx, key
        self._attr_name = f"{name} {'Link' if key == 'link' else 'Admin enabled'}"
        if key == "link":
            self._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
        else:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self):
        value = self.coordinator.data["ports"].get(self.idx, {}).get(self.key)
        return value == 1 if value is not None else None

    @property
    def available(self):
        value = self.coordinator.data["ports"].get(self.idx, {}).get(self.key)
        return super().available and value in ((1, 2, 3, 5, 6, 7) if self.key == "link" else (1, 2, 3))
