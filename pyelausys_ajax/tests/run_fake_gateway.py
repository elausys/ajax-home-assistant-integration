"""Run the fake gateway as a stand-alone Modbus-TCP server, to try the integration by hand.

    python run_fake_gateway.py [--host 127.0.0.1] [--port 5020] [--no-writes] [--base-map]

Zone 1 toggles every 5 s so something moves; commands from Home Assistant are printed and
change the state like the gateway would (area arm / disarm, night mode, PG outputs).
"""

import argparse
import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fake_gateway import FakeGateway  # noqa: E402

from pyelausys_ajax import modbus as m  # noqa: E402


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5020)
    ap.add_argument("--no-writes", action="store_true", help="refuse commands, like a gateway with coil writes off")
    ap.add_argument("--base-map", action="store_true", help="firmware without the PG / virtual input blocks")
    args = ap.parse_args()

    fake = FakeGateway(cloud=not args.base_map, write_enabled=not args.no_writes)
    fake.coils[m.COIL_AREA_STATUS] = True  # area 1 disarmed
    for area in range(1, m.AREAS + 1):
        fake.set_area(area, disarmed=True)
    server = await asyncio.start_server(fake._handle, args.host, args.port)
    print(f"fake gateway on {args.host}:{args.port}, writes {'off' if args.no_writes else 'on'}", flush=True)

    seen = 0
    async with server:
        while True:
            await asyncio.sleep(1)
            fake.coils[m.COIL_ZONES] = int(time.time()) // 5 % 2 == 0
            while seen < len(fake.writes):
                print("write", hex(fake.writes[seen][0]), fake.writes[seen][1], flush=True)
                seen += 1


asyncio.run(main())
