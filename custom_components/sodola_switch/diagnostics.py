"""Privacy-conscious diagnostics; do not dump raw SNMP or credentials."""
from .const import CONF_INTERVAL, CONF_METRICS, DEFAULT_INTERVAL

async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    data = coordinator.data or {}
    return {
        "last_update_success": coordinator.last_update_success,
        "interval": entry.options.get(CONF_INTERVAL, entry.data.get(CONF_INTERVAL, DEFAULT_INTERVAL)),
        "model": data.get("system", {}).get("model"),
        "system_oid": data.get("system", {}).get("object_id"),
        "system_fields": sorted(data.get("system", {})),
        "port_fields": {str(idx): sorted(k for k, v in p.items() if v is not None and k not in ("name", "alias")) for idx, p in data.get("ports", {}).items()},
        "physical_sensor_types": [s["kind"] for s in data.get("physical", {}).values()],
        "available_metrics": [k for k, v in data.get("metrics", {}).items() if v is not None],
        "metric_sources": data.get("metric_sources", {}),
        "firmware_catalog_status": data.get("firmware_catalog", {}).get("status"),
        "custom_metric_keys": sorted(entry.options.get(CONF_METRICS, {})),
    }
