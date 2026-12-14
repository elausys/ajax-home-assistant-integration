"""Diagnostics download."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.core import HomeAssistant

from .coordinator import AjaxConfigEntry

# The title, the unique ID and the DHCP discovery keys carry the address too.
TO_REDACT = {CONF_HOST, CONF_MAC, "title", "unique_id", "discovery_keys"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: AjaxConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    capabilities = coordinator.gateway.capabilities
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "last_update_success": coordinator.last_update_success,
        "capabilities": asdict(capabilities) if capabilities else None,
        "snapshot": asdict(coordinator.data),
    }
