"""Ethernet link and administrative status."""
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.entity import EntityCategory
from .entity import SodolaEntity, discover_entities

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data

    def build():
        entities = [PortStatus(coordinator, idx, port["name"], key)
                for idx, port in coordinator.data["ports"].items()
                for key in ("link", "admin") if port.get(key) is not None]

        entities.extend(FiberStatus(coordinator, idx, key)
                        for idx in coordinator.data.get("fiber", {})
                        for key in ("present", "loss"))
        return entities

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

class FiberStatus(SodolaEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, idx, key):
        super().__init__(coordinator, f"fiber_{idx}_{key}")
        self.idx, self.key = idx, key
        self._attr_name = f"TE{idx + 1} SFP " + ("module present" if key == "present" else "loss of signal")
        self._attr_device_class = BinarySensorDeviceClass.PLUG if key == "present" else BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self):
        return self.coordinator.data.get("fiber", {}).get(self.idx, {}).get(self.key)

    @property
    def available(self):
        return super().available and self.is_on is not None

    @property
    def extra_state_attributes(self):
        return {"source": "web_api", "optical_port": f"TE{self.idx + 1}"}
