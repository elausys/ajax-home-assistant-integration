"""A gateway as the integration uses it."""

from __future__ import annotations

from .models import Command, GatewayCapabilities, Snapshot
from .transport import Transport


class Gateway:
    """Connect, read the state, run commands. Every method raises `GatewayError` on failure."""

    def __init__(self, transport: Transport) -> None:
        self._transport = transport
        self.capabilities: GatewayCapabilities | None = None

    async def async_connect(self) -> GatewayCapabilities:
        """Connect and probe the firmware."""
        self.capabilities = await self._transport.connect()
        return self.capabilities

    async def async_poll(self) -> Snapshot:
        return await self._transport.poll()

    async def async_execute(self, command: Command) -> None:
        await self._transport.execute(command)

    async def async_close(self) -> None:
        await self._transport.close()
