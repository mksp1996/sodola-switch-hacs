"""Coordinate one poll for all entities."""
from __future__ import annotations
import asyncio
import aiohttp
from homeassistant.const import CONF_HOST
from .web import WebClient
from datetime import timedelta
import logging
from time import monotonic

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .const import (DOMAIN, CONF_INTERVAL, CONF_METRICS, DEFAULT_INTERVAL, SYSTEM, IF_TABLE, IFX_TABLE, PHYSICAL, PHY_SENSOR, CPU_TABLE, STORAGE_TABLE, UCD_CPU_IDLE, UCD_RAM_TOTAL, UCD_RAM_AVAILABLE, CONF_FIRMWARE_CHECK, CONF_FIRMWARE_OID)
from .model import add_rates, custom_values, is_sodola, parse_phy, parse_ports, parse_system, utilization, ucd_utilization, metric_snapshot
from .firmware import is_target_model
from .firmware_catalog import FirmwareCatalog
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
        self.web = WebClient(entry.data[CONF_HOST], entry.options.get('web_username', 'admin'), entry.options['web_password']) if entry.options.get('web_password') else None
        self.firmware_catalog = FirmwareCatalog(hass)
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
                standard = utilization(cpu, storage)
                # Only request alternate resource scalars for missing standard readings.
                ucd_oids = []
                if "cpu_usage" not in standard and "cpu_usage" not in mappings:
                    ucd_oids.append(UCD_CPU_IDLE)
                if "memory_usage" not in standard and "memory_usage" not in mappings:
                    ucd_oids.extend((UCD_RAM_TOTAL, UCD_RAM_AVAILABLE))
                firmware_oid = self.entry.options.get(CONF_FIRMWARE_OID)
                oids = list(dict.fromkeys(ucd_oids + [spec["oid"] for spec in mappings.values()] + ([firmware_oid] if firmware_oid else [])))
                try:
                    custom = await self.client.get(oids) if oids else {}
                except SnmpError:
                    custom = {}
                metrics, sources = metric_snapshot(standard, ucd_utilization(custom), custom_values(mappings, custom))
                info = parse_system(system, physical)
                if firmware_oid and custom.get(firmware_oid):
                    info["firmware"] = str(custom[firmware_oid])
                ports = parse_ports(basic, extended)
                now = monotonic()
                previous = self.data or {}
                add_rates(ports, previous.get("ports", {}), now - self.last_time if self.last_time is not None else 0,
                          info.get("uptime"), previous.get("system", {}).get("uptime"))
                self.last_time = now
                result = {"system": info, "ports": ports, "physical": parse_phy(phy, physical), "metrics": metrics, "metric_sources": sources}
            if self.web:
                try:
                    async with asyncio.timeout(20):
                        web_metrics = await self.web.read()
                    for key, value in web_metrics.items():
                        if key not in mappings:
                            result["metrics"][key] = value
                            result["metric_sources"][key] = "web_api"
                except (aiohttp.ClientError, OSError, ValueError, KeyError, TypeError, TimeoutError):
                    _LOGGER.debug("Optional SODOLA web telemetry unavailable")
            # Optical telemetry is optional and isolated from SNMP and CPU/RAM.
            result["fiber"] = {}
            if self.web and is_target_model(info):
                try:
                    async with asyncio.timeout(18):
                        result["fiber"] = await self.web.read_fiber()
                except (aiohttp.ClientError, OSError, ValueError, KeyError, TypeError, TimeoutError):
                    _LOGGER.debug("Optional SODOLA optical telemetry unavailable")
            # Vendor catalog is independent of the local SNMP timeout. A failure
            # never makes the device's SNMP sensors unavailable.
            result["firmware_catalog"] = await self.firmware_catalog.check(
                self.entry.options.get(CONF_FIRMWARE_CHECK, False), is_target_model(info)
            )
            return result
        except (SnmpError, OSError, TimeoutError) as err:
            raise UpdateFailed("SODOLA switch SNMP polling failed") from err
