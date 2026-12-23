"""Deterministic tests for SNMP parsing and rate calculations."""
import importlib
import sys
import types
from pathlib import Path
import unittest

# Test helpers without loading Home Assistant or PySNMP.
package = types.ModuleType("sodola_switch")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "sodola_switch")]
sys.modules["sodola_switch"] = package
m = importlib.import_module("sodola_switch.model")
c = importlib.import_module("sodola_switch.const")

class ModelTests(unittest.TestCase):
    def test_identity(self):
        self.assertTrue(m.is_sodola({"object_id": c.MODEL_OID}))
        self.assertFalse(m.is_sodola({"object_id": c.VENDOR+"1.1"}))
        self.assertEqual(m.parse_system({"object_id": c.MODEL_OID, "uptime": "125"}, {})["uptime"], 1.25)
        self.assertEqual(m.parse_system({"object_id": c.MODEL_OID}, {})["model"], "SL510S-4T2XS")

    def test_ports(self):
        basic = {f"{c.IF_TABLE}.3.1": "6", f"{c.IF_TABLE}.2.1": "Ethernet 1",
                 f"{c.IF_TABLE}.5.1": "4294967295", f"{c.IF_TABLE}.8.1": "1",
                 f"{c.IF_TABLE}.3.2": "24"}
        extended = {f"{c.IFX_TABLE}.15.1": "10000", f"{c.IFX_TABLE}.6.1": "9007199254740993"}
        result = m.parse_ports(basic, extended)
        self.assertEqual(set(result), {1})
        self.assertEqual(result[1]["speed"], 10_000_000_000)
        self.assertEqual(result[1]["rx_bytes"], 9007199254740993)
        self.assertIsNone(m.parse_ports(basic, {})[1]["speed"])

    def test_rates_and_reset(self):
        prev = {1: {"rx_bytes": 100, "tx_bytes": 800, "discontinuity": 0, "link": 1}}
        current = {1: {"rx_bytes": 125000100, "tx_bytes": 600, "discontinuity": 0, "link": 1}}
        m.add_rates(current, prev, 10, 200, 190)
        self.assertEqual(current[1]["rx_rate"], 100)
        self.assertIsNone(current[1]["tx_rate"])
        m.add_rates(current, prev, 10, 10, 190)
        self.assertIsNone(current[1]["rx_rate"])
        current[1]["discontinuity"] = 1
        m.add_rates(current, prev, 10, 200, 190)
        self.assertIsNone(current[1]["rx_rate"])

    def test_phy(self):
        values = {f"{c.PHY_SENSOR}.{col}.1": str(val) for col, val in {1:8,2:9,3:2,4:4125,5:1}.items()}
        self.assertEqual(m.parse_phy(values, {})[1]["value"], 41.25)
        values[f"{c.PHY_SENSOR}.5.1"] = "2"
        self.assertIsNone(m.parse_phy(values, {})[1]["value"])

    def test_cpu_ram(self):
        cpu = {f"{c.CPU_TABLE}.1": "10", f"{c.CPU_TABLE}.2": "30"}
        storage = {f"{c.STORAGE_TABLE}.{col}.1": str(val) for col,val in {2:"1.3.6.1.2.1.25.2.1.2",4:1024,5:100,6:67}.items()}
        self.assertEqual(m.utilization(cpu, storage), {"cpu_usage":20, "memory_usage":67})

    def test_custom_values(self):
        maps = m.parse_metrics('{"cpu_temperature":{"oid":".1.3.6.1.4.1.999.1.0","factor":0.01}}')
        self.assertEqual(m.custom_values(maps, {"1.3.6.1.4.1.999.1.0":"4125"}), {"cpu_temperature":41.25})
        self.assertEqual(m.custom_values(maps, {}), {"cpu_temperature":None})
        for raw in ('[]', '{"unknown":{"oid":"1.3.6"}}', '{"fan_rpm":{"oid":"bogus"}}', '{"fan_rpm":{"oid":"1.3.6","factor":0}}', '{"fan_rpm":{"oid":"1.3.6","factor":true}}'):
            with self.assertRaises(ValueError):
                m.parse_metrics(raw)

if __name__ == "__main__":
    unittest.main()
