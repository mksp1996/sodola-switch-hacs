"""Exercise the actual PySNMP client against a tiny loopback SNMPv2c agent."""
import asyncio
import importlib
from pathlib import Path
import sys
import types
import unittest

try:
    from pyasn1.codec.ber import decoder, encoder
    from pysnmp.proto import api
    from pysnmp.proto.rfc1905 import NoSuchInstance, EndOfMibView
    HAVE_SNMP = True
except ImportError:
    HAVE_SNMP = False

package = sys.modules.setdefault("sodola_switch", types.ModuleType("sodola_switch"))
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "sodola_switch")]

@unittest.skipUnless(HAVE_SNMP, "Install the pinned PySNMP dependency for transport tests")
class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_and_walk(self):
        mod = api.PROTOCOL_MODULES[1]
        client_mod = importlib.import_module("sodola_switch.snmp")
        values = {
            (1,3,6,1,2,1,1,1,0): mod.OctetString("SODOLA synthetic agent"),
            (1,3,6,1,2,1,1,2,0): mod.ObjectIdentifier("1.3.6.1.4.1.27282.1.3"),
            (1,3,6,1,2,1,1,3,0): mod.TimeTicks(12345),
            (1,3,6,1,2,1,2,2,1,3,1): mod.Integer(6),
            (1,3,6,1,2,1,2,2,1,8,1): mod.Integer(1),
            (1,3,6,1,2,1,31,1,1,1,6,1): mod.Counter64(12500000000),
        }

        class Agent(asyncio.DatagramProtocol):
            def connection_made(self, transport):
                self.transport = transport
            def datagram_received(self, data, addr):
                msg, _ = decoder.decode(data, asn1Spec=mod.Message())
                pdu = mod.apiMessage.get_pdu(msg)
                if mod.apiMessage.get_community(msg).prettyPrint() != "test-only":
                    return
                response = mod.apiMessage.get_response(msg)
                response_pdu = mod.apiMessage.get_pdu(response)
                output = []
                for oid, _ in mod.apiPDU.get_varbinds(pdu):
                    numeric = tuple(oid)
                    if pdu.isSameTypeWith(mod.GetRequestPDU()):
                        output.append((oid, values.get(numeric, NoSuchInstance(""))))
                    elif pdu.isSameTypeWith(mod.GetBulkRequestPDU()):
                        following = [i for i in sorted(values) if i > numeric]
                        output += [(mod.ObjectIdentifier(i), values[i]) for i in following[:int(mod.apiBulkPDU.get_max_repetitions(pdu))]]
                        if not following:
                            output.append((oid, EndOfMibView("")))
                mod.apiPDU.set_varbinds(response_pdu, output)
                self.transport.sendto(encoder.encode(response), addr)

        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(Agent, local_addr=("127.0.0.1", 0))
        port = transport.get_extra_info("sockname")[1]
        client = await asyncio.to_thread(client_mod.SnmpClient, "127.0.0.1", port, "test-only")
        try:
            await client.open()
            result = await client.get(["1.3.6.1.2.1.1.1.0", "1.3.6.1.2.1.1.2.0", "1.3.6.1.2.1.1.3.0", "1.3.6.1.2.1.1.9.0"])
            self.assertEqual(result["1.3.6.1.2.1.1.2.0"], "1.3.6.1.4.1.27282.1.3")
            self.assertEqual(result["1.3.6.1.2.1.1.3.0"], "12345")
            self.assertNotIn("1.3.6.1.2.1.1.9.0", result)
            table = await client.walk("1.3.6.1.2.1.2.2.1")
            self.assertEqual(table, {"1.3.6.1.2.1.2.2.1.3.1":"6","1.3.6.1.2.1.2.2.1.8.1":"1"})
            self.assertEqual(await client.walk("1.3.6.1.2.1.99"), {})
        finally:
            client.close()
            transport.close()
