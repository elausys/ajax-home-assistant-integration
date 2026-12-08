"""What the integration sees of a gateway, independent of the transport."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class AreaMode(StrEnum):
    """Mutually exclusive state of an area, most significant first in `AreaStatus.mode`."""

    DISARMED = "disarmed"
    ARMED_AWAY = "armed_away"
    ARMED_NIGHT = "armed_night"
    ARMING = "arming"
    PENDING = "pending"
    TRIGGERED = "triggered"


@dataclass(frozen=True, slots=True)
class AreaStatus:
    """The 9 status coils of an area, in the gateway's order."""

    disarmed: bool = False
    entry_delay: bool = False
    exit_delay: bool = False
    armed: bool = False
    partial: bool = False
    fire: bool = False
    siren: bool = False
    panic: bool = False
    intrusion: bool = False

    BITS = 9

    @classmethod
    def from_bits(cls, bits: Sequence[bool]) -> AreaStatus:
        return cls(*bits[: cls.BITS])

    @property
    def mode(self) -> AreaMode:
        if self.fire or self.panic or self.intrusion:
            return AreaMode.TRIGGERED
        if self.entry_delay:
            return AreaMode.PENDING
        if self.exit_delay:
            return AreaMode.ARMING
        if self.partial:
            return AreaMode.ARMED_NIGHT
        if self.armed:
            return AreaMode.ARMED_AWAY
        return AreaMode.DISARMED


@dataclass(frozen=True, slots=True)
class GatewayCapabilities:
    """What this gateway exposes. Counts are 0 for what the firmware does not have."""

    areas: int
    zones: int
    pg_outputs: int = 0
    virtual_inputs: int = 0


@dataclass(frozen=True, slots=True)
class Snapshot:
    """The whole state of a gateway at one instant. Tuples are 0-based, numbers 1-based."""

    areas: tuple[AreaStatus, ...]
    zones: tuple[bool, ...]
    ac_fault: bool
    battery_fault: bool
    pg: tuple[bool, ...] = ()


class CommandType(StrEnum):
    ARM_AREA = "arm_area"          # index = area
    DISARM_AREA = "disarm_area"    # index = area
    ARM_ALL = "arm_all"            # whole system
    DISARM_ALL = "disarm_all"
    NIGHT_ON = "night_on"          # night mode is a hub-level command
    NIGHT_OFF = "night_off"
    PG_ON = "pg_on"                # index = PG output
    PG_OFF = "pg_off"
    VI_PULSE = "vi_pulse"          # index = virtual input (runs the action assigned on the gateway)


_NEEDS_INDEX = {
    CommandType.ARM_AREA,
    CommandType.DISARM_AREA,
    CommandType.PG_ON,
    CommandType.PG_OFF,
    CommandType.VI_PULSE,
}


@dataclass(frozen=True, slots=True)
class Command:
    type: CommandType
    index: int | None = None

    def __post_init__(self) -> None:
        if (self.type in _NEEDS_INDEX) != (self.index is not None):
            raise ValueError(f"{self.type} {'needs' if self.type in _NEEDS_INDEX else 'takes no'} index")
