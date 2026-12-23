"""Async read-only SNMPv2c client."""
from __future__ import annotations
from contextlib import aclosing
from pysnmp.hlapi.v3arch.asyncio import (
    CommunityData, ContextData, ObjectIdentity, ObjectType, SnmpEngine,
    UdpTransportTarget, get_cmd, bulk_walk_cmd,
)
from pysnmp.error import PySnmpError
from pysnmp.smi import view
from pysnmp.proto.rfc1905 import EndOfMibView, NoSuchInstance, NoSuchObject
from pysnmp.proto.rfc1902 import ObjectIdentifier

class SnmpError(Exception):
    """SNMP query failed."""

def _decode(var_binds):
    result = {}
    for oid, value in var_binds:
        if isinstance(value, (EndOfMibView, NoSuchInstance, NoSuchObject)):
            continue
        if isinstance(value, ObjectIdentifier):
            decoded = ".".join(map(str, value))
        else:
            decoded = value.prettyPrint()
        result[".".join(map(str, oid))] = decoded
    return result

class SnmpClient:
    def __init__(self, host, port, community):
        self.host = host
        self.port = port
        self.community = community
        self.engine = SnmpEngine()
        # Preload packaged MIBs outside the HA event loop (constructor is run in executor).
        controller = view.MibViewController(self.engine.message_dispatcher.mib_instrum_controller.get_mib_builder())
        self.engine.cache["mibViewController"] = controller
        controller.mibBuilder.load_modules()
        self.target = None

    async def open(self):
        try:
            self.target = await UdpTransportTarget.create((self.host, self.port), timeout=2, retries=1)
        except (OSError, ValueError, PySnmpError) as err:
            raise SnmpError("Unable to resolve SNMP endpoint") from err

    def close(self):
        self.engine.close_dispatcher()

    @property
    def _args(self):
        return (self.engine, CommunityData(self.community, mpModel=1), self.target, ContextData())

    async def get(self, oids):
        result = {}
        # Small batches keep UDP replies below typical Ethernet MTU.
        for start in range(0, len(oids), 10):
            batch = oids[start:start + 10]
            try:
                err, status, _, values = await get_cmd(*self._args, *(ObjectType(ObjectIdentity(oid)) for oid in batch), lookupMib=False)
            except PySnmpError as exc:
                raise SnmpError("SNMP GET failed") from exc
            if err or status:
                raise SnmpError("SNMP GET failed")
            result.update(_decode(values))
        return result

    async def walk(self, root, limit=512):
        result = {}
        iterator = bulk_walk_cmd(*self._args, 0, 15, ObjectType(ObjectIdentity(root)), lexicographicMode=False, lookupMib=False, maxCalls=50)
        try:
            async with aclosing(iterator):
                async for err, status, _, values in iterator:
                    if err or status:
                        raise SnmpError("SNMP walk failed")
                    for oid, value in _decode(values).items():
                        if oid.startswith(root + "."):
                            result[oid] = value
                        if len(result) >= limit:
                            return result
        except PySnmpError as exc:
            raise SnmpError("SNMP walk failed") from exc
        return result
