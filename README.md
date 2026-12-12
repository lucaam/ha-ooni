# Ooni Connect for Home Assistant

[![CI](https://github.com/lucaam/ha-ooni/actions/workflows/ci.yml/badge.svg)](https://github.com/lucaam/ha-ooni/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/lucaam/ha-ooni)](https://github.com/lucaam/ha-ooni/releases/latest)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz/docs/faq/custom_repositories/)

A Home Assistant integration for the **Ooni Connect Digital Temperature Hub**
(Bluetooth name `Ooni_DT_Hub`), the thermometer hub of Ooni pizza ovens. It
reads the oven temperatures, the food probes and the battery of the hub over
Bluetooth Low Energy, locally: no cloud, no Ooni account.

Tested with the hub of an Ooni Koda 2 Max.

## Requirements

- Home Assistant 2024.12 or newer.
- Bluetooth in Home Assistant: a local adapter or an
  [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html)
  in range of the oven, with a free **active connection** slot (the hub sends
  its readings over a connection, not in its advertisements).
- The hub accepts **one** Bluetooth connection at a time: while the Ooni app
  is connected to it, Home Assistant cannot be.

## Installation

### HACS

1. HACS → ⋮ → **Custom repositories**: add `https://github.com/lucaam/ha-ooni`
   with the category **Integration**.
2. Search for **Ooni Connect**, download it and restart Home Assistant.

HACS installs the zip of the latest [release](https://github.com/lucaam/ha-ooni/releases)
and shows its release notes with each update.

### Manual

Download `ooni-connect.zip` from the
[latest release](https://github.com/lucaam/ha-ooni/releases/latest), extract it
into `config/custom_components/ooni_connect/` and restart Home Assistant.

## Setup

1. Turn the hub on (and close the Ooni app on your phone).
2. Home Assistant discovers it: **Settings → Devices & services** shows
   *Ooni_DT_Hub discovered*; click **Add**. Otherwise **Add integration** →
   **Ooni Connect** lists the hubs in range.
3. The integration tries to connect once. If it cannot, it tells you why
   (the error and the signal strength) and lets you add the hub anyway: it
   keeps trying in the background.

The integration has no options: one entry per hub, identified by its
Bluetooth address.

## Entities

| Entity | Type | Unit | What |
| --- | --- | --- | --- |
| Ambient temperature A | sensor | °C | Oven temperature, ambient sensor A |
| Ambient temperature B | sensor | °C | Oven temperature, ambient sensor B |
| Probe 1 | sensor | °C | Food probe 1 |
| Probe 2 | sensor | °C | Food probe 2 |
| Battery | sensor | % | Battery of the hub |
| Bluetooth connection | binary sensor (connectivity) | | On while Home Assistant is connected to the hub |
| Probe 1 connected | binary sensor | | On while probe 1 is plugged in |
| Probe 2 connected | binary sensor | | On while probe 2 is plugged in |
| Eco mode | binary sensor | | The eco mode of the hub |

The names are translated (English, German, Italian) and prefixed with the
name of the device.

- The temperatures are the degrees the hub reports. A channel without a
  reading (a probe that is not plugged in) is **unknown**, not 65532 °C.
- **While the hub is disconnected** (turned off, out of range), every entity
  but *Bluetooth connection* is **unavailable**: no reading of a hub that is
  off is shown as current. *Bluetooth connection* stays available and is
  off. After a reconnection, the entities come back with the first reading.
- Readings are pushed by the hub over the connection. The integration
  connects as soon as the hub advertises (turned on, back in range), and
  also checks every 60 seconds. After a failed attempt it waits 60 seconds,
  5 minutes when a Bluetooth proxy has no free connection slot.
- The entities keep their entity ids across updates (their unique ids are
  the Bluetooth address and the key of the measurement).

## Troubleshooting

- **Not discovered / cannot connect**: close the Ooni app (it holds the only
  connection), wake the hub, move a Bluetooth proxy closer to the oven, or
  add one if your proxies have no free connection slot (each ESPHome proxy
  holds a few active connections at most).
- **Bluetooth connection is off**: the hub is off or out of range; the
  integration reconnects by itself.
- **Diagnostics** (**Settings → Devices & services → Ooni Connect → ⋮ →
  Download diagnostics**): the state of the connection and the last packet
  of the hub, raw and decoded. Attach them to an issue about wrong values.

Debug logs (**Settings → Devices & services → Ooni Connect → ⋮ → Enable debug
logging**), or in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.ooni_connect: debug
```

Report problems in the [issues](https://github.com/lucaam/ha-ooni/issues),
with the debug log.

## Development

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Every pull
request is tested (the latest and the oldest supported Home Assistant, 100%
coverage, hassfest, HACS validation), and every merge to `main` is released
automatically according to its Conventional Commit type: see
[RELEASE.md](RELEASE.md).

## Credits

Created by [RookieIVG](https://github.com/RookieIVG/ha-ooni); this fork is
maintained by [lucaam](https://github.com/lucaam). The Bluetooth protocol
library (`ooni_connect_bluetooth`) is vendored in the integration, its
repository having been removed.

Ooni is a trademark of its owner; this project is not affiliated with or
endorsed by Ooni. MIT License.
