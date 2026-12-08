"""PG outputs: the switches of the Ajax devices assigned on the gateway's Devices page."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from pyelausys_ajax import Command, CommandType

from .const import CONF_PGS
from .coordinator import AjaxConfigEntry, AjaxCoordinator
from .entity import AjaxEntity, gateway_device

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: AjaxConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(AjaxPgSwitch(entry.runtime_data, entry, pg) for pg in entry.options[CONF_PGS])


class AjaxPgSwitch(AjaxEntity, SwitchEntity):
    _attr_translation_key = "pg_output"

    def __init__(self, coordinator: AjaxCoordinator, entry: AjaxConfigEntry, pg: int) -> None:
        super().__init__(coordinator, f"pg-{pg}", gateway_device(entry))
        self._pg = pg
        self._attr_translation_placeholders = {"number": str(pg)}

    @property
    def is_on(self) -> bool:
        return self.snapshot.pg[self._pg - 1]

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_run(Command(CommandType.PG_ON, self._pg))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_run(Command(CommandType.PG_OFF, self._pg))
