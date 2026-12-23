"""UI config flow and optional vendor OID mapping."""
from __future__ import annotations
import asyncio
import json
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers import selector
from .const import DOMAIN, CONF_COMMUNITY, CONF_INTERVAL, CONF_METRICS, DEFAULT_INTERVAL, DEFAULT_PORT, CONF_FIRMWARE_CHECK, CONF_FIRMWARE_OID
from .coordinator import read_system
from .model import is_sodola, parse_metrics, normalize_oid
from .snmp import SnmpClient, SnmpError

def _schema(defaults):
    return vol.Schema({
        vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
        vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
        vol.Required(CONF_COMMUNITY): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
        vol.Optional(CONF_INTERVAL, default=defaults.get(CONF_INTERVAL, DEFAULT_INTERVAL)): vol.All(vol.Coerce(int), vol.Range(min=15, max=600)),
    })

class SodolaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip().lower().rstrip(".")
            user_input[CONF_HOST] = host
            if not host or any(c.isspace() for c in host) or any(c in host for c in "/:@"):
                errors[CONF_HOST] = "invalid_host"
            elif not user_input[CONF_COMMUNITY]:
                errors[CONF_COMMUNITY] = "invalid_community"
            else:
                await self.async_set_unique_id(f"{host}:{user_input[CONF_PORT]}")
                self._abort_if_unique_id_configured()
                client = await self.hass.async_add_executor_job(SnmpClient, host, user_input[CONF_PORT], user_input[CONF_COMMUNITY])
                try:
                    async with asyncio.timeout(15):
                        await client.open()
                        system = await read_system(client)
                    if not is_sodola(system):
                        errors["base"] = "unsupported"
                    else:
                        return self.async_create_entry(title=str(system.get("name") or host), data=user_input)
                except (SnmpError, OSError, TimeoutError):
                    errors["base"] = "cannot_connect"
                finally:
                    client.close()
        return self.async_show_form(step_id="user", data_schema=_schema(user_input or {}), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SodolaOptionsFlow()

class SodolaOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                mappings = parse_metrics(user_input.get(CONF_METRICS, "{}"))
                firmware_oid = user_input.get(CONF_FIRMWARE_OID, "").strip()
                if firmware_oid:
                    try:
                        firmware_oid = normalize_oid(firmware_oid)
                    except ValueError:
                        errors[CONF_FIRMWARE_OID] = "invalid_oid"
                if not errors:
                    return self.async_create_entry(title="", data={
                        CONF_INTERVAL: user_input[CONF_INTERVAL],
                        CONF_METRICS: mappings,
                        'web_username': user_input.get('web_username', 'admin'),
                        'web_password': user_input.get('web_password', ''),
                        CONF_FIRMWARE_CHECK: user_input.get(CONF_FIRMWARE_CHECK, False),
                        CONF_FIRMWARE_OID: firmware_oid,
                    })
            except (ValueError, TypeError, OverflowError):
                errors[CONF_METRICS] = "invalid_metrics"
        current = user_input or {
            CONF_INTERVAL: self.config_entry.options.get(CONF_INTERVAL, self.config_entry.data.get(CONF_INTERVAL, DEFAULT_INTERVAL)),
            CONF_METRICS: json.dumps(self.config_entry.options.get(CONF_METRICS, {}), indent=2),
            CONF_FIRMWARE_CHECK: self.config_entry.options.get(CONF_FIRMWARE_CHECK, False),
            CONF_FIRMWARE_OID: self.config_entry.options.get(CONF_FIRMWARE_OID, ""),
        }
        schema = vol.Schema({
            vol.Required(CONF_INTERVAL, default=current[CONF_INTERVAL]): vol.All(vol.Coerce(int), vol.Range(min=15, max=600)),
            vol.Optional(CONF_FIRMWARE_CHECK, default=current.get(CONF_FIRMWARE_CHECK, False)): bool,
            vol.Optional(CONF_FIRMWARE_OID, default=current.get(CONF_FIRMWARE_OID, "")): str,
            vol.Optional('web_username', default=self.config_entry.options.get('web_username', 'admin')): str,
            vol.Optional('web_password', default=self.config_entry.options.get('web_password', '')): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
            vol.Optional(CONF_METRICS, default=current.get(CONF_METRICS, "{}")): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
        })
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
