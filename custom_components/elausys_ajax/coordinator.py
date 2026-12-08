"""Data update coordinator: reads the whole gateway in one Modbus request."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from pyelausys_ajax import (
    Command,
    Gateway,
    GatewayError,
    ModbusTransport,
    Snapshot,
    WriteDisabled,
)

from .const import CONF_UNIT, DOMAIN, ISSUE_WRITE_DISABLED

_LOGGER = logging.getLogger(__name__)

# The gateway offers no push over Modbus. An alarm state is worth reading often, and one request
# of at most 29 bytes every 3 s is nothing for the LAN or for the gateway.
UPDATE_INTERVAL = timedelta(seconds=3)
# After a command, wait for the gateway to apply it before reading the state back.
REFRESH_DELAY = 0.5

type AjaxConfigEntry = ConfigEntry[AjaxCoordinator]


class AjaxCoordinator(DataUpdateCoordinator[Snapshot]):
    """Owns the one Modbus connection of a gateway (it serves a single client at a time)."""

    config_entry: AjaxConfigEntry

    def __init__(self, hass: HomeAssistant, entry: AjaxConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            request_refresh_debouncer=Debouncer(hass, _LOGGER, cooldown=REFRESH_DELAY, immediate=False),
        )
        self.gateway = Gateway(ModbusTransport(entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_UNIT]))

    async def _async_setup(self) -> None:
        try:
            await self.gateway.async_connect()
        except GatewayError as err:
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"host": self.config_entry.data[CONF_HOST]},
            ) from err

    async def _async_update_data(self) -> Snapshot:
        try:
            return await self.gateway.async_poll()
        except GatewayError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"host": self.config_entry.data[CONF_HOST]},
            ) from err

    async def async_execute(self, command: Command) -> None:
        """Run a command, then read the state back. Raises `HomeAssistantError` when refused."""
        try:
            await self.gateway.async_execute(command)
        except WriteDisabled as err:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                f"{ISSUE_WRITE_DISABLED}_{self.config_entry.entry_id}",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_WRITE_DISABLED,
                translation_placeholders={"host": self.config_entry.data[CONF_HOST]},
            )
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="write_disabled") from err
        except GatewayError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_failed", translation_placeholders={"error": str(err)}
            ) from err
        ir.async_delete_issue(self.hass, DOMAIN, f"{ISSUE_WRITE_DISABLED}_{self.config_entry.entry_id}")
        await self.async_request_refresh()

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        await self.gateway.async_close()
