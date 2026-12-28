"""Tests based on the verified optical API response format, with synthetic inventory."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("fiber", Path(__file__).resolve().parents[1] / "custom_components" / "sodola_switch" / "fiber.py")
fiber = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fiber)

class FiberTests(unittest.TestCase):
    def test_table(self):
        rows = fiber.parse_fiber_table({"ports": [
            {"port": 4, "oe": "lang('diag','lblRemove')", "los": "lang('diag','lblLoss')", "temp": "lang('diag','lblNA')"},
            {"port": 5, "oe": "lang('diag','lblInsert')", "los": "lang('diag','lblLoss')", "temp": " 34.77", "volt": " 3.34", "bias": "39.20", "txPwr": " 1.07", "rxPwr": " 0.00"},
        ]})
        self.assertEqual(set(rows), {4, 5})
        self.assertFalse(rows[4]["present"])
        self.assertIsNone(rows[4]["loss"])
        self.assertIsNone(rows[4]["temperature"])
        self.assertTrue(rows[5]["present"])
        self.assertTrue(rows[5]["loss"])
        self.assertEqual(rows[5]["temperature"], 34.77)
        self.assertEqual(rows[5]["voltage"], 3.34)
        self.assertEqual(rows[5]["current"], 39.2)
        self.assertEqual(rows[5]["tx_power"], 1.07)
        self.assertEqual(rows[5]["rx_power"], 0)

    def test_inventory(self):
        item = {"present": True}
        fiber.add_fiber_detail(item, {"oe": "lang('diag','lblInsert')", "trxType": "SFP/SFP+", "wavelength": "1330 (nm)", "bitrate": "10300 Mbps", "vendor_name": "Example  ", "vendor_sn": "000123 "})
        self.assertEqual(item["wavelength"], 1330)
        self.assertEqual(item["bitrate"], 10300)
        self.assertEqual(item["vendor_name"], "Example")
        self.assertEqual(item["vendor_serial"], "000123")
        self.assertEqual(item["transceiver"], "SFP/SFP+")

    def test_invalid_and_normal(self):
        item = fiber.parse_fiber_table({"ports": [{"port": 5, "oe": "Insert", "los": "lang('diag','lblNormal')", "txPwr": "-1", "rxPwr": "NaN", "volt": True, "temp": "-5"}]})[5]
        self.assertFalse(item["loss"])
        self.assertIsNone(item["tx_power"])
        self.assertIsNone(item["rx_power"])
        self.assertIsNone(item["voltage"])
        self.assertEqual(item["temperature"], -5)
        with self.assertRaises(ValueError):
            fiber.parse_fiber_table({"ports": [{"port": 99}]})

    def test_removed_detail(self):
        item = {"present": True}
        fiber.add_fiber_detail(item, {"oe": "Remove", "vendor_sn": "stale"})
        self.assertNotIn("vendor_serial", item)
