"""Constants for the SODOLA integration."""
DOMAIN = "sodola_switch"
CONF_COMMUNITY = "community"
CONF_INTERVAL = "interval"
CONF_METRICS = "metrics"
DEFAULT_INTERVAL = 30
DEFAULT_PORT = 161
VENDOR = "1.3.6.1.4.1.27282"
MODEL_OID = VENDOR + ".1.3"

SYSTEM = {
    "description": "1.3.6.1.2.1.1.1.0",
    "object_id": "1.3.6.1.2.1.1.2.0",
    "uptime": "1.3.6.1.2.1.1.3.0",
    "contact": "1.3.6.1.2.1.1.4.0",
    "name": "1.3.6.1.2.1.1.5.0",
    "location": "1.3.6.1.2.1.1.6.0",
}
IF_TABLE = "1.3.6.1.2.1.2.2.1"
IFX_TABLE = "1.3.6.1.2.1.31.1.1.1"
PHYSICAL = "1.3.6.1.2.1.47.1.1.1.1"
PHY_SENSOR = "1.3.6.1.2.1.99.1.1.1"
CPU_TABLE = "1.3.6.1.2.1.25.3.3.1.2"
STORAGE_TABLE = "1.3.6.1.2.1.25.2.3.1"
METRICS = {
    "cpu_temperature": ("CPU temperature", "temperature"),
    "chassis_temperature": ("Chassis temperature", "temperature"),
    "phy_temperature": ("PHY temperature", "temperature"),
    "fan_rpm": ("Fan speed", "rpm"),
    "cpu_usage": ("CPU utilization", "percent"),
    "memory_usage": ("Memory utilization", "percent"),
}

# Net-SNMP's optional UCD-SNMP-MIB scalars.
UCD_CPU_IDLE = "1.3.6.1.4.1.2021.11.11.0"
UCD_RAM_TOTAL = "1.3.6.1.4.1.2021.4.5.0"
UCD_RAM_AVAILABLE = "1.3.6.1.4.1.2021.4.6.0"
CONF_FIRMWARE_CHECK = "firmware_check"
CONF_FIRMWARE_OID = "firmware_oid"
FIRMWARE_CATALOG_URL = "https://www.sodola-network.com/pages/firmware-updated-for-sodola-managed-switch"
