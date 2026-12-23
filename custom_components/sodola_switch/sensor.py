"""System, port and hardware sensors."""
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfDataRate, UnitOfInformation, UnitOfTemperature, UnitOfTime
from homeassistant.helpers.entity import EntityCategory
from .const import METRICS
from .entity import SodolaEntity, discover_entities

SYSTEM_FIELDS = {
    "uptime": ("Uptime", UnitOfTime.SECONDS, SensorDeviceClass.DURATION, SensorStateClass.MEASUREMENT),
    "name": ("System name", None, None, None),
    "description": ("System description", None, None, None),
    "object_id": ("System OID", None, None, None),
    "location": ("System location", None, None, None),
    "contact": ("System contact", None, None, None),
    "firmware": ("Firmware", None, None, None),
    "serial": ("Serial number", None, None, None),
    "model": ("Model", None, None, None),
}
PORT_FIELDS = {
    "speed": ("Link speed", UnitOfDataRate.MEGABITS_PER_SECOND, SensorDeviceClass.DATA_RATE, SensorStateClass.MEASUREMENT),
    "rx_bytes": ("Received bytes", UnitOfInformation.BYTES, SensorDeviceClass.DATA_SIZE, SensorStateClass.TOTAL_INCREASING),
    "tx_bytes": ("Transmitted bytes", UnitOfInformation.BYTES, SensorDeviceClass.DATA_SIZE, SensorStateClass.TOTAL_INCREASING),
    "rx_rate": ("Download", UnitOfDataRate.MEGABITS_PER_SECOND, SensorDeviceClass.DATA_RATE, SensorStateClass.MEASUREMENT),
    "tx_rate": ("Upload", UnitOfDataRate.MEGABITS_PER_SECOND, SensorDeviceClass.DATA_RATE, SensorStateClass.MEASUREMENT),
    "rx_errors": ("Receive errors", None, None, SensorStateClass.TOTAL_INCREASING),
    "tx_errors": ("Transmit errors", None, None, SensorStateClass.TOTAL_INCREASING),
}
KIND = {
    "temperature": (UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    "rpm": ("rpm", None),
    "percent": (PERCENTAGE, None),
}

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data

    def build():
        data = coordinator.data
        entities = []
        for key, desc in SYSTEM_FIELDS.items():
            if key in data["system"]:
                entities.append(SodolaSensor(coordinator, "system", key, desc, diagnostic=True))
        for idx, port in data["ports"].items():
            for key, desc in PORT_FIELDS.items():
                # Rates exist only when their corresponding high-capacity counter exists.
                counter = key.replace("_rate", "_bytes")
                if key.endswith("_rate") and port.get(counter) is None:
                    continue
                if not key.endswith("_rate") and port.get(key) is None:
                    continue
                entities.append(SodolaSensor(coordinator, "ports", key, desc, idx, port["name"]))
        for idx, item in data["physical"].items():
            unit, device_class = KIND[item["kind"]]
            entities.append(SodolaSensor(coordinator, "physical", "value",
                            (item["name"], unit, device_class, SensorStateClass.MEASUREMENT), idx))
        for key in data["metrics"]:
            name, kind = METRICS[key]
            unit, device_class = KIND[kind]
            entities.append(SodolaSensor(coordinator, "metrics", key,
                            (name, unit, device_class, SensorStateClass.MEASUREMENT)))
        return entities

    discover_entities(entry, coordinator, async_add_entities, build)

class SodolaSensor(SodolaEntity, SensorEntity):
    def __init__(self, coordinator, section, key, desc, idx=None, prefix=None, diagnostic=False):
        super().__init__(coordinator, f"{section}_{idx}_{key}" if idx is not None else f"{section}_{key}")
        self.section, self.key, self.idx = section, key, idx
        name, unit, device_class, state_class = desc
        self._attr_name = f"{prefix} {name}" if prefix else name
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_state_class = state_class
        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if section == "ports" and not key.endswith("_rate"):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC if key.endswith("_errors") else None

    @property
    def native_value(self):
        section = self.coordinator.data.get(self.section, {})
        value = (section.get(self.idx, {}) if self.idx is not None else section).get(self.key)
        if value is not None and self.section == "ports" and self.key == "speed":
            return value / 1_000_000
        return value[:255] if isinstance(value, str) else value

    @property
    def available(self):
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self):
        if self.section != "ports":
            return None
        port = self.coordinator.data["ports"].get(self.idx, {})
        return {"if_index": self.idx, "alias": port.get("alias", "")}
