"""In-process Modbus-TCP server that behaves like the AJAX-MBTCP gateway's coil map.

FC01 / FC05 only, exception 1 for writes when `write_enabled` is off, exception 2 outside the map,
one client at a time is not enforced here (the client under test only opens one).
"""

from __future__ import annotations

import asyncio
import struct

from pyelausys_ajax import modbus as m


class FakeGateway:
    def __init__(self, cloud: bool = True, write_enabled: bool = True) -> None:
        self.total = m.COILS_CLOUD if cloud else m.COILS_BASE
        self.coils = [False] * self.total
        self.write_enabled = write_enabled
        self.connections = 0
        self.writes: list[tuple[int, bool]] = []
        self._server: asyncio.Server | None = None
        self.port = 0

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        assert self._server is not None
        self._server.close()
        await self._server.wait_closed()

    def drop_clients(self) -> None:
        """Close every open connection, like the gateway's 60 s idle timeout."""
        for writer in list(getattr(self, "_writers", [])):
            writer.close()

    # --- state helpers ---------------------------------------------------------------

    def set_area(self, area: int, **bits: bool) -> None:
        names = ["disarmed", "entry", "exit", "armed", "partial", "fire", "siren", "panic", "intrusion"]
        base = m.COIL_AREA_STATUS + 9 * (area - 1)
        for name, value in bits.items():
            self.coils[base + names.index(name)] = value

    # --- server ----------------------------------------------------------------------

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        self.__dict__.setdefault("_writers", []).append(writer)
        try:
            while True:
                tid, _pid, length, unit = struct.unpack(">HHHB", await reader.readexactly(7))
                pdu = await reader.readexactly(length - 1)
                reply = self._pdu(pdu)
                writer.write(struct.pack(">HHHB", tid, 0, len(reply) + 1, unit) + reply)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    def _pdu(self, pdu: bytes) -> bytes:
        fc = pdu[0]
        if fc == m.FC_READ_COILS:
            start, count = struct.unpack(">HH", pdu[1:5])
            if count < 1 or start + count > self.total:
                return bytes([fc | 0x80, m.EX_ILLEGAL_DATA_ADDRESS])
            data = bytearray((count + 7) // 8)
            for i in range(count):
                if self.coils[start + i]:
                    data[i // 8] |= 1 << (i % 8)
            return bytes([fc, len(data)]) + bytes(data)
        if fc == m.FC_WRITE_SINGLE_COIL:
            if not self.write_enabled:
                return bytes([fc | 0x80, m.EX_ILLEGAL_FUNCTION])
            addr, value = struct.unpack(">HH", pdu[1:5])
            if addr >= self.total:
                return bytes([fc | 0x80, m.EX_ILLEGAL_DATA_ADDRESS])
            on = value == 0xFF00
            self.writes.append((addr, on))
            self._apply(addr, on)
            return pdu[:5]
        return bytes([fc | 0x80, m.EX_ILLEGAL_FUNCTION])

    def _apply(self, addr: int, on: bool) -> None:
        """Pulse coils reset at once; a PG control sets its status; an arm sets the armed bit."""
        if m.COIL_AREA_CTRL <= addr < m.COIL_GLOBAL_ARM:
            area, disarm = divmod(addr - m.COIL_AREA_CTRL, 2)
            self.set_area(area + 1, armed=not disarm, disarmed=bool(disarm))
        elif addr == m.COIL_GLOBAL_ARM:
            for area in range(1, m.AREAS + 1):
                self.set_area(area, armed=True, partial=False, disarmed=False)
        elif addr == m.COIL_GLOBAL_DISARM:
            for area in range(1, m.AREAS + 1):
                self.set_area(area, armed=False, partial=False, disarmed=True)
        elif addr == m.COIL_GLOBAL_PARTIAL:  # ON = night on, OFF = night off
            for area in range(1, m.AREAS + 1):
                self.set_area(area, armed=False, partial=on, disarmed=not on)
        elif m.COIL_PG_CTRL <= addr < m.COIL_PG_STATUS:
            self.coils[m.COIL_PG_STATUS + addr - m.COIL_PG_CTRL] = on
