"""Rate-limited public SODOLA firmware check, no device data transmitted."""
import asyncio
from time import monotonic
from aiohttp import ClientError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from .const import FIRMWARE_CATALOG_URL
from .firmware import parse_catalog

class FirmwareCatalog:
    def __init__(self, hass):
        self.hass = hass
        self.last_checked = None
        self.result = {"status": "not_checked", "latest_version": None}

    async def check(self, enabled, supported):
        if not enabled:
            return {"status": "disabled", "latest_version": None}
        if not supported:
            return {"status": "unsupported_model", "latest_version": None}
        now = monotonic()
        if self.last_checked is not None and now - self.last_checked < 12 * 3600:
            return dict(self.result)
        self.last_checked = now
        try:
            async with asyncio.timeout(10):
                # Public static URL, no host, model, credentials or other identifying
                # parameters. Never follow redirects, never request firmware binaries.
                async with async_get_clientsession(self.hass).get(FIRMWARE_CATALOG_URL, allow_redirects=False) as response:
                    response.raise_for_status()
                    if response.status != 200:
                        raise ValueError("Unexpected status")
                    body = bytearray()
                    async for chunk in response.content.iter_chunked(65536):
                        body.extend(chunk)
                        if len(body) > 4 * 1024 * 1024:
                            raise ValueError("Catalog too large")
                self.result = await self.hass.async_add_executor_job(parse_catalog, body.decode("utf-8", errors="replace"))
        except (ClientError, OSError, TimeoutError, ValueError):
            self.result = {"status": "check_failed", "latest_version": None}
        return dict(self.result)
