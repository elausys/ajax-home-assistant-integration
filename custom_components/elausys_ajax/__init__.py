"""The Elausys AJAX gateway integration."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_MAC, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import CONF_AREAS, CONF_MODE, DOMAIN, GATEWAY_NAME, MANUFACTURER, MODE_PARTITIONS, MODEL
from .coordinator import AjaxConfigEntry, AjaxCoordinator

PLATFORMS = [
    Platform.ALARM_CONTROL_PANEL,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: AjaxConfigEntry) -> bool:
    coordinator = AjaxCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    registry = dr.async_get(hass)
    connections = {(dr.CONNECTION_NETWORK_MAC, entry.data[CONF_MAC])} if CONF_MAC in entry.data else set()
    registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        connections=connections,
        manufacturer=MANUFACTURER,
        model=MODEL,
        name=GATEWAY_NAME,
        configuration_url=f"http://{entry.data[CONF_HOST]}",
    )
    # An area the user deselected is certainly gone: drop its device.
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if _is_removable_area(entry, device):
            registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AjaxConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: AjaxConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Let the user delete the device of an area that is no longer selected."""
    return _is_removable_area(entry, device)


def _is_removable_area(entry: AjaxConfigEntry, device: dr.DeviceEntry) -> bool:
    """Whether `device` is the device of an area the entry no longer creates."""
    prefix = f"{entry.entry_id}-area-"
    for domain, identifier in device.identifiers:
        if domain == DOMAIN and identifier.startswith(prefix):
            area = int(identifier[len(prefix) :])
            return entry.options[CONF_MODE] != MODE_PARTITIONS or area not in entry.options[CONF_AREAS]
    return False
