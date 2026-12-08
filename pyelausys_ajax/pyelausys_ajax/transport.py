"""The interface a gateway transport implements.

Today's only transport is Modbus-TCP (`modbus.py`), which is polled. A push transport (a local
TLS-PSK session) would implement the same interface; `poll()` would then return the latest
state it received.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from .models import Command, GatewayCapabilities, Snapshot


class Transport(ABC):
    @abstractmethod
    async def connect(self) -> GatewayCapabilities:
        """Open the connection and find out what the firmware exposes."""

    @abstractmethod
    async def close(self) -> None:
        """Close the connection. Safe to call twice."""

    @abstractmethod
    async def poll(self) -> Snapshot:
        """Read the whole state."""

    @abstractmethod
    async def execute(self, command: Command) -> None:
        """Run a command. Raises `WriteDisabled` when the gateway refuses commands."""
