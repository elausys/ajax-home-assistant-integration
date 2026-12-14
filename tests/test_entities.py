"""Entity, coordinator, device and repair tests: everything goes through a running config entry."""

import asyncio
from datetime import timedelta
import json
from types import MappingProxyType
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.components.diagnostics import get_diagnostics_for_config_entry

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.helpers.discovery_flow import DiscoveryKey
from homeassistant.util import dt as dt_util

from custom_components.elausys_ajax import async_remove_config_entry_device
from custom_components.elausys_ajax.const import DOMAIN
from custom_components.elausys_ajax.coordinator import UPDATE_INTERVAL
from pyelausys_ajax import ConnectionFailed, WriteDisabled
from pyelausys_ajax import modbus as m

from .conftest import make_entry, setup_entry

MAC = "aa:bb:cc:dd:ee:ff"


def entity_id(hass: HomeAssistant, entry: Any, domain: str, suffix: str) -> str:
    found = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}-{suffix}")
    assert found, f"no {domain} entity {suffix}"
    return found


async def refresh(hass: HomeAssistant) -> None:
    """Run one coordinator update now."""
    async_fire_time_changed(hass, dt_util.utcnow() + UPDATE_INTERVAL + timedelta(seconds=1))
    await hass.async_block_till_done(wait_background_tasks=True)


async def wait_for_state(hass: HomeAssistant, entity: str, state: str) -> None:
    """Wait for the debounced refresh that follows a command."""
    for _ in range(60):
        if hass.states.get(entity).state == state:
            return
        await asyncio.sleep(0.05)
    assert hass.states.get(entity).state == state


async def test_states_follow_the_gateway(hass: HomeAssistant, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port)
    await setup_entry(hass, entry)

    system = entity_id(hass, entry, "alarm_control_panel", "system")
    area1 = entity_id(hass, entry, "alarm_control_panel", "area-1")
    area2 = entity_id(hass, entry, "alarm_control_panel", "area-2")
    zone3 = entity_id(hass, entry, "binary_sensor", "zone-3")
    zone4 = entity_id(hass, entry, "binary_sensor", "zone-4")
    pg1 = entity_id(hass, entry, "switch", "pg-1")
    camera3 = entity_id(hass, entry, "binary_sensor", "camera-3")
    intrusion2 = entity_id(hass, entry, "binary_sensor", "area-2-intrusion")
    mains = entity_id(hass, entry, "binary_sensor", "ac_fault")

    assert hass.states.get(system).state == "disarmed"
    assert hass.states.get(zone3).state == STATE_OFF
    assert hass.states.get(camera3).state == STATE_OFF
    assert hass.states.get(camera3).attributes["device_class"] == "motion"
    assert hass.states.get(camera3).attributes["friendly_name"].endswith("Camera event 3")
    assert hass.states.get(zone3).attributes["device_class"] == "door"
    assert "device_class" not in hass.states.get(zone4).attributes
    assert hass.states.get(zone3).attributes["friendly_name"].endswith("Zone 3")

    fake_gateway.set_area(1, armed=True)
    fake_gateway.coils[m.COIL_ZONES + 2] = True
    fake_gateway.coils[m.COIL_PG_STATUS] = True
    fake_gateway.coils[m.COIL_PG_STATUS + 2] = True  # the camera event of PG 3: a pulse
    fake_gateway.coils[m.COIL_AC_FAULT] = True
    await refresh(hass)

    assert hass.states.get(area1).state == "armed_away"
    assert hass.states.get(area2).state == "disarmed"
    assert hass.states.get(system).state == "armed_custom_bypass"  # the areas disagree
    assert hass.states.get(zone3).state == STATE_ON
    assert hass.states.get(pg1).state == STATE_ON
    assert hass.states.get(camera3).state == STATE_ON
    assert hass.states.get(mains).state == STATE_ON

    fake_gateway.set_area(2, armed=True, intrusion=True)
    await refresh(hass)
    assert hass.states.get(system).state == "triggered"
    assert hass.states.get(intrusion2).state == STATE_ON

    fake_gateway.set_area(2, intrusion=False, exit=True)
    await refresh(hass)
    assert hass.states.get(system).state == "arming"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_commands(hass: HomeAssistant, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port)
    await setup_entry(hass, entry)

    async def call(domain: str, service: str, entity: str) -> None:
        await hass.services.async_call(domain, service, {"entity_id": entity}, blocking=True)

    area2 = entity_id(hass, entry, "alarm_control_panel", "area-2")
    await call("alarm_control_panel", "alarm_arm_away", area2)
    assert fake_gateway.writes[-1] == (2, True)
    await wait_for_state(hass, area2, "armed_away")
    await call("alarm_control_panel", "alarm_disarm", area2)
    assert fake_gateway.writes[-1] == (3, True)
    await wait_for_state(hass, area2, "disarmed")

    system = entity_id(hass, entry, "alarm_control_panel", "system")
    await call("alarm_control_panel", "alarm_arm_away", system)
    assert fake_gateway.writes[-1] == (m.COIL_GLOBAL_ARM, True)
    await wait_for_state(hass, system, "armed_away")
    await call("alarm_control_panel", "alarm_arm_night", system)
    assert fake_gateway.writes[-1] == (m.COIL_GLOBAL_PARTIAL, True)
    await wait_for_state(hass, system, "armed_night")
    await call("alarm_control_panel", "alarm_disarm", system)  # leaves night mode by its own command
    assert fake_gateway.writes[-1] == (m.COIL_GLOBAL_PARTIAL, False)
    await wait_for_state(hass, system, "disarmed")
    await call("alarm_control_panel", "alarm_arm_away", system)
    await wait_for_state(hass, system, "armed_away")
    await call("alarm_control_panel", "alarm_disarm", system)
    assert fake_gateway.writes[-1] == (m.COIL_GLOBAL_DISARM, True)

    pg1 = entity_id(hass, entry, "switch", "pg-1")
    await call("switch", "turn_on", pg1)
    assert fake_gateway.writes[-1] == (m.COIL_PG_CTRL, True)
    await wait_for_state(hass, pg1, STATE_ON)
    await call("switch", "turn_off", pg1)
    assert fake_gateway.writes[-1] == (m.COIL_PG_CTRL, False)
    await call("button", "press", entity_id(hass, entry, "button", "vi-2"))
    assert fake_gateway.writes[-1] == (m.COIL_VI + 1, True)

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_refused_commands_raise_a_repair_issue_until_one_succeeds(hass: HomeAssistant, fake_gateway: Any) -> None:
    fake_gateway.write_enabled = False
    entry = make_entry(fake_gateway.port)
    await setup_entry(hass, entry)
    system = entity_id(hass, entry, "alarm_control_panel", "system")
    issue_id = f"write_disabled_{entry.entry_id}"

    with pytest.raises(HomeAssistantError, match="coil writes"):
        await hass.services.async_call("alarm_control_panel", "alarm_arm_away", {"entity_id": system}, blocking=True)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "write_disabled"
    assert issue.translation_placeholders == {"host": "127.0.0.1"}

    fake_gateway.write_enabled = True
    await hass.services.async_call("alarm_control_panel", "alarm_arm_away", {"entity_id": system}, blocking=True)
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_command_failure_is_reported(hass: HomeAssistant, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port)
    await setup_entry(hass, entry)
    with (
        patch("pyelausys_ajax.ModbusTransport.execute", side_effect=ConnectionFailed("gone")),
        pytest.raises(HomeAssistantError, match="did not accept the command: gone"),
    ):
        await hass.services.async_call(
            "alarm_control_panel",
            "alarm_arm_away",
            {"entity_id": entity_id(hass, entry, "alarm_control_panel", "system")},
            blocking=True,
        )
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"write_disabled_{entry.entry_id}") is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_entities_become_unavailable_and_recover(hass: HomeAssistant, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port)
    await setup_entry(hass, entry)
    system = entity_id(hass, entry, "alarm_control_panel", "system")
    zone3 = entity_id(hass, entry, "binary_sensor", "zone-3")

    with patch("pyelausys_ajax.ModbusTransport.poll", side_effect=ConnectionFailed("gone")):
        await refresh(hass)
        assert hass.states.get(system).state == STATE_UNAVAILABLE
        assert hass.states.get(zone3).state == STATE_UNAVAILABLE

    await refresh(hass)
    assert hass.states.get(system).state == "disarmed"
    assert hass.states.get(zone3).state == STATE_OFF
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("failing", ["connect", "poll"])
async def test_setup_is_retried_when_the_gateway_is_unreachable(
    hass: HomeAssistant, fake_gateway: Any, failing: str
) -> None:
    entry = make_entry(fake_gateway.port)
    entry.add_to_hass(hass)
    with patch(f"pyelausys_ajax.ModbusTransport.{failing}", side_effect=ConnectionFailed("gone")):
        assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_single_mode_and_a_firmware_without_pg_blocks(hass: HomeAssistant, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port, mode="single", areas=[1], pgs=[], vis=[])
    await setup_entry(hass, entry)
    assert len(hass.states.async_entity_ids("alarm_control_panel")) == 1
    assert hass.states.async_entity_ids("switch") == []
    assert hass.states.async_entity_ids("button") == []
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_disabled_by_default_and_categories(hass: HomeAssistant, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port)
    await setup_entry(hass, entry)
    registry = er.async_get(hass)

    siren = registry.async_get(entity_id(hass, entry, "binary_sensor", "area-1-siren"))
    assert siren is not None and siren.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    mains = registry.async_get(entity_id(hass, entry, "binary_sensor", "ac_fault"))
    assert mains is not None and mains.entity_category is not None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_devices(hass: HomeAssistant, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port, mac=MAC)
    await setup_entry(hass, entry)
    registry = dr.async_get(hass)

    gateway = registry.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
    assert gateway is not None
    assert (dr.CONNECTION_NETWORK_MAC, MAC) in gateway.connections
    assert gateway.manufacturer == "Elausys"
    assert gateway.name == "AJAX Alarm Gateway"  # no address in the device name
    assert gateway.configuration_url == "http://127.0.0.1"

    area = registry.async_get_device_by_identifier((DOMAIN, f"{entry.entry_id}-area-2"), entry.entry_id)
    assert area is not None
    assert area.name == "Area 2"
    assert area.via_device_id == gateway.id

    # stale devices: an area still selected stays, the gateway is never removable
    assert not await async_remove_config_entry_device(hass, entry, gateway)
    assert not await async_remove_config_entry_device(hass, entry, area)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "areas": [1]})
    assert await async_remove_config_entry_device(hass, entry, area)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "mode": "single", "areas": [1, 2]})
    assert await async_remove_config_entry_device(hass, entry, area)
    await hass.async_block_till_done()


async def test_diagnostics(hass: HomeAssistant, hass_client: Any, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port, mac=MAC)
    await setup_entry(hass, entry)
    # what Home Assistant keeps for a gateway found by DHCP
    discovery_key = DiscoveryKey(domain="dhcp", key=MAC, version=1)
    hass.config_entries.async_update_entry(entry, discovery_keys=MappingProxyType({"dhcp": (discovery_key,)}))
    result = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert result["entry"]["data"]["host"] == "**REDACTED**"
    assert result["entry"]["data"]["mac"] == "**REDACTED**"
    text = json.dumps(result)
    assert "127.0.0.1" not in text
    assert MAC not in text
    assert result["last_update_success"] is True
    assert result["capabilities"] == {"areas": 4, "zones": 96, "pg_outputs": 32, "virtual_inputs": 16}
    assert len(result["snapshot"]["zones"]) == 96
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_a_refusal_during_a_command_is_a_repair_issue(hass: HomeAssistant, fake_gateway: Any) -> None:
    """The same path as a real gateway answering exception 1, without touching the fake's switch."""
    entry = make_entry(fake_gateway.port)
    await setup_entry(hass, entry)
    system = entity_id(hass, entry, "alarm_control_panel", "system")
    with (
        patch("pyelausys_ajax.ModbusTransport.execute", side_effect=WriteDisabled("off")),
        pytest.raises(HomeAssistantError),
    ):
        await hass.services.async_call("alarm_control_panel", "alarm_arm_away", {"entity_id": system}, blocking=True)
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"write_disabled_{entry.entry_id}") is not None
    assert await hass.config_entries.async_unload(entry.entry_id)
