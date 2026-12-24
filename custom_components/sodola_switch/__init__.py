"""SODOLA Switch integration."""
from pathlib import Path
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from .const import CONF_COMMUNITY
from .coordinator import SodolaCoordinator
from .snmp import SnmpClient, SnmpError

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.UPDATE]

async def async_setup(hass, config):
    await hass.http.async_register_static_paths([
        StaticPathConfig("/sodola_switch/sodola-switch-card.js",
                         str(Path(__file__).parent / "www" / "sodola-switch-card.js"), False)
    ])
    return True

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = await hass.async_add_executor_job(SnmpClient, entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_COMMUNITY])
    try:
        await client.open()
        coordinator = SodolaCoordinator(hass, entry, client)
        await coordinator.async_config_entry_first_refresh()
    except SnmpError as err:
        client.close()
        raise ConfigEntryNotReady("Cannot connect to switch using SNMP") from err
    except BaseException:
        client.close()
        raise
    entry.runtime_data = coordinator
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        client.close()
        raise
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True

async def _reload(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        entry.runtime_data.client.close()
        return True
    return False
