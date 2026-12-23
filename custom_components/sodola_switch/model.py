"""Pure data parsing; independent of Home Assistant and the SNMP transport."""
from __future__ import annotations

import json
import math
import re
from .const import IF_TABLE, IFX_TABLE, PHYSICAL, PHY_SENSOR, CPU_TABLE, STORAGE_TABLE, METRICS, MODEL_OID, VENDOR, UCD_CPU_IDLE, UCD_RAM_TOTAL, UCD_RAM_AVAILABLE

def integer(value):
    """Return an integer only for valid numeric values."""
    try:
        return int(value)
    except (ValueError, TypeError, OverflowError):
        return None

def rows(values, prefix):
    """Map numeric table column and row suffix to row dictionaries."""
    result = {}
    for oid, value in values.items():
        if oid.startswith(prefix + "."):
            suffix = oid[len(prefix) + 1:].split(".")
            if len(suffix) == 2 and all(part.isdigit() for part in suffix):
                col, index = map(int, suffix)
                result.setdefault(index, {})[col] = value
    return result

def normalize_oid(value):
    if not isinstance(value, str):
        raise ValueError("OID must be a string")
    oid = value.strip().lstrip(".")
    if not re.fullmatch(r"[0-2](?:\.[0-9]+){2,127}", oid):
        raise ValueError("Invalid numeric OID")
    arcs = [int(part) for part in oid.split(".")]
    if (arcs[0] < 2 and arcs[1] > 39) or any(part > 4294967295 for part in arcs):
        raise ValueError("Invalid OID arc")
    return ".".join(map(str, arcs))

def parse_metrics(raw):
    """Parse explicit, user-supplied metric mappings; never guess scaling."""
    data = json.loads(raw or "{}")
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    for key, spec in data.items():
        if key not in METRICS or not isinstance(spec, dict) or set(spec) - {"oid", "factor"}:
            raise ValueError("Unknown metric or field")
        if "oid" not in spec:
            raise ValueError("OID is required")
        factor = spec.get("factor", 1)
        if isinstance(factor, bool) or not isinstance(factor, (float, int)) or not math.isfinite(factor) or factor <= 0:
            raise ValueError("Factor must be positive and finite")
        data[key] = {"oid": normalize_oid(spec["oid"]), "factor": factor}
    return data

def is_sodola(system):
    object_id = str(system.get("object_id", "")).lstrip(".")
    return object_id == VENDOR or object_id.startswith(VENDOR + ".") or "sodola" in str(system.get("description", "")).lower()

def parse_system(system, physical):
    """Prefer standard physical inventory over a model hint."""
    output = dict(system)
    output["model"] = "SL510S-4T2XS" if str(system.get("object_id", "")).lstrip(".") == MODEL_OID else "Managed Switch"
    for row in rows(physical, PHYSICAL).values():
        if integer(row.get(5)) == 3:  # chassis
            if row.get(13):
                output["model"] = str(row[13])
            if row.get(10):
                output["firmware"] = str(row[10])
            if row.get(11):
                output["serial"] = str(row[11])
            break
    ticks = integer(system.get("uptime"))
    output["uptime"] = ticks / 100 if ticks is not None and ticks >= 0 else None
    return output

def parse_ports(basic, extended):
    output = {}
    extra = rows(extended, IFX_TABLE)
    for idx, row in rows(basic, IF_TABLE).items():
        if integer(row.get(3)) != 6:  # ethernetCsmacd, including copper/SFP
            continue
        x = extra.get(idx, {})
        high_speed = integer(x.get(15))
        speed = integer(row.get(5))
        if high_speed and high_speed > 0:
            speed = high_speed * 1_000_000
        elif speed == 4294967295:
            speed = None  # ifSpeed saturated; don't invent a 10G speed
        output[idx] = {
            "name": str(x.get(1) or row.get(2) or f"Port {idx}"),
            "alias": str(x.get(18) or ""),
            "link": integer(row.get(8)),
            "admin": integer(row.get(7)),
            "speed": speed,
            "rx_bytes": integer(x.get(6)),
            "tx_bytes": integer(x.get(10)),
            "rx_errors": integer(row.get(14)),
            "tx_errors": integer(row.get(20)),
            "discontinuity": integer(x.get(19)),
        }
    return output

def parse_phy(values, physical):
    output = {}
    inventory = rows(physical, PHYSICAL)
    for idx, row in rows(values, PHY_SENSOR).items():
        kind = integer(row.get(1))
        if kind not in (8, 10):  # Celsius, RPM
            continue
        scale, precision, value = (integer(row.get(i)) for i in (2, 3, 4))
        status = integer(row.get(5))
        reading = None
        if status == 1 and scale is not None and 1 <= scale <= 17 and precision is not None and -8 <= precision <= 9 and value is not None:
            # scale enum 9 is units; precision is number of decimal places.
            reading = round(value * 10 ** (3 * (scale - 9) - precision), 6)
        name = inventory.get(idx, {}).get(7) or inventory.get(idx, {}).get(2) or f"Sensor {idx}"
        output[idx] = {"name": str(name), "kind": "temperature" if kind == 8 else "rpm", "value": reading}
    return output

def utilization(cpu, storage):
    result = {}
    loads = [integer(value) for oid, value in cpu.items() if oid.startswith(CPU_TABLE + ".")]
    loads = [n for n in loads if n is not None and 0 <= n <= 100]
    if loads:
        result["cpu_usage"] = round(sum(loads) / len(loads), 2)
    ram = []
    for row in rows(storage, STORAGE_TABLE).values():
        if str(row.get(2, "")).lstrip(".") != "1.3.6.1.2.1.25.2.1.2":
            continue
        size, used, unit = (integer(row.get(i)) for i in (5, 6, 4))
        if size and size > 0 and used is not None and 0 <= used <= size and unit and unit > 0:
            ram.append((size * unit, used * unit))
    if ram:
        result["memory_usage"] = round(100 * sum(i[1] for i in ram) / sum(i[0] for i in ram), 2)
    return result

def custom_values(mappings, values):
    output = {}
    for key, spec in mappings.items():
        try:
            value = float(values[spec["oid"]]) * spec["factor"]
            if not math.isfinite(value) or (key.endswith("usage") and not 0 <= value <= 100) or (key == "fan_rpm" and value < 0):
                value = None
        except (KeyError, ValueError, TypeError, OverflowError):
            value = None
        output[key] = value
    return output

def add_rates(current, previous, elapsed, uptime, last_uptime):
    """Only use fresh, monotonically increasing 64-bit counters."""
    for idx, port in current.items():
        port["rx_rate"] = port["tx_rate"] = None
        old = previous.get(idx)
        if not old or elapsed <= 0 or uptime is None or last_uptime is None or uptime < last_uptime:
            continue
        if port["discontinuity"] != old["discontinuity"] or port["link"] != 1 or old["link"] != 1:
            continue
        for direction in ("rx", "tx"):
            a, b = port[f"{direction}_bytes"], old[f"{direction}_bytes"]
            if a is not None and b is not None and a >= b:
                port[f"{direction}_rate"] = round((a - b) * 8 / elapsed / 1_000_000, 3)

def ucd_utilization(values):
    """Use optional UCD-SNMP-MIB values without assuming vendor OIDs."""
    result = {}
    idle = integer(values.get(UCD_CPU_IDLE))
    if idle is not None and 0 <= idle <= 100:
        result["cpu_usage"] = 100 - idle
    total = integer(values.get(UCD_RAM_TOTAL))
    available = integer(values.get(UCD_RAM_AVAILABLE))
    if total is not None and total > 0 and available is not None and 0 <= available <= total:
        result["memory_usage"] = round(100 * (total - available) / total, 2)
    return result

def metric_snapshot(host_metrics, ucd_metrics, overrides):
    """Keep unknown resources visible as unavailable. Never substitute zero."""
    values = {"cpu_usage": None, "memory_usage": None}
    sources = {"cpu_usage": "not_reported", "memory_usage": "not_reported"}
    for source, readings in (("UCD-SNMP-MIB", ucd_metrics), ("HOST-RESOURCES-MIB", host_metrics), ("custom_oid", overrides)):
        for key, value in readings.items():
            values[key] = value
            sources[key] = source
    return values, sources
