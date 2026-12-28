"""Read-only SODOLA web telemetry (experimental)."""
import asyncio
import base64
import re
import time

import aiohttp
from .fiber import parse_fiber_table, add_fiber_detail
from cryptography.hazmat.primitives.asymmetric import padding, rsa


def parse_metrics(cpu, system):
    result = {}
    for field, key in (("cpu", "cpu_usage"), ("mem", "memory_usage")):
        value = cpu.get(field)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100:
            result[key] = value
    for label, key in (("CPU", "cpu_temperature"), ("Chassis", "chassis_temperature"), ("PHY", "phy_temperature")):
        match = re.search(r"\b" + label + r"\s+(-?\d+(?:\.\d+)?)\s*°?C", str(system.get("sysCurrTemp", "")), re.I)
        if match:
            result[key] = float(match.group(1))
    match = re.search(r"\bFAN1\s+(\d+)\s*RPM", str(system.get("sysCurrFAN", "")), re.I)
    if match:
        result["fan_rpm"] = int(match.group(1))
    return result


class WebClient:
    def __init__(self, host, username, password):
        self.base = f"http://{host}"
        self.username = username
        self.password = password
        self.cookies = aiohttp.CookieJar(unsafe=True)

    async def request(self, session, cmd, form=None, *, query=None):
        path = "set" if form is not None else "get"
        async with session.request("POST" if form is not None else "GET",
                                   f"{self.base}/cgi/{path}.cgi",
                                   params={"cmd": cmd, "dummy": str(int(time.time()*1000)), **(query or {})},
                                   data=form, allow_redirects=False) as response:
            response.raise_for_status()
            payload = await response.json(content_type=None)
            if not isinstance(payload, dict) or payload.get("logout"):
                raise ValueError("Web session expired")
            return payload.get("data", {})

    async def login(self, session):
        self.cookies.clear()
        info = await self.request(session, "home_login")
        key = rsa.RSAPublicNumbers(65537, int(info["modulus"], 16)).public_key()
        encrypted = base64.b64encode(key.encrypt(self.password.encode(), padding.PKCS1v15())).decode()
        await self.request(session, "home_loginAuth", {"_ds": "1", "username": self.username, "password": encrypted, "_de": "1"})
        for _ in range(5):
            status = (await self.request(session, "home_loginStatus")).get("status")
            if status == "ok":
                return
            if status == "fail":
                break
            await asyncio.sleep(1)
        raise ValueError("Web login failed")

    async def read(self):
        async with aiohttp.ClientSession(cookie_jar=self.cookies, timeout=aiohttp.ClientTimeout(total=5)) as session:
            for attempt in range(2):
                try:
                    if attempt or not list(self.cookies):
                        await self.login(session)
                    cpu = await self.request(session, "sys_cpumem")
                    if not isinstance(cpu, dict) or not any(k in cpu for k in ("cpu", "mem")):
                        raise ValueError("Missing web telemetry")
                    try:
                        system = await self.request(session, "sys_sysTime")
                    except (aiohttp.ClientError, ValueError, TimeoutError):
                        system = {}
                    return parse_metrics(cpu, system)
                except (aiohttp.ClientError, ValueError, KeyError, TypeError, TimeoutError):
                    if attempt:
                        raise

    async def read_fiber(self):
        """Read table and module inventory using the existing authenticated cookie jar."""
        async with aiohttp.ClientSession(cookie_jar=self.cookies, timeout=aiohttp.ClientTimeout(total=5)) as session:
            table = parse_fiber_table(await self.request(session, "diag_optical"))
            for idx, item in table.items():
                if item["present"] is True:
                    try:
                        detail = await self.request(session, "diag_opticalIntf", query={"port": str(idx)})
                        add_fiber_detail(item, detail)
                    except (aiohttp.ClientError, OSError, ValueError, KeyError, TypeError, TimeoutError):
                        # Table readings remain valid if inventory is temporarily unavailable.
                        continue
            return table
