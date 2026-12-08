import asyncio
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from fake_gateway import FakeGateway  # noqa: E402

from pyelausys_ajax import (  # noqa: E402
    AreaMode,
    AreaStatus,
    Command,
    CommandType,
    ConnectionFailed,
    Gateway,
    ModbusClient,
    ModbusException,
    ModbusTransport,
    ProtocolError,
    WriteDisabled,
)
from pyelausys_ajax import modbus as m  # noqa: E402


class AreaModeTest(unittest.TestCase):
    def test_priority(self):
        self.assertIs(AreaStatus(disarmed=True).mode, AreaMode.DISARMED)
        self.assertIs(AreaStatus(armed=True).mode, AreaMode.ARMED_AWAY)
        self.assertIs(AreaStatus(armed=True, partial=True).mode, AreaMode.ARMED_NIGHT)
        self.assertIs(AreaStatus(armed=True, exit_delay=True).mode, AreaMode.ARMING)
        self.assertIs(AreaStatus(armed=True, entry_delay=True).mode, AreaMode.PENDING)
        self.assertIs(AreaStatus(armed=True, entry_delay=True, intrusion=True).mode, AreaMode.TRIGGERED)
        self.assertIs(AreaStatus(fire=True).mode, AreaMode.TRIGGERED)

    def test_from_bits_order(self):
        status = AreaStatus.from_bits([False, False, False, True, False, False, True, False, False])
        self.assertTrue(status.armed)
        self.assertTrue(status.siren)
        self.assertFalse(status.panic)


class GatewayTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.fake = FakeGateway()
        await self.fake.start()

    async def asyncTearDown(self):
        self.fake.drop_clients()
        await self.fake.stop()

    def make(self, timeout=1.0):
        return Gateway(ModbusTransport("127.0.0.1", self.fake.port, timeout=timeout))

    async def test_probe_cloud_and_base_maps(self):
        gw = self.make()
        caps = await gw.async_connect()
        self.assertEqual((caps.areas, caps.zones, caps.pg_outputs, caps.virtual_inputs), (4, 96, 32, 16))
        self.assertEqual(gw.capabilities, caps)
        await gw.async_close()

        self.fake.drop_clients()
        await self.fake.stop()
        self.fake = FakeGateway(cloud=False)
        await self.fake.start()
        gw = self.make()
        caps = await gw.async_connect()
        self.assertEqual((caps.pg_outputs, caps.virtual_inputs), (0, 0))
        self.assertEqual((await gw.async_poll()).pg, ())
        with self.assertRaises(ValueError):
            await gw.async_execute(Command(CommandType.PG_ON, 1))
        await gw.async_close()

    async def test_snapshot_decoding(self):
        self.fake.set_area(2, armed=True, siren=True)
        self.fake.coils[m.COIL_ZONES + 4] = True
        self.fake.coils[m.COIL_BATTERY_FAULT] = True
        self.fake.coils[m.COIL_PG_STATUS + 2] = True
        gw = self.make()
        await gw.async_connect()
        snap = await gw.async_poll()
        self.assertIs(snap.areas[1].mode, AreaMode.ARMED_AWAY)
        self.assertTrue(snap.areas[1].siren)
        self.assertIs(snap.areas[0].mode, AreaMode.DISARMED)
        self.assertTrue(snap.zones[4])
        self.assertFalse(snap.zones[3])
        self.assertTrue(snap.battery_fault)
        self.assertFalse(snap.ac_fault)
        self.assertTrue(snap.pg[2])
        await gw.async_close()

    async def test_commands_write_the_right_coils(self):
        gw = self.make()
        await gw.async_connect()
        cases = [
            (Command(CommandType.ARM_AREA, 1), 0x0000, True),
            (Command(CommandType.DISARM_AREA, 1), 0x0001, True),
            (Command(CommandType.ARM_AREA, 4), 0x0006, True),
            (Command(CommandType.DISARM_AREA, 4), 0x0007, True),
            (Command(CommandType.ARM_ALL), 0x0008, True),
            (Command(CommandType.DISARM_ALL), 0x0009, True),
            (Command(CommandType.NIGHT_ON), 0x000A, True),
            (Command(CommandType.NIGHT_OFF), 0x000A, False),
            (Command(CommandType.PG_ON, 1), 0x0091, True),
            (Command(CommandType.PG_OFF, 32), 0x00B0, False),
            (Command(CommandType.VI_PULSE, 16), 0x00E0, True),
        ]
        for command, addr, on in cases:
            self.fake.writes.clear()
            await gw.async_execute(command)
            self.assertEqual(self.fake.writes, [(addr, on)], command)
        await gw.async_close()

    async def test_invalid_commands(self):
        gw = self.make()
        await gw.async_connect()
        for command in (Command(CommandType.ARM_AREA, 5), Command(CommandType.PG_ON, 33), Command(CommandType.VI_PULSE, 0)):
            with self.assertRaises(ValueError):
                await gw.async_execute(command)
        with self.assertRaises(ValueError):
            Command(CommandType.ARM_AREA)
        with self.assertRaises(ValueError):
            Command(CommandType.ARM_ALL, 1)
        await gw.async_close()

    async def test_writes_disabled(self):
        self.fake.write_enabled = False
        gw = self.make()
        await gw.async_connect()  # reading still works
        with self.assertRaises(WriteDisabled):
            await gw.async_execute(Command(CommandType.ARM_AREA, 1))
        await gw.async_close()

    async def test_other_write_exception_is_reported_as_such(self):
        client = ModbusClient("127.0.0.1", self.fake.port, timeout=1.0)
        with self.assertRaises(ModbusException) as ctx:
            await client.write_coil(0x7FFF, True)  # outside the map
        self.assertEqual(ctx.exception.code, m.EX_ILLEGAL_DATA_ADDRESS)
        self.assertEqual(ctx.exception.function, m.FC_WRITE_SINGLE_COIL)
        await client.close()

    async def test_unexpected_read_exception_is_not_swallowed_by_the_probe(self):
        # an address error on the 225-coil read means "base map"; any other exception is a failure
        original = self.fake._pdu

        def refuse(pdu: bytes) -> bytes:
            return bytes([pdu[0] | 0x80, m.EX_ILLEGAL_FUNCTION])

        self.fake._pdu = refuse
        gw = self.make()
        with self.assertRaises(ModbusException):
            await gw.async_connect()
        self.fake._pdu = original
        await gw.async_close()

    async def test_connection_refused(self):
        self.fake.drop_clients()
        await self.fake.stop()
        gw = self.make(timeout=0.5)
        with self.assertRaises(ConnectionFailed):
            await gw.async_connect()
        await self.fake.start()

    async def test_reconnects_after_the_gateway_drops_the_connection(self):
        gw = self.make()
        await gw.async_connect()
        self.fake.drop_clients()
        await asyncio.sleep(0.05)
        self.assertIsNotNone(await gw.async_poll())  # one transparent retry
        self.assertEqual(self.fake.connections, 2)
        await gw.async_close()
        await gw.async_close()  # safe twice


class BadReplyTest(unittest.IsolatedAsyncioTestCase):
    """A server that answers with whatever the test hands it."""

    async def serve(self, reply_for):
        async def handle(reader, writer):
            try:
                while True:
                    tid, _pid, length, unit = struct.unpack(">HHHB", await reader.readexactly(7))
                    pdu = await reader.readexactly(length - 1)
                    writer.write(reply_for(tid, unit, pdu))
                    await writer.drain()
            except (asyncio.IncompleteReadError, ConnectionError):
                pass
            finally:
                writer.close()

        self.server = await asyncio.start_server(handle, "127.0.0.1", 0)
        return ModbusClient("127.0.0.1", self.server.sockets[0].getsockname()[1], timeout=0.5)

    async def asyncTearDown(self):
        self.server.close()

    async def test_wrong_transaction_id(self):
        client = await self.serve(lambda tid, unit, pdu: struct.pack(">HHHB", tid + 1, 0, 3, unit) + bytes([pdu[0], 0]))
        with self.assertRaises(ProtocolError):
            await client.read_coils(0, 1)
        await client.close()

    async def test_wrong_function_in_the_reply(self):
        client = await self.serve(lambda tid, unit, pdu: struct.pack(">HHHB", tid, 0, 4, unit) + bytes([0x03, 1, 0]))
        with self.assertRaises(ProtocolError):
            await client.read_coils(0, 1)
        await client.close()

    async def test_too_few_data_bytes(self):
        client = await self.serve(lambda tid, unit, pdu: struct.pack(">HHHB", tid, 0, 4, unit) + bytes([pdu[0], 1, 0xFF]))
        with self.assertRaises(ProtocolError):
            await client.read_coils(0, 16)
        await client.close()

    async def test_exception_reply_without_a_code(self):
        client = await self.serve(lambda tid, unit, pdu: struct.pack(">HHHB", tid, 0, 2, unit) + bytes([pdu[0] | 0x80]))
        with self.assertRaises(ModbusException) as ctx:
            await client.read_coils(0, 1)
        self.assertEqual(ctx.exception.code, 0)
        await client.close()

    async def test_no_answer_is_a_connection_failure(self):
        client = await self.serve(lambda tid, unit, pdu: b"")
        with self.assertRaises(ConnectionFailed):
            await client.read_coils(0, 1)
        await client.close()

    async def test_close_never_waits_for_the_peer(self):
        # a gateway that is restarting may not acknowledge the close: it must not block the client
        client = await self.serve(lambda tid, unit, pdu: struct.pack(">HHHB", tid, 0, 4, unit) + bytes([pdu[0], 1, 0]))
        await client.read_coils(0, 1)
        async with asyncio.timeout(0.2):
            await client.close()
        self.assertIsNone(client._writer)


if __name__ == "__main__":
    unittest.main()
