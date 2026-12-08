# AJAX Alarm Gateway by Elausys

> Home Assistant integration for Ajax alarm systems through the Elausys **AJAX-MBTCP** gateway.

[![Marketplace](https://img.shields.io/badge/HA%20Marketplace-integration-41BDF5.svg)](https://www.home-assistant.io/integrations/marketplace/)
![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.10%2B-41BDF5.svg)
![License](https://img.shields.io/badge/license-MIT-blue.svg)
[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=elausys&repository=ajax-home-assistant-integration&category=integration)

🔐 Alarm control · 🏠 Areas · 🚪 Zones · 🔌 PG outputs · 📹 Camera events · 🔘 Virtual inputs · ⚡ Power faults · 🩺 Diagnostics

The **AJAX Alarm Gateway by Elausys** integration brings your Ajax security system into Home Assistant:
arm, disarm and night mode, every area, the detectors, the hub's power faults, the relays and
sockets (PG outputs) and the virtual inputs. Home Assistant talks to the gateway **over your LAN**
(Modbus-TCP), with no Home Assistant account in any cloud; the gateway itself uses the Ajax secured
cloud connection to reach your Ajax hub for commands.

It talks to the [**Elausys AJAX-MBTCP**](https://elausys.com/en/products/ajax-modbus-tcp-interface-ajax-mbtcp),
a DIN-rail gateway that connects an Ethernet Ajax hub (Superior, Fibra or Baseline lines) to
Modbus-TCP. Home Assistant reads the gateway over Modbus-TCP and sends it the commands.

> [!IMPORTANT]
> This integration can **arm and disarm** your alarm system. Protect your Home Assistant accounts
> accordingly, and do not expose Home Assistant to the internet without authentication.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Reconfiguration and options](#reconfiguration-and-options)
- [Entities](#entities)
- [Known limitations](#known-limitations)
- [Troubleshooting](#troubleshooting)
- [Documentation and support](#documentation-and-support)

## Features

- **Alarm control panel** for the whole system (arm away, arm night, disarm), or one panel per Ajax
  group (area) plus the whole system.
- **Zones** as binary sensors (motion, door, window, smoke or other), up to 96.
- **Alarm sensors** per area: fire, intrusion, panic, siren.
- **Hub health**: mains (AC) fault and backup battery fault.
- **PG outputs** (up to 32, relays and sockets) as switches, **camera events** (human, pet, vehicle,
  motion, doorbell, on a PG channel) as motion sensors, and **virtual inputs** (up to 16, panic,
  photo request...) as buttons.
- **Set-up from the UI**: the config flow checks the connection, and you pick the areas, zones and
  outputs you want. Changeable later without removing the integration.
- **Languages**: English, German, Dutch and French.
- **Fast**: the whole state is read in one Modbus request every 3 seconds, and again half a second
  after each command.
- Repair issue when the gateway refuses commands because its coil writes are off, and diagnostics
  download for support.

## Requirements

| What | Needed |
|---|---|
| Gateway | Elausys [AJAX-MBTCP](https://elausys.com/en/products/ajax-modbus-tcp-interface-ajax-mbtcp), on the same network as Home Assistant |
| Ajax hub | Ethernet hub linked to the gateway, as described in the gateway's [user manual](https://elausys.com/en/support/modbus-tcp-gateways-for-alarm-systems/ajax-mbtcp-user-manual) |
| Commands | The gateway's **Cloud connection** (arm, disarm, PG outputs and virtual inputs need it; status works with a local SIA link) |
| Home Assistant | 2026.10 or newer |

## Installation

### Marketplace (Home Assistant 2026.11 or newer)

1. Open **Settings → Marketplace** (administrators only). The first time, read the warning and
   select **I understand the risks and agree**: the Marketplace lists projects made by the
   community, which the Home Assistant project does not test or support.
2. Search for **AJAX Alarm Gateway by Elausys**, open it and select **Install**, then **Install**
   again in the dialog.
3. Home Assistant opens the set-up of the integration straight away (see the
   [Quick start](#quick-start)). If it cannot load without a restart, a repair under
   **Settings → System → Repairs** says so and restarts Home Assistant for you.

If the integration is not in the list yet, add it from its link: **Settings → Marketplace → Add
from link**, enter `elausys/ajax-home-assistant-integration` and select **Add**. The Marketplace asks you to
connect a GitHub account once (a code you enter on GitHub; no password goes into Home Assistant).

### HACS (Home Assistant before 2026.11)

Older versions use HACS: in HACS open the menu → **Custom repositories**, add this repository with
the type **Integration** (`elausys/ajax-home-assistant-integration`), search for **AJAX Alarm Gateway by Elausys**, install it and restart
Home Assistant.

### Manual

Copy `custom_components/elausys_ajax` into the `custom_components` folder of your Home Assistant
configuration, and restart Home Assistant.

## Quick start

Five minutes, in three steps: the gateway, the Ajax app, Home Assistant. The gateway's
[user manual](https://elausys.com/en/support/modbus-tcp-gateways-for-alarm-systems/ajax-mbtcp-user-manual)
has the details and the pictures.

### 1. Prepare the gateway

1. Power it with 12–30 V DC on the screw terminal and plug it into your network. The **Network**
   LED lights when the link is up.
2. A new gateway is at **`192.168.1.51`** (do not use DHCP). Open `https://192.168.1.51` and accept
   its own certificate. If your computer is on another network, give it a temporary
   `192.168.1.x` address.
3. Set the **web password** (at least 8 characters, within 10 minutes of the gateway's start-up),
   then on the **Network settings** page set a **fixed IP address** for your network.
4. On the same page, in the Modbus TCP section:
   - **Allowed client address**: leave it empty, or enter Home Assistant's IP address;
   - **Accept commands (coil writes)**: switch **on** to arm, disarm and switch outputs from Home
     Assistant. It is off on a new or reset gateway, and then Home Assistant can only read.
5. On the **Ajax configuration** page, enter the **Hub ID** (8 characters, at the bottom of *Hub
   status* in the Ajax app), set **Partition mode** the same as in the Ajax app, and press **Save
   changes**.

### 2. Link the gateway to the Ajax hub

In the Ajax app: **Space settings → Security companies → Invite by email**, and enter
`info@elausys.be`. The invitation is accepted automatically within a few minutes. On the gateway's
**Ajax configuration** page, **Cloud API** then shows *Connected*.

### 3. Add it to Home Assistant

1. **Settings → Devices & services → Add integration**, and choose **AJAX Alarm Gateway by Elausys**.
2. Enter the gateway's **Host** (IP address), the **Port** (`502`) and the **Modbus unit ID** (`1`).
   Home Assistant connects to check it.
3. Choose what becomes entities:

   | Step | Choice |
   |---|---|
   | Alarm panels | One panel for the whole system, or one per area plus the whole system |
   | Areas | The Ajax groups 1 to 4 that get their own panel (partitions only) |
   | Zones | The detectors you want as sensors, then their type |
   | PG channels and virtual inputs | The PG channels that are switches, the ones assigned to a **camera event**, and the virtual inputs to expose |

The gateway cannot tell which zones exist, so you pick the ones you have. A zone is *on* while it
is in alarm or fault (and only while armed, in night mode, or for always-active detectors).

> [!NOTE]
> The gateway serves **one Modbus-TCP client at a time**, and Home Assistant keeps that connection
> open. Close any other Modbus client (a BMS, a PLC, a test tool) first.

## Reconfiguration and options

- **Settings → Devices & services → AJAX Alarm Gateway by Elausys → Configure** repeats the choices
  (panels, areas, zones, types, outputs). The integration reloads when you save.
- **Reconfigure** changes the host, port or unit ID, for example after the gateway got a new
  address.

## Entities

| Entity | Platform | What it does |
|---|---|---|
| System (and **Area N**) | Alarm control panel | Arm away, arm night (whole system), disarm. States: disarmed, armed away, armed night, arming, pending, triggered. |
| Zone N | Binary sensor | A detector. On = alarm or fault. |
| Fire, Intrusion, Panic | Binary sensor | Per area, on while the alarm is active. |
| Siren | Binary sensor | Per area. Disabled by default. |
| Mains fault, Battery fault | Binary sensor (diagnostic) | The Ajax hub's power. Battery fault is the **hub's backup battery**: it also gives the device a battery column in Home Assistant's device list. |
| PG output N | Switch | A relay or socket assigned on the gateway's Devices page. |
| Camera event N | Binary sensor (motion) | A PG channel assigned to an Ajax camera event (human, pet, vehicle, motion, doorbell). On for the event's hold time (1 to 30 s, set on the gateway). |
| Virtual input N | Button | Runs the action assigned on the gateway. |

## Known limitations

- The gateway cannot push over Modbus: Home Assistant **polls it every 3 seconds**. An alarm shows
  within a few seconds. A command goes through the Ajax hub, so arming can take a few seconds more
  to show.
- One Modbus client at a time (see the note above).
- Camera events are short pulses (1 to 30 s, the hold time set on the gateway), so use them as an
  automation trigger, not as a state to display. The gateway does not say which PG channels are
  camera events: pick the same ones as on its Devices page.
- Arm, disarm, PG outputs and virtual inputs need the gateway's **Cloud connection**. With a local
  SIA link only the status is available.
- Up to 4 areas, 96 zones, 32 PG outputs and 16 virtual inputs.

## Troubleshooting

| Symptom | What to check |
|---|---|
| "Cannot reach the gateway" when adding it | IP address and port; the gateway's **Allowed client address**; no other Modbus-TCP client connected. |
| Entities **unavailable** | The gateway is off or unreachable, or another client took the single Modbus connection. They recover on their own when it returns. |
| Arm / disarm does nothing, and a repair issue appears | **Accept commands (coil writes)** is off on the gateway's **Network settings** page. |
| Commands are refused or never applied | **Cloud API** must show *Connected* on the gateway's **Ajax configuration** page, and the invitation to `info@elausys.be` must be accepted in the Ajax app. |
| Wrong areas | **Partition mode** and the number of groups on the gateway's **Ajax configuration** page must match the Ajax app. |

Download the diagnostics from the device page (**⋮ → Download diagnostics**) when you ask for help;
the address is redacted.

## Documentation and support

- [Full integration documentation](docs/elausys_ajax.md): set-up, options, data updates, examples.
- [AJAX-MBTCP product page](https://elausys.com/en/products/ajax-modbus-tcp-interface-ajax-mbtcp) and
  [user manual](https://elausys.com/en/support/modbus-tcp-gateways-for-alarm-systems/ajax-mbtcp-user-manual).
- [Contributing and development](CONTRIBUTING.md).
- Support: [elausys.com](https://elausys.com), or open an [issue](https://github.com/elausys/ajax-home-assistant-integration/issues).

## Disclaimer

This is an unofficial integration by Elausys. *Ajax* and *Ajax Systems* are trademarks of Ajax Systems; this
project is not affiliated with or endorsed by Ajax Systems.

## License

MIT, see [LICENSE](LICENSE).
