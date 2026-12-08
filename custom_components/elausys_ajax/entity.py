"""Base entity and device helpers."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from pyelausys_ajax import Command, Snapshot

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import AjaxConfigEntry, AjaxCoordinator


def gateway_device(entry: AjaxConfigEntry) -> DeviceInfo:
    """The gateway; registered with its name and address in `async_setup_entry`."""
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})


def area_device(hass: HomeAssistant, entry: AjaxConfigEntry, area: int, partitions: bool) -> DeviceInfo:
    """In partition mode every area is a device of its own, below the gateway."""
    if not partitions:
        return gateway_device(entry)
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry.entry_id}-area-{area}")},
        translation_key="area",
        translation_placeholders={"number": str(area)},
        manufacturer=MANUFACTURER,
        model=MODEL,
        via_device_id=dr.async_get_device_id_by_identifier(
            hass, (DOMAIN, entry.entry_id), config_entry_id=entry.entry_id
        ),
    )


class AjaxEntity(CoordinatorEntity[AjaxCoordinator]):
    """An entity of the gateway; unavailable while the coordinator cannot read it."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AjaxCoordinator, unique_suffix: str, device: DeviceInfo) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}-{unique_suffix}"
        self._attr_device_info = device

    @property
    def snapshot(self) -> Snapshot:
        return self.coordinator.data

    async def _async_run(self, command: Command) -> None:
        await self.coordinator.async_execute(command)
