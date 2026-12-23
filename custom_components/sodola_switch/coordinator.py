"""Coordinate one poll for all entities."""
from __future__ import annotations
import asyncio
from datetime import timedelta
import logging
from time import monotonic

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .const import (DOMAIN, CONF_INTERVAL, CONF_METRICS, DEFAULT_INTERVAL, SYSTEM, IF_TABLE, IFX_TABLE, PHYSICAL, PHY_SENSOR, CPU_TABLE, STORAGE_TABLE)
from .model import add_rates, custom_values, is_sodola, parse_phy, parse_ports, parse_system, utilization
from .snmp import SnmpClient, SnmpError

_LOGGER = logging.getLogger(__name__)

async def read_system(client):
    response = await client.get(list(SYSTEM.values()))
    system = {name: response[oid] for name, oid in SYSTEM.items() if oid in response}
    if not system.get("description") or "uptime" not in system:
        raise SnmpError("SNMP system MIB unavailable")
    return system

class SodolaCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, client):
        self.entry = entry
        self.client = client
        self.last_time = None
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=timedelta(seconds=entry.options.get(CONF_INTERVAL, entry.data.get(CONF_INTERVAL, DEFAULT_INTERVAL))))

    async def _optional_walk(self, root):
        try:
            return await self.client.walk(root)
        except SnmpError:
            _LOGGER.debug("Optional SNMP subtree unavailable: %s", root)
            return {}

    async def _async_update_data(self):
        try:
            async with asyncio.timeout(45):
                system = await read_system(self.client)
                if not is_sodola(system):
                    raise SnmpError("Unexpected SNMP system identity")
                # Sequential walks avoid flooding small switch management CPUs.
                basic = await self._optional_walk(IF_TABLE)
                extended = await self._optional_walk(IFX_TABLE)
                physical = await self._optional_walk(PHYSICAL)
                phy = await self._optional_walk(PHY_SENSOR)
                cpu = await self._optional_walk(CPU_TABLE)
                storage = await self._optional_walk(STORAGE_TABLE)
                mappings = self.entry.options.get(CONF_METRICS, {})
                metrics = utilization(cpu, storage)
                if mappings:
                    try:
                        custom = await self.client.get(list(dict.fromkeys(spec["oid"] for spec in mappings.values())))
                    except SnmpError:
                        custom = {}
                    metrics.update(custom_values(mappings, custom))
                info = parse_system(system, physical)
                ports = parse_ports(basic, extended)
                now = monotonic()
                previous = self.data or {}
                add_rates(ports, previous.get("ports", {}), now - self.last_time if self.last_time is not None else 0,
                          info.get("uptime"), previous.get("system", {}).get("uptime"))
                self.last_time = now
                return {"system": info, "ports": ports, "physical": parse_phy(phy, physical), "metrics": metrics}
        except (SnmpError, OSError, TimeoutError) as err:
            raise UpdateFailed("SODOLA switch SNMP polling failed") from err
