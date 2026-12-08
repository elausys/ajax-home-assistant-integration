# Contributing and development

Notes for people working on the **AJAX Alarm Gateway by Elausys** integration. Users start with the
[README](README.md) and the [documentation](docs/elausys_ajax.md).

The integration follows the Home Assistant integration quality scale: a config flow, a thin component
on a `DataUpdateCoordinator`, and the protocol in a separate library (`pyelausys_ajax/`, published on
PyPI as `pyelausys-ajax`).

## Layout

| Path | |
|---|---|
| `custom_components/elausys_ajax/` | The integration. `coordinator.py` (the one Modbus connection and the 3 s poll), `entity.py` (base entity, devices), one module per platform, `config_flow.py` (setup, DHCP discovery, reconfigure, options), `quality_scale.yaml`. |
| `custom_components/elausys_ajax/brand/` | Brand images. |
| `pyelausys_ajax/` | The library: `Transport` interface, Modbus-TCP transport with the gateway's coil map, `Gateway`. Typed (`py.typed`), no dependency. |
| `tests/` | Integration tests against an in-process fake gateway over real TCP. |
| `docs/` | User documentation. |

## Quality scale

`custom_components/elausys_ajax/quality_scale.yaml` lists the 54 rules of the Home Assistant quality
scale and the status of each.

## Gateway behaviour the integration relies on

- **Modbus access** on the gateway's settings page: the allowed client address is empty or Home
  Assistant's. **Coil writes must be on** for arm / disarm / outputs; they are off on a new or reset
  unit. Without them the entities read normally and commands fail with a message and a repair issue
  saying so.
- The gateway serves **one Modbus-TCP client at a time**. The integration holds that one connection
  and reads the whole map (at most 225 coils) in a single request every 3 s, and half a second after
  a command.
- Discovery matches the DHCP hostname `elausys-ajax-*`. A gateway that does not announce it is added
  by hand, and is then identified by its address and port.
- Four areas, 96 zones, 32 PG channels and 16 virtual inputs (`pyelausys_ajax/modbus.py` holds the
  coil map).

## Development

```sh
python -m venv .venv
.venv/bin/pip install pytest-homeassistant-custom-component mypy pytest-cov -e ./pyelausys_ajax   # Windows: .venv/Scripts/pip
.venv/bin/python -m unittest discover -s pyelausys_ajax/tests                 # library
.venv/bin/python -m pytest tests --cov=custom_components.elausys_ajax         # integration
.venv/bin/python -m mypy                                                      # strict, integration
(cd pyelausys_ajax && ../.venv/bin/python -m mypy)                            # strict, library
```

The test plugin needs a recent Python (see its requirements); the CI workflow uses the same one.
Home Assistant is not supported on Windows: use Linux or the CI for the reference run.

`pyelausys_ajax/tests/run_fake_gateway.py` runs the fake gateway stand-alone, to try the
integration by hand.
