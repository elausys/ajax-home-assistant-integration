"""Virtual inputs: a press runs the action assigned on the gateway (panic, photo...)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from pyelausys_ajax import Command, CommandType

from .const import CONF_VIS
from .coordinator import AjaxConfigEntry, AjaxCoordinator
from .entity import AjaxEntity, gateway_device

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: AjaxConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(AjaxVirtualInput(entry.runtime_data, entry, vi) for vi in entry.options[CONF_VIS])


class AjaxVirtualInput(AjaxEntity, ButtonEntity):
    _attr_translation_key = "virtual_input"

    def __init__(self, coordinator: AjaxCoordinator, entry: AjaxConfigEntry, vi: int) -> None:
        super().__init__(coordinator, f"vi-{vi}", gateway_device(entry))
        self._vi = vi
        self._attr_translation_placeholders = {"number": str(vi)}

    async def async_press(self) -> None:
        await self._async_run(Command(CommandType.VI_PULSE, self._vi))
