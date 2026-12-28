"""Parse the read-only SODOLA optical module API (SL510S-4T2XS)."""
import math
import re

NUMERIC_FIELDS = {
    "temp": "temperature", "volt": "voltage", "bias": "current",
    "txPwr": "tx_power", "rxPwr": "rx_power",
}
TEXT_FIELDS = {
    "trxType": "transceiver", "connectorType": "connector",
    "ethComplianceCode": "standard", "transMedia": "media",
    "vendor_oui": "vendor_oui", "vendor_name": "vendor_name",
    "vendor_pn": "vendor_part", "vendor_rev": "vendor_revision",
    "vendor_sn": "vendor_serial", "datecode": "date_code",
}

def _status(value, yes, no):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if value in (yes, f"lang('diag','lbl{yes}')"):
        return True
    if value in (no, f"lang('diag','lbl{no}')"):
        return False
    return None

def _number(value, nonnegative=False):
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return n if math.isfinite(n) and (not nonnegative or n >= 0) else None

def _quantity(value, unit):
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*" + unit + r"\s*", value)
    return _number(match.group(1), True) if match else None

def parse_fiber_table(data):
    """The API uses zero-based port numbers; 4 and 5 are TE5 and TE6."""
    if not isinstance(data, dict) or not isinstance(data.get("ports"), list):
        raise ValueError("Invalid optical table")
    result = {}
    for row in data["ports"]:
        if not isinstance(row, dict):
            continue
        idx = row.get("port")
        if type(idx) is not int or idx not in (4, 5):
            continue
        present = _status(row.get("oe"), "Insert", "Remove")
        item = {"present": present, "loss": _status(row.get("los"), "Loss", "Normal") if present is True else None}
        for source, key in NUMERIC_FIELDS.items():
            item[key] = _number(row.get(source), key != "temperature") if present is True else None
        result[idx] = item
    if not result:
        raise ValueError("No recognized optical ports")
    return result

def add_fiber_detail(item, data):
    """Keep table telemetry if the detail request fails or the module was removed."""
    if item.get("present") is not True or not isinstance(data, dict):
        return
    if _status(data.get("oe"), "Insert", "Remove") is not True:
        return
    for source, key in TEXT_FIELDS.items():
        v = data.get(source)
        if isinstance(v, str) and v.strip() and not v.strip().startswith("lang("):
            item[key] = v.strip()
    item["wavelength"] = _quantity(data.get("wavelength"), r"(?:\(nm\)|nm)")
    item["bitrate"] = _quantity(data.get("bitrate"), r"Mbps")
