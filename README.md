# Fronius Wattpilot Integration for Home Assistant

<!-- ha-marketplace:exclude-start -->
<!-- BADGES:START -->

[![Marketplace and HACS](https://img.shields.io/badge/Marketplace%20%7C%20HACS-Default-orange.svg)](https://www.hacs.xyz/docs/marketplace/)
[![GitHub Last Commit](https://img.shields.io/github/last-commit/tinkerologie/ha-wattpilot)](https://github.com/tinkerologie/ha-wattpilot/commits/main)
[![GitHub Release](https://img.shields.io/github/v/release/tinkerologie/ha-wattpilot)](https://github.com/tinkerologie/ha-wattpilot/releases)
[![codecov](https://codecov.io/gh/tinkerologie/ha-wattpilot/graph/badge.svg)](https://codecov.io/gh/tinkerologie/ha-wattpilot)
[![License](https://img.shields.io/github/license/tinkerologie/ha-wattpilot)](./LICENSE)

<!-- BADGES:END -->
<!-- ha-marketplace:exclude-end -->

Custom Home Assistant integration for monitoring and controlling Fronius Wattpilot EV chargers using a reverse-engineered WebSocket API.

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=tinkerologie&repository=ha-wattpilot&category=integration)
<!-- ha-marketplace:exclude-end -->

## Features

- **Dashboard cards**: three Lovelace cards for charging status, charging mode and the next trip. They ship with the integration and need no extra install.
- **Control**: switch between Standard (Default), Eco and Next trip, start and stop charging, set the charging current and the PV thresholds.
- **Live monitoring**: charging power per phase, session and total energy, car state, plus PV, grid and PV battery readings that the charger receives from a Fronius inverter.
- **Local or cloud**: connect over your LAN (websocket) or through the Fronius cloud.
- **Push updates**: the charger pushes every change, so entities update immediately without polling.

### Supported devices

Fronius Wattpilot Home 11 J, Wattpilot Home 22 J and Wattpilot Flex. Entities that a firmware or model does not provide are not created.

## Requirements

- Home Assistant **2026.9** or newer.
- The charger's password from the Wattpilot app (Settings → WiFi → Show password) or the sticker on the charger.

<!-- ha-marketplace:exclude-start -->
## Installation

### HACS (recommended)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=tinkerologie&repository=ha-wattpilot&category=integration)

1. Open HACS and search for **Fronius Wattpilot** (or add `https://github.com/tinkerologie/ha-wattpilot` as a custom repository of type _Integration_).
2. Download it and restart Home Assistant.

### Manual

1. Download `wattpilot.zip` from the latest release on the [Releases](https://github.com/tinkerologie/ha-wattpilot/releases) page.
2. Create the folder `config/custom_components/wattpilot/` and extract the zip into it. `manifest.json` must end up directly in that folder (the zip has no `custom_components/wattpilot/` folder inside it).
3. Restart Home Assistant.

### Verify a download

Each release since the first one that ships `wattpilot.zip` carries the zip, a `SHA256SUMS` file and a signed build provenance attestation. HACS and the Marketplace install the same zip. The "Downloaded N times" figure they show is the download count of the latest release's zip, so it starts again with each release. To check that a zip you downloaded is the one the release workflow built, run this in the folder that holds both files (with the [GitHub CLI](https://cli.github.com/)):

```bash
sha256sum -c SHA256SUMS            # macOS: shasum -a 256 -c SHA256SUMS
gh attestation verify wattpilot.zip --repo tinkerologie/ha-wattpilot \
  --signer-workflow tinkerologie/ha-wattpilot/.github/workflows/release.yml
gh release verify-asset <tag> wattpilot.zip --repo tinkerologie/ha-wattpilot   # e.g. v2026.10.3
```

Releases from before the zip (2026.10.2 and older) have no `wattpilot.zip`. Choosing one of those in HACS or the Marketplace can fail to download; install a newer release instead.
<!-- ha-marketplace:exclude-end -->

## Configuration

<!-- ha-marketplace:exclude-start -->
[![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=wattpilot)
<!-- ha-marketplace:exclude-end -->

Chargers on your network are **discovered automatically** (zeroconf): Home Assistant shows a _Discovered_ card, and you only enter the charger password. If the charger later gets a new IP address, discovery updates the integration for you.

To add a charger manually, go to **Settings → Devices & services → Add integration → Fronius Wattpilot** and choose how to connect:

| Field                      | Local network                                | Fronius cloud               |
| -------------------------- | -------------------------------------------- | --------------------------- |
| Name                       | Display name of the charger                  | Display name of the charger |
| IP address / Serial number | The charger's IP address                     | The 8-digit serial number   |
| Password                   | The charger password                         | The charger password        |
| Connection timeout         | Seconds to wait for the charger (default 15) | Same                        |

Home Assistant connects once before saving, so a wrong address or password is reported straight away. Each charger can be added only once.

- **Change the address or password later**: open the integration, then **⋮ → Reconfigure**. Leave the password empty to keep the current one.
- **Password changed on the charger**: Home Assistant shows a _Reauthentication required_ notice; enter the new password there.

<!-- ha-marketplace:exclude-start -->
### Removal

Go to **Settings → Devices & services → Fronius Wattpilot**, open the **⋮** menu of the charger and select **Delete**. Then remove the integration from HACS if you no longer need it. Dashboard cards that used the charger show a "No Wattpilot charger found" notice until you remove them.
<!-- ha-marketplace:exclude-end -->

## Dashboard cards

The integration registers its cards automatically. In a dashboard, choose **Add card** and search for _Wattpilot_. Every card has a visual editor: pick the charger and the card finds its entities by itself.

| Card                              | Shows                                                                                                                                                                                                                                                                                                 |
| --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `custom:wattpilot-charger-card`   | Charging status, a live power ring with the km/h being added, session distance and energy, Start/Stop, solar/battery/grid power and a second page with the PV quick settings (PV surplus and battery thresholds). The ⓘ button shows current, voltage and power factor per phase and the cable limit. |
| `custom:wattpilot-mode-card`      | Standard, Eco and Next trip as large buttons, charging from the PV battery, the charging current and (optionally) the phase mode.                                                                                                                                                                     |
| `custom:wattpilot-next-trip-card` | Departure time, the energy needed for the trip and the _stay in Eco_ switch, with a one-tap way to switch to Next trip mode.                                                                                                                                                                          |
| `custom:wattpilot-schedule-card`  | Built-in charging timer schedules for weekdays (Mon–Fri), Saturday and Sunday, with inline mode selectors, time window pickers (Slot 1 and optional Slot 2) and a one-tap button to copy weekday settings to the weekend.                                                                             |

![Wattpilot dashboard cards](doc/dashboard_cards.png)

Example YAML:

```yaml
type: custom:wattpilot-charger-card
device_id: 1625eec2e3f83829c2d52999ecdd2036
consumption: 17.5 # kWh/100 km, used for distance and km/h
show_power_flow: true
show_pv_settings: true
show_force_start: false
confirm_force_start: true
```

All cards accept `title` and an optional `entities` map to override a detected entity, for example `entities: {charging_power: sensor.my_power}`. Distances follow the Home Assistant unit system (km or mi). The cards follow your theme, support light and dark mode, keyboard navigation and screen readers, and are translated to English and German.

Sections that depend on optional entities hide themselves. For example, _Charging from PV battery_ appears once you enable the **Discharge PV battery** entity (disabled by default, firmware 41.7+).

## Entities

| Platform      | Examples                                                                                                                                                                                                            |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Sensor        | Car state, charging power (per-phase attributes), session energy, total energy, charging reason, phases in use, PV power, grid power, PV battery power and state of charge, cable current limit, temperature, Wi-Fi, last message (diagnostic, disabled by default) |
| Binary sensor | Plug connected, charging, allow charging                                                                                                                                                                                                                       |
| Button        | Start charging, stop charging, force start, restart                                                                                                                                                                 |
| Number        | Max charging current, start charging at (PV surplus), PV battery threshold, next trip energy, phase switch timing                                                                                                   |
| Select        | Charging mode, phase switch mode, cable unlock, access control, charging schedule control modes (weekday, Saturday, Sunday)                                                                                          |
| Switch        | PV surplus charging, remain in Eco, discharge PV battery, boost and more                                                                                                                                            |
| Time          | Next trip departure time, charging schedule time windows (weekday, Saturday, Sunday)                                                                                                                                |
| Update        | Charger firmware                                                                                                                                                                                                    |

PV, grid and battery sensors only appear when the charger is linked to a Fronius inverter.

### How data is updated

The charger keeps a single WebSocket connection open to Home Assistant: on connect it sends a complete `fullStatus` snapshot, and after that it pushes `deltaStatus` updates containing only keys whose values changed. There is no polling interval.

Because `deltaStatus` only emits changed keys, an unchanged property such as **Allow Charging** (`alw`) will not be re-sent while active telemetry such as **Charging Power** (`nrg`) continues updating about once per second. If the connection drops (or you call `wattpilot.disconnect_charger`), every Wattpilot entity immediately transitions to `unavailable`. When the client reconnects automatically (or via `wattpilot.reconnect_charger`), all entities synchronize from the new session's `fullStatus` snapshot before becoming available again, so pre-disconnect values never flash.

For automations that need to verify data freshness before authorizing charging (for example, protecting a home battery from unintended discharge):

1. Check that `allow_charging` and `charging_power` are available (not `unavailable` or `unknown`).
2. Enable the opt-in diagnostic **Last Message** (`last_message`) timestamp sensor on the charger device page. It records the UTC timestamp of the latest WebSocket frame received from the charger and includes a `session_id` attribute that increments on each authenticated session.
3. Verify that `last_message` is available and within your freshness window (for example, 90 seconds). To avoid flooding the Home Assistant recorder with ~1 Hz updates, `last_message` throttles steady-state writes to at most once every 30 seconds while writing immediately on initial setup, immediately on reconnect (with the new `session_id`), and flipping to `unavailable` immediately on disconnect.

Because entity availability stays tied strictly to WebSocket session state (with no arbitrary silent-message timeout), quiet or cloud-connected chargers do not flap `unavailable`, while automations can enforce any custom freshness threshold using `last_message` and `session_id`.

## Actions

| Action                         | Fields                      | What it does                                                                                   |
| ------------------------------ | --------------------------- | ---------------------------------------------------------------------------------------------- |
| `wattpilot.set_next_trip`         | `device_id`, `trigger_time`                                                                  | Sets the next trip departure time.                                                             |
| `wattpilot.set_charging_schedule` | `device_id`, `schedule`, `control`, `start_time_1`, `end_time_1`, `start_time_2`, `end_time_2` | Sets a built-in charging timer schedule (`weekday`, `saturday`, `sunday`, `weekend`, or `all`) and its two time slots. |
| `wattpilot.set_goe_cloud`         | `device_id`, `cloud_api`                                                                     | Turns the go-e cloud API on or off. When turned on, the response contains the API key and URL. |
| `wattpilot.disconnect_charger`    | `device_id`                                                                                  | Closes the connection (entities become unavailable).                                           |
| `wattpilot.reconnect_charger`     | `device_id`                                                                                  | Reconnects a disconnected charger.                                                             |

Invalid input (for example an unknown device) raises a validation error in the UI, and errors from the charger connection raise an error with their message. The same applies to entities: if the charger refuses a switch, number, select, button or time change, does not acknowledge it in time, or the connection drops, Home Assistant shows an error with the charger's message instead of silently keeping the old value.

### Example: charge for the morning trip

```yaml
automation:
  - alias: Wattpilot next trip from calendar time
    triggers:
      - trigger: state
        entity_id: input_datetime.departure
    actions:
      - action: wattpilot.set_next_trip
        data:
          device_id: 1625eec2e3f83829c2d52999ecdd2036
          trigger_time: "{{ states('input_datetime.departure') }}"
```

### Use cases

- **Solar surplus charging**: select Eco, enable _PV surplus_, and set _Start charging at_ to the surplus that should start a charge. The charger card's PV page shows the current surplus next to the threshold.
- **Ready by departure**: select Next trip and set the departure time and energy in the next trip card; the charger plans the cheapest or greenest window.

## Known limitations

- The websocket API is reverse-engineered and can change with charger firmware updates.
- **Firmware 42.5 compatibility**: Fronius Wattpilot 11 kW chargers running firmware `42.5` are compatible with this integration. The `websocket_clients` (`wccw`) diagnostic sensor is only exposed by firmware `<=40.7` and is automatically omitted on `42.5` devices.
- **No on-demand read-only `fullStatus` refresh / concurrent WebSocket caveat**: The Wattpilot WebSocket protocol has no read-only command to re-request `fullStatus` on an open connection. Repeatedly opening a second concurrent WebSocket session just to poll `fullStatus` is not recommended on the Wattpilot's ESP32 hardware because of tight concurrent socket and memory limits, which can destabilize or drop the primary session. Use entity availability together with the `last_message` diagnostic sensor and `session_id` attribute instead.
- The weekly schedule and the vehicle state of charge from the Wattpilot app are not available through this API.
- PV, grid and battery values are the readings the inverter shares with the charger; they are not a replacement for the inverter integration.

## Troubleshooting

**Cannot connect (local)**: check the IP address, that Home Assistant can reach the charger, and the password from the Wattpilot app.

**Cannot connect (cloud)**: check the serial number and that the charger is online in the Wattpilot app.

**Entities unavailable**: check the logs, then use the `wattpilot.reconnect_charger` action or reload the integration.

**Entities drop to unavailable every few seconds**: a charger on both Ethernet and Wi-Fi announces two addresses. Version 2026.10.2 could switch between them and reload the integration each time. Update to the latest version, or turn off the interface you don't use in the Wattpilot app.

**Cards not in the card picker**: reload the browser with a cleared cache. The card bundle is served from `/wattpilot/wattpilot-cards.js`.

### Debug logging

```yaml
logger:
  default: info
  logs:
    custom_components.wattpilot: debug
    wattpilot_api: debug
    websockets: info
```

Debug logs contain the raw messages from the charger, including your Wi-Fi networks and charger settings. Remove anything private before you share a log.

When you report dropouts, include the debug log around a dropout and the diagnostics download (**Settings → Devices & services → Fronius Wattpilot → ⋮ → Download diagnostics**). The log shows each availability change once, with its reason (`unavailable because charger disconnected`, `… coordinator unavailable`), any address change from discovery (`moved from … to …`), and when the connection closes. The diagnostics show `coordinator.last_update_success` and the `websockets` version.

<!-- ha-marketplace:exclude-start -->
## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

Based on the excellent work by [@joscha82](https://github.com/joscha82) on the [wattpilot python module](https://github.com/joscha82/wattpilot).

Originally developed by [@mk-maddin](https://github.com/mk-maddin).

## Disclaimer

This integration is not officially associated with or endorsed by Fronius. Fronius trademarks belong to Fronius International GmbH. This integration is independently developed using a reverse-engineered API and may stop working at any time.

**Use at your own risk.** Neither the contributors nor maintainers are responsible for any damage caused by this integration.

## License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.

Copyright (c) 2023 @mk-maddin - Original Author
Copyright (c) 2024-2025 @ruaan-deysel - Current Maintainer

See [NOTICE](NOTICE) file for additional attribution information.
<!-- ha-marketplace:exclude-end -->
