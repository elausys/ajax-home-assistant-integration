# pyelausys-ajax

Async, typed client for the Elausys AJAX gateways (AJAX-MBTCP). Home Assistant's `elausys_ajax`
integration is built on it; it has no Home Assistant dependency and no third-party dependency.

```python
gw = Gateway(ModbusTransport("192.168.1.51"))
caps = await gw.async_connect()            # probes the coil map
snapshot = await gw.async_poll()           # the whole state, one Modbus request
await gw.async_execute(Command(CommandType.ARM_AREA, 1))
await gw.async_close()
```

## Layers

| Module | Role |
|---|---|
| `models.py` | `AreaStatus` / `Snapshot` / `Command`: what the integration sees, whatever the transport |
| `transport.py` | `Transport` interface: `connect`, `poll`, `execute`, `close` |
| `modbus.py` | Modbus-TCP client (FC01/FC05) and `ModbusTransport`, with the gateway's coil map |
| `gateway.py` | The facade the integration uses |

## Gateway constraints this client respects

- The AJAX-MBTCP cloud build serves **one** Modbus-TCP client at a time: the client keeps a single
  connection, reads the whole map in one request and never opens a second socket.
- The gateway closes a connection idle for 60 s and expects the first frame within 10 s: a dropped
  connection is reopened once per request.
- Commands are refused (Modbus exception 1) unless "coil writes" is on in the gateway settings:
  reported as `WriteDisabled`.
- The gateway accepts one client address only if `mbAllowIp` is set.

## Tests

```sh
python -m unittest discover -s tests
python -m mypy          # strict
```

They run against an in-process fake gateway that implements the coil semantics.
