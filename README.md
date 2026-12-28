# SODOLA Switch for Home Assistant

[![Open Home Assistant](https://img.shields.io/badge/Home%20Assistant-Custom%20integration-18bcf2)](https://www.home-assistant.io/)

Local, **read-only SNMPv2c monitoring** for the SODOLA SL510S-4T2XS (4× 10G RJ45, 2× SFP+). Other switches reporting enterprise OID 27282 or a SODOLA system description may also work.

**Status: 0.2.0 experimental.** Standard MIBs are implemented; data parsers are tested with synthetic fixtures and the PySNMP transport is tested against a local simulated SNMPv2c agent. A live switch and Home Assistant installation have not yet been tested. Private vendor OIDs for the SL510S-4T2XS firmware are not verified; they are not hard-coded.

## Installation

1. On the switch, enable SNMPv2c and create a **read-only** community restricted to the Home Assistant host if supported. SNMPv2c community strings travel in plaintext; only use them on a trusted management network. Do not expose UDP 161 to the Internet.
2. In HACS, choose **⋮ → Custom repositories**. Add `https://github.com/mksp1996/sodola-switch-hacs` with category **Integration**.
3. Download **SODOLA Switch** and restart Home Assistant.
4. In **Settings → Devices & services → Add integration**, search **SODOLA Switch**. Enter the local switch IP/hostname, port (161), SNMP community and interval (30 s).
5. If you use Home Assistant's newer Marketplace instead of HACS, follow its custom repository installation flow if available. Manual fallback: copy `custom_components/sodola_switch` into Home Assistant's `config/custom_components/` directory, then restart and add the integration.

The integration declares PySNMP directly (7.1.22 or newer in the 7.x series), without requiring the built-in SNMP component to load. The SNMP transport tests pass with PySNMP 7.1.22 and 7.1.27. Minimum declared Home Assistant version: 2025.12. Compatibility with every HA release is not established.

## Entities

| Category | Sensor | Source |
|---|---|---|
| System | Uptime, name, system description, OID, location, contact | SNMPv2-MIB |
| Inventory | Model; firmware and serial number when advertised | ENTITY-MIB / model OID |
| Ports | Link state, admin status, speed, receive/transmit errors | IF-MIB |
| Traffic | 64-bit RX/TX byte counters and measured Mbit/s | IF-MIB ifXTable |
| Hardware | Temperature / fan RPM sensors | ENTITY-SENSOR-MIB, if available |
| Resources | CPU and RAM utilization (always visible, unavailable if not reported) | HOST-RESOURCES-MIB, UCD-SNMP-MIB fallback, verified custom OID overrides |
| Firmware | Installed version, public catalog status, vendor and manual upgrade links | SNMP ENTITY-MIB / optional version OID and official SODOLA catalog |
| Hardware/resources | Explicit CPU, chassis, PHY temperature, fan, CPU and RAM utilization | Optional user-verified OID mappings |

Only Ethernet interfaces are displayed, including copper and SFP+ if advertised by the switch. The SNMP agent determines which entities exist. No fake measurements are generated. Traffic rate is calculated from consecutive 64-bit counters; the first reading, disconnected links and counter resets have no rate.

No SNMP write requests, port controls, VLAN changes, reboot commands, automatic firmware upload, web login, or default/hard-coded passwords. The optional firmware catalog check only retrieves a public manufacturer page, without transmitting device identifiers or credentials.

## Firmware updates (0.2.0)

The firmware update entity shows the installed version if exposed by ENTITY-MIB or a verified firmware-version OID configured in Options. Enable **Check public SODOLA firmware catalog** in the integration options to check the manufacturer's list every 12 hours. The catalog status sensor explicitly distinguishes no public update, no entry, an ambiguous entry, a network failure and an actual listing. An unknown latest version is not treated as an up-to-date device. Only explicit dotted versions are compared, and downgrades are not offered.

The public [SODOLA firmware catalog](https://www.sodola-network.com/pages/firmware-updated-for-sodola-managed-switch) currently lists no public update for SL510S-4T2XS. Contact SODOLA for firmware matched to the exact hardware revision before upgrading. In Home Assistant, open the device's **Visit device** link, then **Management → Firmware → Manual Upgrade → Image / Upgrade / HTTP**. Save and export your configuration, obtain a compatible manufacturer image, then upload it using the switch's own interface. Do not interrupt power or skip required intermediate firmware versions.

**Direct installation from HA is deliberately not enabled yet:** the precise HTTP login, multipart upload endpoint and success verification for this firmware are not documented. No other model's firmware or guessed endpoint is used. To implement a verified direct installer, provide the sanitized upload form HTML and login/HTTP request details without credentials, cookies, tokens or firmware contents. Do not trigger an upload just to gather these details.

## CPU and RAM (0.2.0)

Both percent sensors are visible immediately, even when unavailable. Data selection: explicit verified custom OID > HOST-RESOURCES-MIB > UCD-SNMP-MIB. The source attribute shows which was used. UCD CPU is 100 minus reported idle percentage; UCD RAM is allocated minus reported available RAM divided by total, which can differ from the vendor web UI's accounting. If the device does not advertise any relevant OIDs, use the existing custom mappings or provide sanitized SNMP OID/value pairs from two readings while comparing the web UI. No synthetic data or zero-filled metrics.

## Firmware-specific sensors

The web UI displays CPU, chassis and PHY temperature, FAN RPM, CPU load and RAM utilization, but the vendor-specific scalar OIDs and scaling are not public. First check whether the standard optional MIBs expose them. If not, open the integration options and insert a JSON object with verified numeric OIDs and optional multiplier:

```json
{
  "cpu_temperature": {"oid": "<replace with verified numeric OID>", "factor": 0.01}
}
```

The example is intentionally not a valid OID; replace it with a real OID obtained from your switch. A factor of 0.01 is correct only when the agent reports hundredths of the actual unit. Use factor 1 for already scaled values; units are °C, rpm and percent. Supported mapping keys:

- `cpu_temperature`, `chassis_temperature`, `phy_temperature`, `fan_rpm`, `cpu_usage`, `memory_usage`.

Mappings override standard CPU/RAM calculations for the corresponding keys. Missing OID readings are unavailable, never zero-filled. Changes to the interval/mappings reload the integration.

To investigate private OIDs, use the Net-SNMP command line in your own trusted network:

```sh
snmpwalk -v2c -c '<READ_ONLY_COMMUNITY>' -On '<SWITCH_IP>' .1.3.6.1.4.1.27282
```

Compare readings with the switch web UI at the same time and again after values change. Never guess OIDs from another model. A full walk may reveal private configuration, credentials or identifiers; **do not publish it raw**. Share only relevant sanitized OID/value pairs, firmware version and matching web UI readings in an issue. Do not include your IP, MAC, serial number or community string.

## Deutsch

Installation: HACS → Benutzerdefinierte Repositories → Repository-URL eintragen → Integration → SODOLA Switch herunterladen → HA neu starten → Einstellungen → Geräte & Dienste → Integration hinzufügen. SNMPv2c muss aktiv sein, mit einer separaten Read-only-Community. Temperatur, Lüfter, CPU und RAM werden automatisch angezeigt, sofern die standardisierten MIBs vorhanden sind; andernfalls können bestätigte OIDs in den Optionen hinterlegt werden. Eine echte Geräteprüfung umfasst insbesondere Firmware, Schnittstellenindizes und Skalierungen.

## Development

```sh
python -m pip install pysnmp==7.1.27
python -m unittest discover -s tests -v
python -m compileall -q custom_components
```

Sources: [SODOLA product documentation](https://www.sodola-network.com/products/sodola-6-port-10g-easy-web-managed-switch-4x-10g-rj45-2x-10g-sfp-ports-link-aggregation-qos-vlan-igmp-10g-switch-for-network-management), [IF-MIB RFC 2863](https://www.rfc-editor.org/rfc/rfc2863), [ENTITY-SENSOR-MIB RFC 3433](https://www.rfc-editor.org/rfc/rfc3433), [HOST-RESOURCES-MIB RFC 2790](https://www.rfc-editor.org/rfc/rfc2790), [PySNMP 7.1 documentation](https://docs.lextudio.com/pysnmp/v7.1/).

Independent community project, not affiliated with SODOLA or Home Assistant.

## Lovelace card (experimental, 0.4.0)

Add a JavaScript module resource in Settings → Dashboards → Resources:

`/sodola_switch/sodola-switch-card.js?v=0.5.0`

Add a manual dashboard card:

```yaml
type: custom:sodola-switch-card
device_id: YOUR_DEVICE_ID
```

Copy the device ID from the URL of the SODOLA device page (after /config/devices/device/). The card discovers its entities automatically. Live traffic, port links and hardware metrics are read-only. Historical traffic, health scoring, LAG and LLDP are not yet implemented.

## SFP+ optical diagnostics (0.5.0)

On the SL510S-4T2XS, configure the existing optional web username/password in the integration options. The integration uses the authenticated read-only `diag_optical` and `diag_opticalIntf` GET commands to discover TE5/TE6 and read digital optical diagnostics. Module presence, signal loss, temperature, voltage, current, TX/RX optical power, wavelength, nominal bitrate and inventory are exposed as diagnostic entities. Signal loss and readings are unavailable when a module is absent; measured zero optical power is retained. A failed web request does not interrupt SNMP monitoring. No firmware or switch settings are modified. The Lovelace card adds an optical section with expandable module details; update the resource URL after installing.
