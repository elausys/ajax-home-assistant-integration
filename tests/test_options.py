"""Options flow tests, with a running entry."""

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr

from custom_components.elausys_ajax.const import (
    CONF_AREAS,
    CONF_CAMERAS,
    CONF_MODE,
    CONF_PGS,
    CONF_VIS,
    CONF_ZONES,
    DOMAIN,
)

from .conftest import make_entry, setup_entry
from .test_config_flow import select_objects


async def test_options_flow(hass: HomeAssistant, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port)
    await setup_entry(hass, entry)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await select_objects(hass, result, "single", options=True)  # the same steps as the setup

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_MODE] == "single"
    assert entry.options[CONF_AREAS] == [1]
    assert entry.options[CONF_ZONES] == {"2": "door", "10": "smoke"}
    assert entry.options[CONF_PGS] == [1]
    assert entry.options[CONF_CAMERAS] == [2, 5]
    assert entry.options[CONF_VIS] == [3, 4]
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_options_flow_keeps_the_previous_choices_as_defaults(hass: HomeAssistant, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port)
    await setup_entry(hass, entry)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "mode"
    assert result["data_schema"]({})[CONF_MODE] == "partitions"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_MODE: "partitions"})
    assert result["data_schema"]({})[CONF_AREAS] == ["1", "2"]
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_AREAS: ["1", "2"]})
    assert result["data_schema"]({})[CONF_ZONES] == ["3", "4"]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_deselected_areas_lose_their_devices(hass: HomeAssistant, fake_gateway: Any) -> None:
    entry = make_entry(fake_gateway.port)
    await setup_entry(hass, entry)
    registry = dr.async_get(hass)
    assert registry.async_get_device_by_identifier((DOMAIN, f"{entry.entry_id}-area-2"), entry.entry_id) is not None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_MODE: "partitions"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_AREAS: ["1"]})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_ZONES: []})
    await hass.config_entries.options.async_configure(result["flow_id"], {CONF_PGS: [], CONF_CAMERAS: [], CONF_VIS: []})
    await hass.async_block_till_done()

    assert registry.async_get_device_by_identifier((DOMAIN, f"{entry.entry_id}-area-1"), entry.entry_id) is not None
    assert registry.async_get_device_by_identifier((DOMAIN, f"{entry.entry_id}-area-2"), entry.entry_id) is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_options_flow_needs_a_running_entry(hass: HomeAssistant) -> None:
    entry = make_entry(502)
    entry.add_to_hass(hass)  # never set up

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_loaded"
