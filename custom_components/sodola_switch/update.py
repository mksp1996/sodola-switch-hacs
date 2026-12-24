"""Expose firmware information in HA, without claiming an unverified installer."""
from homeassistant.components.update import UpdateDeviceClass, UpdateEntity
from homeassistant.const import CONF_HOST
from .entity import SodolaEntity
from .const import FIRMWARE_CATALOG_URL
from .firmware import dotted_version, is_newer

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([SodolaFirmwareUpdate(entry.runtime_data)])

class SodolaFirmwareUpdate(SodolaEntity, UpdateEntity):
    _attr_name = "Firmware update"
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_title = "SODOLA Switch Firmware"
    _attr_release_url = FIRMWARE_CATALOG_URL

    def __init__(self, coordinator):
        super().__init__(coordinator, "firmware_update")

    @property
    def installed_version(self):
        return self.coordinator.data["system"].get("firmware")

    @property
    def latest_version(self):
        catalog = self.coordinator.data.get("firmware_catalog", {})
        if catalog.get("status") == "no_public_update":
            # HA compares versions to determine update availability. Use the
            # installed version as a no-update sentinel only for an explicit
            # vendor no-update result, not as a claimed published version.
            return self.installed_version if dotted_version(self.installed_version) else None
        value = catalog.get("latest_version")
        # No guessing and no downgrade offers.
        return value if dotted_version(value) and dotted_version(self.installed_version) else None

    def version_is_newer(self, latest_version, installed_version):
        return is_newer(latest_version, installed_version)

    @property
    def release_summary(self):
        status = self.coordinator.data.get("firmware_catalog", {}).get("status")
        if status == "check_failed":
            return "Firmware catalog request failed. Installed firmware is known; latest firmware is unverified."
        if status == "no_public_update":
            return "The official SODOLA catalog lists no public update for this model. Contact SODOLA to verify firmware compatibility."
        return "Only install model- and hardware-revision-matched firmware supplied by SODOLA. Use Management > Firmware > Manual Upgrade in the device web interface."

    @property
    def extra_state_attributes(self):
        status = self.coordinator.data.get("firmware_catalog", {}).get("status", "not_checked")
        return {
            "catalog_status": status,
            "catalog_error": self.coordinator.data.get("firmware_catalog", {}).get("error"),
            "installed_firmware": self.installed_version,
            "published_latest_version": self.coordinator.data.get("firmware_catalog", {}).get("latest_version"),
            "manual_upgrade_url": f"http://{self.coordinator.entry.data[CONF_HOST]}/",
            "install_method": "device_web_interface",
        }
