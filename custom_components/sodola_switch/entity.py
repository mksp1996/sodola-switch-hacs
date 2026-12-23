"""Shared device and discovery helpers."""
from homeassistant.const import CONF_HOST
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN

class SodolaEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        entry = coordinator.entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        system = coordinator.data["system"]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=system.get("name") or entry.title,
            manufacturer="SODOLA",
            model=system.get("model"),
            sw_version=system.get("firmware"),
            serial_number=system.get("serial"),
            configuration_url=f"http://{entry.data[CONF_HOST]}/",
        )

def discover_entities(entry, coordinator, async_add_entities, build):
    """Add newly discovered entities once, including after temporary failures."""
    added = set()

    def refresh():
        candidates = build()
        entities = []
        for entity in candidates:
            if entity.unique_id not in added:
                added.add(entity.unique_id)
                entities.append(entity)
        if entities:
            async_add_entities(entities)

    refresh()
    entry.async_on_unload(coordinator.async_add_listener(refresh))
