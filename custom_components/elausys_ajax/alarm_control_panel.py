"""Alarm panels: the whole system (global commands) and, in partition mode, one per area."""

from __future__ import annotations

from homeassistant.components.alarm_control_panel import AlarmControlPanelEntity
from homeassistant.components.alarm_control_panel.const import AlarmControlPanelEntityFeature, AlarmControlPanelState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from pyelausys_ajax import AreaMode, Command, CommandType

from .const import CONF_AREAS, CONF_MODE, MODE_PARTITIONS
from .coordinator import AjaxConfigEntry, AjaxCoordinator
from .entity import AjaxEntity, area_device, gateway_device

PARALLEL_UPDATES = 1

_STATE = {
    AreaMode.DISARMED: AlarmControlPanelState.DISARMED,
    AreaMode.ARMED_AWAY: AlarmControlPanelState.ARMED_AWAY,
    AreaMode.ARMED_NIGHT: AlarmControlPanelState.ARMED_NIGHT,
    AreaMode.ARMING: AlarmControlPanelState.ARMING,
    AreaMode.PENDING: AlarmControlPanelState.PENDING,
    AreaMode.TRIGGERED: AlarmControlPanelState.TRIGGERED,
}


def combine(modes: list[AreaMode]) -> AlarmControlPanelState:
    """State of several areas as one: an alarm beats a delay beats an armed state; areas that
    disagree are reported as armed with a custom set."""
    for mode in (AreaMode.TRIGGERED, AreaMode.PENDING, AreaMode.ARMING):
        if mode in modes:
            return _STATE[mode]
    if len(set(modes)) == 1:
        return _STATE[modes[0]]
    return AlarmControlPanelState.ARMED_CUSTOM_BYPASS


async def async_setup_entry(
    hass: HomeAssistant, entry: AjaxConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    areas: list[int] = entry.options[CONF_AREAS]
    entities: list[AjaxEntity] = [AjaxSystemPanel(coordinator, entry, areas)]
    if entry.options[CONF_MODE] == MODE_PARTITIONS:
        entities += [AjaxAreaPanel(coordinator, entry, area) for area in areas]
    async_add_entities(entities)


class AjaxSystemPanel(AjaxEntity, AlarmControlPanelEntity):
    """Global commands. Night mode is a hub-level command on the gateway, so it lives here."""

    _attr_name = None
    _attr_code_arm_required = False
    _attr_supported_features = AlarmControlPanelEntityFeature.ARM_AWAY | AlarmControlPanelEntityFeature.ARM_NIGHT

    def __init__(self, coordinator: AjaxCoordinator, entry: AjaxConfigEntry, areas: list[int]) -> None:
        super().__init__(coordinator, "system", gateway_device(entry))
        self._areas = areas

    @property
    def alarm_state(self) -> AlarmControlPanelState:
        return combine([self.snapshot.areas[a - 1].mode for a in self._areas])

    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        await self._async_run(Command(CommandType.ARM_ALL))

    async def async_alarm_arm_night(self, code: str | None = None) -> None:
        await self._async_run(Command(CommandType.NIGHT_ON))

    async def async_alarm_disarm(self, code: str | None = None) -> None:
        # Night mode is left by its own command; every other state by the global disarm.
        night = self.alarm_state is AlarmControlPanelState.ARMED_NIGHT
        await self._async_run(Command(CommandType.NIGHT_OFF if night else CommandType.DISARM_ALL))


class AjaxAreaPanel(AjaxEntity, AlarmControlPanelEntity):
    """One area (an Ajax group). The gateway has no per-area night command."""

    _attr_name = None
    _attr_code_arm_required = False
    _attr_supported_features = AlarmControlPanelEntityFeature.ARM_AWAY

    def __init__(self, coordinator: AjaxCoordinator, entry: AjaxConfigEntry, area: int) -> None:
        super().__init__(coordinator, f"area-{area}", area_device(coordinator.hass, entry, area, partitions=True))
        self._area = area

    @property
    def alarm_state(self) -> AlarmControlPanelState:
        return _STATE[self.snapshot.areas[self._area - 1].mode]

    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        await self._async_run(Command(CommandType.ARM_AREA, self._area))

    async def async_alarm_disarm(self, code: str | None = None) -> None:
        await self._async_run(Command(CommandType.DISARM_AREA, self._area))
