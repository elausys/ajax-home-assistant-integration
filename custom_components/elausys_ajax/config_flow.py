"""Config flow: connect, then choose which gateway objects become entities.

Discovery: the gateway announces itself in DHCP with the hostname `elausys-ajax-<mac>` (manifest
`dhcp` matcher). Gateways that do not send it yet are added by hand. Modbus offers no serial
number, so a hand-made entry is identified by its address and a discovered one by its MAC.
"""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import probatio as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryBaseFlow,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from pyelausys_ajax import DEFAULT_PORT, DEFAULT_UNIT, GatewayCapabilities, GatewayError, ModbusTransport

from .const import (
    CONF_AREAS,
    CONF_CAMERAS,
    CONF_MODE,
    CONF_PGS,
    CONF_UNIT,
    CONF_VIS,
    CONF_ZONES,
    DEFAULT_ZONE_CLASS,
    DOMAIN,
    MODE_PARTITIONS,
    MODE_SINGLE,
    ZONE_CLASSES,
)

_LOGGER = logging.getLogger(__name__)


async def probe(host: str, port: int, unit: int) -> GatewayCapabilities:
    """Open a connection, read what the firmware exposes, close. The gateway serves one Modbus
    client at a time: while an entry is running, a probe of the same gateway finds it busy."""
    transport = ModbusTransport(host, port, unit)
    try:
        return await transport.connect()
    finally:
        await transport.close()


def _multi(label: str, count: int) -> SelectSelector:
    options = [SelectOptionDict(value=str(i), label=f"{label} {i}") for i in range(1, count + 1)]
    return SelectSelector(SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.DROPDOWN))


def _ints(values: list[str]) -> list[int]:
    return sorted(int(v) for v in values)


def _connection_schema(port: int, unit: int, with_host: bool = True) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if with_host:
        fields[vol.Required(CONF_HOST)] = str
    fields[vol.Required(CONF_PORT, default=port)] = vol.All(vol.Coerce(int), vol.Range(min=1, max=65535))
    fields[vol.Required(CONF_UNIT, default=unit)] = vol.All(
        NumberSelector(NumberSelectorConfig(min=0, max=255, step=1, mode=NumberSelectorMode.BOX)), vol.Coerce(int)
    )
    return vol.Schema(fields)


class _ObjectSelection(ConfigEntryBaseFlow):
    """Steps shared by the config flow and the options flow: which objects become entities."""

    _caps: GatewayCapabilities
    _selection: dict[str, Any]
    _previous: Mapping[str, Any]
    _pending_zones: list[int]

    async def _async_finish(self) -> ConfigFlowResult:
        raise NotImplementedError

    async def async_step_mode(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._selection[CONF_MODE] = user_input[CONF_MODE]
            if user_input[CONF_MODE] == MODE_PARTITIONS:
                return await self.async_step_areas()
            self._selection[CONF_AREAS] = [1]
            return await self.async_step_zones()
        schema = vol.Schema(
            {
                vol.Required(CONF_MODE, default=self._previous.get(CONF_MODE, MODE_SINGLE)): SelectSelector(
                    SelectSelectorConfig(
                        options=[MODE_SINGLE, MODE_PARTITIONS], translation_key="mode", mode=SelectSelectorMode.LIST
                    )
                )
            }
        )
        return self.async_show_form(step_id="mode", data_schema=schema)

    async def async_step_areas(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._selection[CONF_AREAS] = _ints(user_input[CONF_AREAS]) or [1]
            return await self.async_step_zones()
        default = [str(a) for a in self._previous.get(CONF_AREAS, range(1, self._caps.areas + 1))]
        schema = vol.Schema({vol.Required(CONF_AREAS, default=default): _multi("Area", self._caps.areas)})
        return self.async_show_form(step_id="areas", data_schema=schema)

    async def async_step_zones(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._pending_zones = _ints(user_input[CONF_ZONES])
            if not self._pending_zones:
                self._selection[CONF_ZONES] = {}
                return await self._async_next_after_zones()
            return await self.async_step_zone_types()
        default = list(self._previous.get(CONF_ZONES, {}))
        schema = vol.Schema({vol.Required(CONF_ZONES, default=default): _multi("Zone", self._caps.zones)})
        return self.async_show_form(step_id="zones", data_schema=schema)

    async def async_step_zone_types(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._selection[CONF_ZONES] = {str(z): user_input[f"Zone {z}"] for z in self._pending_zones}
            return await self._async_next_after_zones()
        previous = self._previous.get(CONF_ZONES, {})
        schema = vol.Schema(
            {
                vol.Required(f"Zone {z}", default=previous.get(str(z), DEFAULT_ZONE_CLASS)): SelectSelector(
                    SelectSelectorConfig(
                        options=ZONE_CLASSES, translation_key="zone_class", mode=SelectSelectorMode.DROPDOWN
                    )
                )
                for z in self._pending_zones
            }
        )
        return self.async_show_form(step_id="zone_types", data_schema=schema)

    async def _async_next_after_zones(self) -> ConfigFlowResult:
        if self._caps.pg_outputs or self._caps.virtual_inputs:
            return await self.async_step_io()
        self._selection[CONF_PGS] = []
        self._selection[CONF_CAMERAS] = []
        self._selection[CONF_VIS] = []
        return await self._async_finish()

    async def async_step_io(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            cameras = _ints(user_input.get(CONF_CAMERAS, []))
            self._selection[CONF_CAMERAS] = cameras
            # a PG follows either a switch or a camera: the gateway refuses commands for a camera PG
            self._selection[CONF_PGS] = [n for n in _ints(user_input.get(CONF_PGS, [])) if n not in cameras]
            self._selection[CONF_VIS] = _ints(user_input.get(CONF_VIS, []))
            return await self._async_finish()
        fields: dict[Any, Any] = {}
        if self._caps.pg_outputs:
            default = [str(n) for n in self._previous.get(CONF_PGS, [])]
            fields[vol.Required(CONF_PGS, default=default)] = _multi("PG output", self._caps.pg_outputs)
            default = [str(n) for n in self._previous.get(CONF_CAMERAS, [])]
            fields[vol.Required(CONF_CAMERAS, default=default)] = _multi("PG output", self._caps.pg_outputs)
        if self._caps.virtual_inputs:
            default = [str(n) for n in self._previous.get(CONF_VIS, [])]
            fields[vol.Required(CONF_VIS, default=default)] = _multi("Virtual input", self._caps.virtual_inputs)
        return self.async_show_form(step_id="io", data_schema=vol.Schema(fields))


class ElausysAjaxConfigFlow(_ObjectSelection, ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._host = ""
        self._mac: str | None = None
        self._port = DEFAULT_PORT
        self._unit = DEFAULT_UNIT
        self._selection = {}
        self._previous = {}
        self._pending_zones = []

    # --- connection --------------------------------------------------------------------

    async def _async_connect(self, errors: dict[str, str]) -> bool:
        try:
            self._caps = await probe(self._host, self._port, self._unit)
        except GatewayError:
            errors["base"] = "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected exception while connecting to the gateway")
            errors["base"] = "unknown"
        return not errors

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._host = user_input[CONF_HOST].strip()
            self._port, self._unit = user_input[CONF_PORT], user_input[CONF_UNIT]
            self._async_abort_entries_match({CONF_HOST: self._host})
            if await self._async_connect(errors):
                await self.async_set_unique_id(f"{self._host}:{self._port}", raise_on_progress=False)
                self._abort_if_unique_id_configured()
                return await self.async_step_mode()
        schema = self.add_suggested_values_to_schema(
            _connection_schema(self._port, self._unit), user_input or {CONF_HOST: self._host}
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> ConfigFlowResult:
        self._mac = format_mac(discovery_info.macaddress)
        await self.async_set_unique_id(self._mac)
        self._abort_if_unique_id_configured(updates={CONF_HOST: discovery_info.ip})
        self._async_abort_entries_match({CONF_HOST: discovery_info.ip})
        self._host = discovery_info.ip
        self.context["title_placeholders"] = {"host": self._host}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._port, self._unit = user_input[CONF_PORT], user_input[CONF_UNIT]
            if await self._async_connect(errors):
                return await self.async_step_mode()
        return self.async_show_form(
            step_id="discovery_confirm",
            data_schema=_connection_schema(self._port, self._unit, with_host=False),
            description_placeholders={"host": self._host},
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            self._host = user_input[CONF_HOST].strip()
            self._port, self._unit = user_input[CONF_PORT], user_input[CONF_UNIT]
            if await self._async_connect(errors):
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_HOST: self._host, CONF_PORT: self._port, CONF_UNIT: self._unit}
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                _connection_schema(DEFAULT_PORT, DEFAULT_UNIT), user_input or entry.data
            ),
            errors=errors,
        )

    # --- end ---------------------------------------------------------------------------

    async def _async_finish(self) -> ConfigFlowResult:
        data: dict[str, Any] = {CONF_HOST: self._host, CONF_PORT: self._port, CONF_UNIT: self._unit}
        if self._mac:
            data[CONF_MAC] = self._mac
        return self.async_create_entry(title=f"AJAX Alarm Gateway ({self._host})", data=data, options=self._selection)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ElausysAjaxOptionsFlow()


class ElausysAjaxOptionsFlow(_ObjectSelection, OptionsFlowWithReload):
    """Re-select the objects. The running entry keeps the gateway's only Modbus socket, so the
    capabilities come from it instead of a new probe."""

    def __init__(self) -> None:
        self._selection = {}
        self._pending_zones = []

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self.config_entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        capabilities = self.config_entry.runtime_data.gateway.capabilities
        assert capabilities is not None  # set by the coordinator's setup, which loaded the entry
        self._caps = capabilities
        self._previous = self.config_entry.options
        return await self.async_step_mode()

    async def _async_finish(self) -> ConfigFlowResult:
        return self.async_create_entry(data=self._selection)
