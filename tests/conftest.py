"""Test setup: the integration runs against the library's in-process fake gateway over real TCP."""

from collections.abc import AsyncGenerator, Generator
import pathlib
import sys
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PORT
from homeassistant.core import HomeAssistant

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "pyelausys_ajax" / "tests"))

from fake_gateway import FakeGateway  # noqa: E402

from custom_components.elausys_ajax.const import (  # noqa: E402
    CONF_AREAS,
    CONF_CAMERAS,
    CONF_MODE,
    CONF_PGS,
    CONF_UNIT,
    CONF_VIS,
    CONF_ZONES,
    DOMAIN,
)
from pyelausys_ajax import GatewayCapabilities  # noqa: E402

pytest_plugins = "pytest_homeassistant_custom_component"

if sys.platform == "win32":
    # Home Assistant is not supported on Windows (CI runs on Linux), but the tests can run there
    # for development: the plugin blocks every socket, and a Windows event loop needs an AF_INET
    # socketpair. The fake gateway needs real TCP anyway.
    import pytest_socket

    pytest_socket.disable_socket = lambda *args, **kwargs: None


@pytest.fixture(autouse=True)
def allow_local_sockets(socket_enabled: None) -> None:
    """The fake gateway is a real TCP server on localhost: the test plugin blocks sockets by default."""


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let the tests load the integration from custom_components."""


@pytest.fixture
async def fake_gateway() -> AsyncGenerator[FakeGateway]:
    fake = FakeGateway()
    await fake.start()
    yield fake
    fake.drop_clients()
    await fake.stop()


@pytest.fixture
def mock_setup_entry() -> Generator[None]:
    """Config flow tests that do not need the entry to run."""
    with patch("custom_components.elausys_ajax.async_setup_entry", return_value=True):
        yield


@pytest.fixture
def mock_probe() -> Generator[Any]:
    """A probe that finds a cloud-firmware gateway without opening a socket."""
    with patch(
        "custom_components.elausys_ajax.config_flow.probe", return_value=GatewayCapabilities(4, 96, 32, 16)
    ) as probe:
        yield probe


def make_entry(port: int, mac: str | None = None, **options: Any) -> MockConfigEntry:
    data: dict[str, Any] = {CONF_HOST: "127.0.0.1", CONF_PORT: port, CONF_UNIT: 1}
    if mac:
        data[CONF_MAC] = mac
    return MockConfigEntry(
        domain=DOMAIN,
        title="AJAX Alarm Gateway (127.0.0.1)",
        unique_id=mac or f"127.0.0.1:{port}",
        data=data,
        options={
            CONF_MODE: "partitions",
            CONF_AREAS: [1, 2],
            CONF_ZONES: {"3": "door", "4": "other"},
            CONF_PGS: [1],
            CONF_CAMERAS: [3],
            CONF_VIS: [2],
            **options,
        },
    )


async def setup_entry(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
