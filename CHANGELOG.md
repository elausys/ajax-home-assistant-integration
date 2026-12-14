# Changelog

## Unreleased

- Diagnostics download: the gateway's address is also removed from the entry title, unique ID and
  discovery keys.

## 1.0.1

- Brand folder: images only, as Home Assistant requires.
- `pyelausys-ajax` 1.0.1: documentation only, no change of behaviour.

## 1.0.0

First public release.

- Alarm control panels (whole system, or one per area), zones, area alarms, hub power faults.
- PG outputs as switches, camera events as motion sensors, virtual inputs as buttons.
- Config flow with connection check, DHCP discovery, reconfigure and options.
- `pyelausys-ajax` 1.0.0: the Modbus connection never waits for a gateway that is restarting.
