"""Rate-limited public SODOLA firmware check, no device data transmitted."""
import asyncio
from time import monotonic
from aiohttp import ClientError, ClientResponseError
from urllib.parse import urljoin, urlsplit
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
        if self.last_checked is not None and now - self.last_checked < (300 if self.result.get('status') == 'check_failed' else 12 * 3600):
            return dict(self.result)
        self.last_checked = now
        try:
            async with asyncio.timeout(25):
                # Follow only HTTPS redirects within the official vendor domain.
                url = FIRMWARE_CATALOG_URL
                for _ in range(5):
                    async with async_get_clientsession(self.hass).get(url, allow_redirects=False, headers={"Accept": "text/html", "User-Agent": "Mozilla/5.0 (compatible; SODOLA Home Assistant integration)"}) as response:
                        if response.status in (301, 302, 303, 307, 308):
                            target = urljoin(url, response.headers.get("Location", ""))
                            parsed = urlsplit(target)
                            if parsed.scheme != "https" or parsed.hostname not in ("sodola-network.com", "www.sodola-network.com") or parsed.username or parsed.password or parsed.port not in (None, 443):
                                raise ValueError("untrusted_redirect")
                            url = target
                            continue
                        response.raise_for_status()
                        if response.status != 200:
                            raise ValueError("unexpected_http_status")
                        body = bytearray()
                        async for chunk in response.content.iter_chunked(65536):
                            body.extend(chunk)
                            if len(body) > 4 * 1024 * 1024:
                                raise ValueError("catalog_too_large")
                        break
                else:
                    raise ValueError("too_many_redirects")
                self.result = await self.hass.async_add_executor_job(parse_catalog, body.decode("utf-8", errors="replace"))
        except (ClientError, OSError, TimeoutError, ValueError) as err:
            reason = f"HTTP {err.status}" if isinstance(err, ClientResponseError) else (
                str(err) if isinstance(err, ValueError) and str(err) in ("untrusted_redirect", "unexpected_http_status", "catalog_too_large", "too_many_redirects") else type(err).__name__
            )
            self.result = {"status": "check_failed", "latest_version": None, "error": reason}
        return dict(self.result)
