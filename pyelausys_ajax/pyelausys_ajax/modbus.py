"""Modbus-TCP transport for the AJAX-MBTCP gateway.

Coil map: 4 areas, 96 zones, and the PG and virtual-input blocks of the cloud firmware. One TCP
connection, FC01 and FC05 only.
"""

from __future__ import annotations

import asyncio
import struct

from .exceptions import ConnectionFailed, ModbusException, ProtocolError, WriteDisabled
from .models import AreaStatus, Command, CommandType, GatewayCapabilities, Snapshot
from .transport import Transport

DEFAULT_PORT = 502
DEFAULT_UNIT = 1

FC_READ_COILS = 0x01
FC_WRITE_SINGLE_COIL = 0x05
EX_ILLEGAL_FUNCTION = 0x01
EX_ILLEGAL_DATA_ADDRESS = 0x02

AREAS = 4
ZONES = 96
PGS = 32
VIS = 16

COIL_AREA_CTRL = 0x0000       # + 2 * (area - 1) + {0: arm, 1: disarm}
COIL_GLOBAL_ARM = 0x0008
COIL_GLOBAL_DISARM = 0x0009
COIL_GLOBAL_PARTIAL = 0x000A  # ON = night on, OFF = night off
COIL_AREA_STATUS = 0x000B     # + 9 * (area - 1) + bit
COIL_ZONES = 0x002F           # + (zone - 1)
COIL_AC_FAULT = 0x008F
COIL_BATTERY_FAULT = 0x0090
COIL_PG_CTRL = 0x0091         # cloud firmware only
COIL_PG_STATUS = COIL_PG_CTRL + PGS
COIL_VI = COIL_PG_STATUS + PGS
COILS_BASE = COIL_BATTERY_FAULT + 1             # 145
COILS_CLOUD = COIL_VI + VIS                     # 225


class ModbusClient:
    """Minimal asyncio Modbus-TCP client. The gateway serves one client at a time and closes a
    connection idle for 60 s, so a dropped connection is reopened once per request."""

    def __init__(self, host: str, port: int = DEFAULT_PORT, unit: int = DEFAULT_UNIT, timeout: float = 3.0) -> None:
        self.host, self.port, self.unit, self.timeout = host, port, unit, timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._tid = 0
        self._lock = asyncio.Lock()

    async def connect(self) -> None:
        async with self._lock:
            await self._open()

    async def close(self) -> None:
        async with self._lock:
            await self._drop()

    async def _open(self) -> None:
        if self._writer is not None:
            return
        try:
            async with asyncio.timeout(self.timeout):
                self._reader, self._writer = await asyncio.open_connection(self.host, self.port)
        except (OSError, TimeoutError) as err:
            raise ConnectionFailed(f"cannot connect to {self.host}:{self.port}: {err!r}") from err

    async def _drop(self) -> None:
        writer, self._reader, self._writer = self._writer, None, None
        if writer is not None:
            # Never wait for the peer: a gateway that is restarting may not acknowledge the FIN, and
            # `wait_closed()` would then block (with the lock held) for minutes. Abort the socket.
            writer.transport.abort()

    async def _exchange(self, pdu: bytes) -> bytes:
        assert self._reader is not None and self._writer is not None
        self._tid = (self._tid + 1) & 0xFFFF
        async with asyncio.timeout(self.timeout):  # the write too: drain() can block on a stalled peer
            self._writer.write(struct.pack(">HHHB", self._tid, 0, len(pdu) + 1, self.unit) + pdu)
            await self._writer.drain()
            tid, pid, length, _unit = struct.unpack(">HHHB", await self._reader.readexactly(7))
            if tid != self._tid or pid != 0 or not 2 <= length <= 254:
                raise ProtocolError(f"unexpected MBAP header tid={tid} pid={pid} len={length}")
            return await self._reader.readexactly(length - 1)

    async def _request(self, pdu: bytes) -> bytes:
        function = pdu[0]
        async with self._lock:
            for attempt in (1, 2):
                try:
                    await self._open()
                    body = await self._exchange(pdu)
                    break
                except (OSError, TimeoutError, asyncio.IncompleteReadError, ProtocolError) as err:
                    await self._drop()
                    if attempt == 2:
                        if isinstance(err, ProtocolError):
                            raise
                        raise ConnectionFailed(f"{self.host}:{self.port}: {err!r}") from err
        if body[0] == function | 0x80:
            raise ModbusException(function, body[1] if len(body) > 1 else 0)
        if body[0] != function:
            raise ProtocolError(f"function 0x{body[0]:02X} in the reply to 0x{function:02X}")
        return body

    async def read_coils(self, start: int, count: int) -> list[bool]:
        body = await self._request(struct.pack(">BHH", FC_READ_COILS, start, count))
        data = body[2 : 2 + body[1]]
        if len(data) * 8 < count:
            raise ProtocolError(f"{len(data)} bytes for {count} coils")
        return [bool(data[i // 8] >> (i % 8) & 1) for i in range(count)]

    async def write_coil(self, address: int, on: bool) -> None:
        try:
            await self._request(struct.pack(">BHH", FC_WRITE_SINGLE_COIL, address, 0xFF00 if on else 0))
        except ModbusException as err:
            if err.code == EX_ILLEGAL_FUNCTION:
                raise WriteDisabled("coil writes are off in the gateway settings") from err
            raise


class ModbusTransport(Transport):
    def __init__(self, host: str, port: int = DEFAULT_PORT, unit: int = DEFAULT_UNIT, timeout: float = 3.0) -> None:
        self.client = ModbusClient(host, port, unit, timeout)
        self._coils = COILS_BASE

    async def connect(self) -> GatewayCapabilities:
        await self.client.connect()
        try:
            await self.client.read_coils(0, COILS_CLOUD)
            self._coils = COILS_CLOUD
        except ModbusException as err:
            if err.code != EX_ILLEGAL_DATA_ADDRESS:
                raise
            await self.client.read_coils(0, COILS_BASE)  # firmware without the PG / VI blocks
            self._coils = COILS_BASE
        cloud = self._coils == COILS_CLOUD
        return GatewayCapabilities(AREAS, ZONES, PGS if cloud else 0, VIS if cloud else 0)

    async def close(self) -> None:
        await self.client.close()

    async def poll(self) -> Snapshot:
        coils = await self.client.read_coils(0, self._coils)
        bits = AreaStatus.BITS
        areas = tuple(
            AreaStatus.from_bits(coils[COIL_AREA_STATUS + bits * i : COIL_AREA_STATUS + bits * (i + 1)])
            for i in range(AREAS)
        )
        return Snapshot(
            areas=areas,
            zones=tuple(coils[COIL_ZONES : COIL_ZONES + ZONES]),
            ac_fault=coils[COIL_AC_FAULT],
            battery_fault=coils[COIL_BATTERY_FAULT],
            pg=tuple(coils[COIL_PG_STATUS : COIL_PG_STATUS + PGS]) if self._coils == COILS_CLOUD else (),
        )

    async def execute(self, command: Command) -> None:
        address, on = self._coil_for(command)
        await self.client.write_coil(address, on)

    def _coil_for(self, command: Command) -> tuple[int, bool]:
        kind, n = command.type, command.index
        if kind is CommandType.ARM_AREA:
            return COIL_AREA_CTRL + 2 * (self._check(n, AREAS) - 1), True
        if kind is CommandType.DISARM_AREA:
            return COIL_AREA_CTRL + 2 * (self._check(n, AREAS) - 1) + 1, True
        if kind is CommandType.ARM_ALL:
            return COIL_GLOBAL_ARM, True
        if kind is CommandType.DISARM_ALL:
            return COIL_GLOBAL_DISARM, True
        if kind is CommandType.NIGHT_ON:
            return COIL_GLOBAL_PARTIAL, True
        if kind is CommandType.NIGHT_OFF:
            return COIL_GLOBAL_PARTIAL, False
        if self._coils != COILS_CLOUD:
            raise ValueError(f"{kind} needs the cloud firmware")
        if kind in (CommandType.PG_ON, CommandType.PG_OFF):
            return COIL_PG_CTRL + self._check(n, PGS) - 1, kind is CommandType.PG_ON
        if kind is CommandType.VI_PULSE:
            return COIL_VI + self._check(n, VIS) - 1, True
        raise ValueError(f"unknown command {kind}")

    @staticmethod
    def _check(n: int | None, maximum: int) -> int:
        if n is None or not 1 <= n <= maximum:
            raise ValueError(f"index {n} out of range 1..{maximum}")
        return n
