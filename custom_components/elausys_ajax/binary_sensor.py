"""Binary sensors: zones, area alarms and the power faults."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from pyelausys_ajax import AreaStatus, Snapshot

from .const import CONF_AREAS, CONF_CAMERAS, CONF_MODE, CONF_ZONES, MODE_PARTITIONS
from .coordinator import AjaxConfigEntry, AjaxCoordinator
from .entity import AjaxEntity, area_device, gateway_device

PARALLEL_UPDATES = 0

ZONE_DEVICE_CLASS: dict[str, BinarySensorDeviceClass | None] = {
    "motion": BinarySensorDeviceClass.MOTION,
    "door": BinarySensorDeviceClass.DOOR,
    "window": BinarySensorDeviceClass.WINDOW,
    "smoke": BinarySensorDeviceClass.SMOKE,
    "other": None,
}


@dataclass(frozen=True, kw_only=True)
class AreaSensorDescription:
    key: str
    device_class: BinarySensorDeviceClass
    value: Callable[[AreaStatus], bool]
    enabled_default: bool = True


AREA_SENSORS = (
    AreaSensorDescription(key="fire", device_class=BinarySensorDeviceClass.SMOKE, value=lambda s: s.fire),
    AreaSensorDescription(key="intrusion", device_class=BinarySensorDeviceClass.SAFETY, value=lambda s: s.intrusion),
    AreaSensorDescription(key="panic", device_class=BinarySensorDeviceClass.SAFETY, value=lambda s: s.panic),
    # The siren follows the alarms above, which most users automate on: off unless asked for.
    AreaSensorDescription(
        key="siren", device_class=BinarySensorDeviceClass.SOUND, value=lambda s: s.siren, enabled_default=False
    ),
)


@dataclass(frozen=True, kw_only=True)
class SystemSensorDescription:
    key: str
    device_class: BinarySensorDeviceClass
    value: Callable[[Snapshot], bool]


SYSTEM_SENSORS = (
    SystemSensorDescription(key="ac_fault", device_class=BinarySensorDeviceClass.PROBLEM, value=lambda s: s.ac_fault),
    SystemSensorDescription(
        key="battery_fault", device_class=BinarySensorDeviceClass.BATTERY, value=lambda s: s.battery_fault
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: AjaxConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    partitions = entry.options[CONF_MODE] == MODE_PARTITIONS
    entities: list[AjaxEntity] = [AjaxSystemSensor(coordinator, entry, d) for d in SYSTEM_SENSORS]
    for area in entry.options[CONF_AREAS]:
        entities += [AjaxAreaSensor(coordinator, entry, area, partitions, d) for d in AREA_SENSORS]
    for zone, zone_class in entry.options[CONF_ZONES].items():
        entities.append(AjaxZoneSensor(coordinator, entry, int(zone), zone_class))
    entities += [AjaxCameraEvent(coordinator, entry, pg) for pg in entry.options.get(CONF_CAMERAS, [])]
    async_add_entities(entities)


class AjaxZoneSensor(AjaxEntity, BinarySensorEntity):
    """A detector. The gateway reports one bit per zone: on = alarm or fault."""

    _attr_translation_key = "zone"

    def __init__(self, coordinator: AjaxCoordinator, entry: AjaxConfigEntry, zone: int, zone_class: str) -> None:
        super().__init__(coordinator, f"zone-{zone}", gateway_device(entry))
        self._zone = zone
        self._attr_translation_placeholders = {"number": str(zone)}
        self._attr_device_class = ZONE_DEVICE_CLASS[zone_class]

    @property
    def is_on(self) -> bool:
        return self.snapshot.zones[self._zone - 1]


class AjaxCameraEvent(AjaxEntity, BinarySensorEntity):
    """A PG channel assigned to a camera event on the gateway: on for the hold time of the event."""

    _attr_translation_key = "camera_event"
    _attr_device_class = BinarySensorDeviceClass.MOTION

    def __init__(self, coordinator: AjaxCoordinator, entry: AjaxConfigEntry, pg: int) -> None:
        super().__init__(coordinator, f"camera-{pg}", gateway_device(entry))
        self._pg = pg
        self._attr_translation_placeholders = {"number": str(pg)}

    @property
    def is_on(self) -> bool:
        return self.snapshot.pg[self._pg - 1]


class AjaxAreaSensor(AjaxEntity, BinarySensorEntity):
    def __init__(
        self,
        coordinator: AjaxCoordinator,
        entry: AjaxConfigEntry,
        area: int,
        partitions: bool,
        description: AreaSensorDescription,
    ) -> None:
        super().__init__(coordinator, f"area-{area}-{description.key}", area_device(coordinator.hass, entry, area, partitions))
        self._area = area
        self._description = description
        self._attr_translation_key = description.key
        self._attr_device_class = description.device_class
        self._attr_entity_registry_enabled_default = description.enabled_default

    @property
    def is_on(self) -> bool:
        return self._description.value(self.snapshot.areas[self._area - 1])


class AjaxSystemSensor(AjaxEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, coordinator: AjaxCoordinator, entry: AjaxConfigEntry, description: SystemSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key, gateway_device(entry))
        self._description = description
        self._attr_translation_key = description.key
        self._attr_device_class = description.device_class

    @property
    def is_on(self) -> bool:
        return self._description.value(self.snapshot)
