"""Config flow tests: every step, every error with its recovery, discovery, reconfigure, options."""

from typing import Any
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from custom_components.elausys_ajax.const import (
    CONF_AREAS,
    CONF_CAMERAS,
    CONF_MODE,
    CONF_PGS,
    CONF_UNIT,
    CONF_VIS,
    CONF_ZONES,
    DOMAIN,
)
from pyelausys_ajax import ConnectionFailed, GatewayCapabilities

from .conftest import make_entry

pytestmark = pytest.mark.usefixtures("mock_setup_entry")

USER_INPUT = {CONF_HOST: "192.168.1.51", CONF_PORT: 502, CONF_UNIT: 1}
MAC = "aa:bb:cc:dd:ee:ff"


async def start_user_flow(hass: HomeAssistant) -> Any:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def select_objects(hass: HomeAssistant, result: Any, mode: str, options: bool = False) -> Any:
    """Walk the object-selection steps shared by the config and options flows."""
    manager = hass.config_entries.options if options else hass.config_entries.flow
    assert result["step_id"] == "mode"
    result = await manager.async_configure(result["flow_id"], {CONF_MODE: mode})
    if mode == "partitions":
        assert result["step_id"] == "areas"
        result = await manager.async_configure(result["flow_id"], {CONF_AREAS: ["1", "3"]})
    assert result["step_id"] == "zones"
    result = await manager.async_configure(result["flow_id"], {CONF_ZONES: ["2", "10"]})
    assert result["step_id"] == "zone_types"
    result = await manager.async_configure(result["flow_id"], {"Zone 2": "door", "Zone 10": "smoke"})
    assert result["step_id"] == "io"
    return await manager.async_configure(result["flow_id"], {CONF_PGS: ["1", "2"], CONF_CAMERAS: ["2", "5"], CONF_VIS: ["3", "4"]})


@pytest.mark.usefixtures("mock_probe")
async def test_user_flow_single_mode(hass: HomeAssistant) -> None:
    result = await start_user_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    result = await select_objects(hass, result, "single")

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "AJAX Alarm Gateway (192.168.1.51)"
    assert result["data"] == USER_INPUT
    assert result["result"].unique_id == "192.168.1.51:502"
    assert result["options"] == {
        CONF_MODE: "single",
        CONF_AREAS: [1],
        CONF_ZONES: {"2": "door", "10": "smoke"},
        CONF_PGS: [1],  # PG 2 is a camera event: it is not a switch
        CONF_CAMERAS: [2, 5],
        CONF_VIS: [3, 4],
    }


async def test_user_flow_probes_a_real_gateway(hass: HomeAssistant, fake_gateway: Any) -> None:
    result = await start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "127.0.0.1", CONF_PORT: fake_gateway.port, CONF_UNIT: 1}
    )
    assert result["step_id"] == "mode"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MODE: "single"})
    assert result["step_id"] == "zones"
    # the cloud firmware has PG and virtual-input blocks: the flow offers them after the zones
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ZONES: []})
    assert result["step_id"] == "io"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == f"127.0.0.1:{fake_gateway.port}"


@pytest.mark.usefixtures("mock_probe")
async def test_user_flow_partition_mode(hass: HomeAssistant) -> None:
    result = await start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    result = await select_objects(hass, result, "partitions")

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "192.168.1.51:502"
    assert result["options"][CONF_AREAS] == [1, 3]


async def test_user_flow_without_zones_and_without_pg_blocks(hass: HomeAssistant, mock_probe: AsyncMock) -> None:
    mock_probe.return_value = GatewayCapabilities(4, 96, 0, 0)  # firmware without the PG / VI blocks
    result = await start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MODE: "single"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ZONES: []})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_ZONES] == {}
    assert result["options"][CONF_PGS] == [] and result["options"][CONF_VIS] == []
    assert result["options"][CONF_CAMERAS] == []


async def test_no_area_selected_keeps_area_one(hass: HomeAssistant, mock_probe: AsyncMock) -> None:
    mock_probe.return_value = GatewayCapabilities(4, 96, 0, 0)
    result = await start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MODE: "partitions"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_AREAS: []})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ZONES: []})
    assert result["options"][CONF_AREAS] == [1]


@pytest.mark.parametrize(
    ("exception", "error"),
    [(ConnectionFailed("busy"), "cannot_connect"), (RuntimeError("boom"), "unknown")],
)
async def test_user_flow_errors_recover(
    hass: HomeAssistant, mock_probe: AsyncMock, exception: Exception, error: str
) -> None:
    mock_probe.side_effect = exception
    result = await start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": error}

    mock_probe.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    result = await select_objects(hass, result, "single")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "192.168.1.51:502"


@pytest.mark.usefixtures("mock_probe")
async def test_user_flow_same_host_is_already_configured(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id="192.168.1.51:502", data=USER_INPUT).add_to_hass(hass)

    result = await start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.usefixtures("mock_probe")
async def test_user_flow_same_unique_id_is_already_configured(hass: HomeAssistant) -> None:
    # same address and port written another way (the host differs, the unique ID does not)
    MockConfigEntry(
        domain=DOMAIN, unique_id="192.168.1.51:502", data={**USER_INPUT, CONF_HOST: "gateway.local"}
    ).add_to_hass(hass)

    result = await start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# --- DHCP discovery --------------------------------------------------------------------


def dhcp_info(ip: str = "192.168.1.51") -> DhcpServiceInfo:
    return DhcpServiceInfo(ip=ip, hostname="elausys-ajax-ddeeff", macaddress="aabbccddeeff")


async def start_dhcp_flow(hass: HomeAssistant, ip: str = "192.168.1.51") -> Any:
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_DHCP}, data=dhcp_info(ip)
    )


@pytest.mark.usefixtures("mock_probe")
async def test_dhcp_discovery(hass: HomeAssistant) -> None:
    result = await start_dhcp_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    assert result["description_placeholders"] == {"host": "192.168.1.51"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PORT: 502, CONF_UNIT: 1})
    result = await select_objects(hass, result, "single")

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {**USER_INPUT, CONF_MAC: MAC}
    assert result["result"].unique_id == MAC


@pytest.mark.parametrize(
    ("exception", "error"),
    [(ConnectionFailed("busy"), "cannot_connect"), (RuntimeError("boom"), "unknown")],
)
async def test_dhcp_discovery_errors_recover(
    hass: HomeAssistant, mock_probe: AsyncMock, exception: Exception, error: str
) -> None:
    mock_probe.side_effect = exception
    result = await start_dhcp_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PORT: 502, CONF_UNIT: 1})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    assert result["errors"] == {"base": error}

    mock_probe.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PORT: 502, CONF_UNIT: 1})
    result = await select_objects(hass, result, "single")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == MAC


async def test_dhcp_discovery_updates_the_address_of_a_known_gateway(hass: HomeAssistant) -> None:
    entry = make_entry(502, mac=MAC)
    entry.add_to_hass(hass)

    result = await start_dhcp_flow(hass, ip="192.168.1.77")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == "192.168.1.77"


async def test_dhcp_discovery_of_a_gateway_added_by_hand(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id="192.168.1.51:502", data=USER_INPUT).add_to_hass(hass)

    result = await start_dhcp_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# --- reconfigure -----------------------------------------------------------------------


async def test_reconfigure(hass: HomeAssistant, mock_probe: AsyncMock) -> None:
    entry = make_entry(502)
    entry.add_to_hass(hass)

    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    mock_probe.side_effect = ConnectionFailed("busy")
    new = {CONF_HOST: " 192.168.1.99 ", CONF_PORT: 1502, CONF_UNIT: 2}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], new)
    assert result["errors"] == {"base": "cannot_connect"}

    mock_probe.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], new)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert dict(entry.data) == {CONF_HOST: "192.168.1.99", CONF_PORT: 1502, CONF_UNIT: 2}
