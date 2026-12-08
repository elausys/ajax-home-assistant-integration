# AJAX Alarm Gateway by Elausys

The **AJAX Alarm Gateway by Elausys** integration connects Home Assistant to an
[Elausys AJAX-MBTCP](https://elausys.com/en/products/ajax-modbus-tcp-interface-ajax-mbtcp) gateway. The gateway links an Ajax security system
to building automation: it follows the state of the Ajax hub (areas, detectors, power faults)
and passes arm, disarm and output commands to it. Home Assistant talks to the gateway over the
local network with Modbus-TCP; no cloud account is needed on the Home Assistant side.

## Supported devices

| Device | Status |
|---|---|
| Elausys AJAX-MBTCP gateway, firmware with the cloud connection (PG outputs and virtual inputs) | Works |
| Elausys AJAX-MBTCP gateway, firmware without the PG and virtual-input blocks (145 coils) | Works, without PG outputs and virtual inputs |
| Other Modbus-TCP devices | Not supported: the coil map is the AJAX-MBTCP's |

The gateway needs an Ajax hub set up as described in its [user manual](https://elausys.com/en/support/modbus-tcp-gateways-for-alarm-systems/ajax-mbtcp-user-manual). This page covers
the Home Assistant side only.

## Use cases

- Arm the alarm system when the last person leaves, and disarm it when the first one comes home.
- Switch to night mode from a bedtime scene, and back at wake-up time.
- Turn on the lights, record a camera clip and notify your phone when an intrusion or fire alarm
  is raised.
- Show the state of the alarm, the doors and windows, and the power faults on one dashboard next
  to the rest of the house.
- Switch an Ajax relay (a PG output) or run an Ajax action (a virtual input) from an automation.
- React to an Ajax camera's detections (person, pet, vehicle, motion, doorbell): send a snapshot,
  turn on a light.

## Prerequisites

1. The gateway is on the same network as Home Assistant and has a fixed IP address. A new gateway
   is at `192.168.1.51`: set your own on its **Network settings** page.
2. Open the gateway's web page and, in the Modbus section of the settings:
   - leave **allowed client address** empty, or enter Home Assistant's IP address;
   - turn **coil writes** on if you want to arm, disarm and switch outputs from Home Assistant.
     Writes are off on a new or reset gateway. Reading works without them.
3. **Close every other Modbus-TCP client** (a BMS, a PLC, a test tool). The gateway serves one
   client at a time, and Home Assistant keeps that connection open.

## Set up

The integration is installed from HACS (custom repository) or by copying
`custom_components/elausys_ajax` into your Home Assistant configuration folder.

Then, in Home Assistant, go to **Settings → Devices & services → Add integration** and choose
**AJAX Alarm Gateway by Elausys**. If a gateway announces itself, it appears under **Discovered** and you
only confirm the port and unit.

The setup asks for:

| Field | Meaning |
|---|---|
| Host | IP address or host name of the gateway. |
| Port | Modbus-TCP port of the gateway. The default is `502`. |
| Modbus unit ID | Unit the gateway answers to. The default is `1`. |

Home Assistant connects to the gateway before continuing; if it cannot, it shows
"Cannot reach the gateway". Then you choose what becomes entities:

| Step | Choice |
|---|---|
| Alarm panels | **One alarm panel for the whole system**, or **one panel per area, plus the whole system** (partitions). |
| Areas (partitions only) | The Ajax groups 1 to 4 that get their own panel and alarm sensors. |
| Zones | The detectors you want as sensors. The gateway cannot tell which zones exist. |
| Zone types | Motion, door, window, smoke or other, for each chosen zone. |
| Outputs, camera events and virtual inputs | The PG channels that become switches, the PG channels that follow a **camera event** (they become sensors), and the virtual inputs (only if the firmware has them). The gateway cannot tell which kind a PG channel is: pick the same ones as on its Devices page. |

## Configuration options

**Settings → Devices & services → AJAX Alarm Gateway by Elausys → Configure** repeats the choices above
(alarm panels, areas, zones, zone types, outputs and virtual inputs), with your previous choices
filled in. The integration reloads when you save. The polling interval is not an option.

**Reconfigure** changes the host, port or unit ID, for example after the gateway got a new
address.

## Supported functions

| Entity | Platform | What it does |
|---|---|---|
| *Gateway name* | Alarm control panel | The whole system: **arm away**, **arm night**, **disarm**. The state is the combined state of the chosen areas: triggered, pending (entry delay), arming (exit delay), the shared armed state, or "armed custom bypass" when the areas disagree. |
| *Area N* | Alarm control panel | Partitions only. One area: **arm away** and **disarm**. |
| Zone N | Binary sensor | A detector. On = alarm or fault. The device class follows the zone type you chose. |
| Fire, Intrusion, Panic | Binary sensor | Per area. On while that alarm is active. |
| Siren | Binary sensor | Per area. On while the siren sounds. Disabled by default. |
| Mains fault, Battery fault | Binary sensor | Diagnostic. On = fault of the Ajax hub's power. |
| PG output N | Switch | An Ajax device (relay, socket) assigned on the gateway's Devices page. |
| Camera event N | Binary sensor | A PG channel assigned to a camera event on the gateway (human, pet, vehicle, motion, doorbell). Motion device class; **on for the hold time** of the event (1 to 30 s, a setting of the gateway), then off. |
| Virtual input N | Button | Runs the action assigned on the gateway (panic, photo, ...). |

The gateway is one device. In partition mode every area is a device of its own, below the
gateway. Entities become **unavailable** while Home Assistant cannot read the gateway.

The integration adds no actions of its own, and no triggers or conditions: use the standard
alarm control panel, switch and button services.

## Data updates

The gateway cannot push over Modbus, so Home Assistant **polls** it: one read of the whole state
(at most 29 bytes) **every 3 seconds**, over one connection that stays open. After a command,
the state is read back half a second later instead of waiting for the next poll. The interval
is fixed: the gateway is a small embedded device, and a state read every 3 seconds already shows
an alarm within a few seconds. A command is applied through the Ajax hub, so arming can take a
few seconds more to show.

## Automation examples

Notify and turn on the lights on an intrusion alarm:

```yaml
automation:
  - alias: Intrusion alarm
    triggers:
      - trigger: state
        entity_id: alarm_control_panel.ajax_gateway_192_168_1_51
        to: triggered
    actions:
      - action: light.turn_on
        target:
          area_id: living_room
      - action: notify.mobile_app_phone
        data:
          title: Alarm
          message: "The alarm is triggered."
```

Arm the system when the last person leaves:

```yaml
automation:
  - alias: Arm when everyone left
    triggers:
      - trigger: state
        entity_id: zone.home
        to: "0"
    actions:
      - action: alarm_control_panel.alarm_arm_away
        target:
          entity_id: alarm_control_panel.ajax_gateway_192_168_1_51
```

Night mode at bedtime:

```yaml
automation:
  - alias: Night mode
    triggers:
      - trigger: time
        at: "23:00:00"
    actions:
      - action: alarm_control_panel.alarm_arm_night
        target:
          entity_id: alarm_control_panel.ajax_gateway_192_168_1_51
```

The entity IDs depend on the name you gave the gateway; check them under **Settings → Devices &
services → Entities**.

## Known limitations

- Four areas (Ajax groups 1 to 4) and 96 zones. Areas 5 to 8 are not supported.
- Night mode is a command for the whole system; the gateway has no night mode per area.
- Arming cannot be forced when a detector is open (the Ajax "ignore problems" flag is not
  available over Modbus).
- Area names from the Ajax app are not known to the gateway: areas are called "Area 1" to "Area 4".
  Rename them in Home Assistant.
- The gateway does not say which zones exist: you choose them.
- A gateway added by hand is identified by its address and port, because Modbus has no serial
  number. If its address changes, use **Reconfigure**. A discovered gateway is identified by its
  MAC address and follows its address by itself.
- Only one Modbus-TCP client can be connected to the gateway at a time.
- State is polled every 3 seconds; there is no push.

## Troubleshooting

### "Cannot reach the gateway" when adding it

**Symptom:** the setup form comes back with this error.
**Description:** the address, port or unit is wrong, a firewall blocks port 502, the gateway
accepts only another client address, or another Modbus client is already connected.
**Resolution:** check the address on the gateway's web page; make sure **allowed client
address** is empty or is Home Assistant's address; disconnect other Modbus clients (the gateway
serves only one); then try again.

### Arm, disarm or output commands fail

**Symptom:** pressing arm shows "The gateway refuses commands", and a repair
"The gateway refuses commands" appears under **Settings → System → Repairs**.
**Description:** coil writes are off on the gateway. They are off by default.
**Resolution:** open the gateway's web page, turn **coil writes** on in the Modbus section,
and save. The repair goes away after the next command that works.

### All entities are unavailable

**Symptom:** the entities show "Unavailable".
**Description:** Home Assistant cannot read the gateway: it is off, its address changed, or
another Modbus client took its only connection.
**Resolution:** check that the gateway is on and reachable; close other Modbus clients; if the
address changed, use **Reconfigure**. The entities come back by themselves at the next poll.

### The state does not change after arming

**Symptom:** the alarm panel stays disarmed for several seconds after arm away.
**Description:** the command goes through the Ajax hub, which answers after a few seconds. The
alarm panel shows the state the gateway reports.
**Resolution:** wait a few seconds. If it never changes, look at the gateway's own log (its web
page) for the hub's answer, for example a detector that is open.

### The gateway is not discovered

**Symptom:** nothing appears under **Discovered**.
**Description:** discovery uses the DHCP hostname `elausys-ajax-*`, and only works on the network
Home Assistant listens on.
**Resolution:** add the gateway by hand with its address.

## Removing the integration

1. Go to **Settings → Devices & services → AJAX Alarm Gateway by Elausys**, open the three-dot menu and
   choose **Delete**.
2. Nothing else needs to be undone on the gateway. If you restricted the gateway's allowed
   client address to Home Assistant, you can empty it again, and you can turn coil writes off.
