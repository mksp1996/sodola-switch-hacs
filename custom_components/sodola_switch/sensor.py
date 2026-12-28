"""System, port and hardware sensors."""
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfDataRate, UnitOfInformation, UnitOfTemperature, UnitOfTime
from homeassistant.helpers.entity import EntityCategory
from .const import METRICS, FIRMWARE_CATALOG_URL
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
FIBER_FIELDS = {
    "temperature": ("SFP temperature", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT),
    "voltage": ("SFP voltage", "V", SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT),
    "current": ("SFP current", "mA", SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT),
    "tx_power": ("SFP optical TX power", "mW", SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT),
    "rx_power": ("SFP optical RX power", "mW", SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT),
    "wavelength": ("SFP wavelength", "nm", None, None),
    "bitrate": ("SFP nominal bitrate", UnitOfDataRate.MEGABITS_PER_SECOND, SensorDeviceClass.DATA_RATE, None),
    **{key: ("SFP " + label, None, None, None) for key, label in (
        ("transceiver", "transceiver"), ("connector", "connector"), ("standard", "standard"),
        ("media", "transmission media"), ("vendor_oui", "vendor OUI"), ("vendor_name", "vendor"),
        ("vendor_part", "part number"), ("vendor_revision", "revision"),
        ("vendor_serial", "serial number"), ("date_code", "date code"),
    )},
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
        for idx in data.get("fiber", {}):
            for key, desc in FIBER_FIELDS.items():
                entities.append(SodolaSensor(coordinator, "fiber", key, desc, idx, f"TE{idx + 1}", diagnostic=True))
        for idx, item in data["physical"].items():
            unit, device_class = KIND[item["kind"]]
            entities.append(SodolaSensor(coordinator, "physical", "value",
                            (item["name"], unit, device_class, SensorStateClass.MEASUREMENT), idx))
        entities.append(SodolaSensor(coordinator, "firmware_catalog", "status", ("Firmware catalog status", None, None, None), diagnostic=True))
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
        if section == "metrics" and key in ("cpu_usage", "memory_usage"):
            self._attr_translation_key = key
            del self._attr_name
        elif section == "firmware_catalog":
            self._attr_translation_key = "firmware_catalog_status"
            del self._attr_name
            self._attr_options = ["disabled", "not_checked", "unsupported_model", "not_listed", "ambiguous", "no_public_update", "firmware_listed", "check_failed"]
            device_class = SensorDeviceClass.ENUM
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
        if self.section == "metrics":
            return {"source": self.coordinator.data.get("metric_sources", {}).get(self.key)}
        if self.section == "firmware_catalog":
            return {"official_catalog": FIRMWARE_CATALOG_URL, "error": self.coordinator.data.get("firmware_catalog", {}).get("error")}
        if self.section == "fiber":
            return {"source": "web_api", "optical_port": f"TE{self.idx + 1}"}
        if self.section != "ports":
            return None
        port = self.coordinator.data["ports"].get(self.idx, {})
        return {"if_index": self.idx, "alias": port.get("alias", "")}
