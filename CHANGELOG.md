# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

After 1.0.1, the release notes are the [GitHub releases](https://github.com/lucaam/ha-ooni/releases):
the release workflow writes them from the commits (see [RELEASE.md](RELEASE.md)).
This file keeps the history of the earlier versions.

## [1.0.1] - 2026-12-11

The fork of [RookieIVG/ha-ooni](https://github.com/RookieIVG/ha-ooni), still
with the version 1.0.1 in its manifest (tagged `v1.0.1`).

### Fixed

- The Bluetooth protocol library is vendored in the integration: its
  repository was removed, so Home Assistant could no longer install it.
- Temperatures near 0xFFFF (e.g. 65532), which the hub sends for a channel
  without a reading, are reported as unknown.
- Connection: the connection runs in the background without a fixed
  timeout, with at most 3 attempts per run, a 60 second wait between runs,
  and never two connections at once.
- Discovery matches the advertised name of the hub (`Ooni_DT_Hub`): the
  hub advertises no service UUID and the manufacturer id 0xFFFF.
- Bluetooth rediscovery no longer creates a second entry for a configured
  hub (also for entries created without a unique id).

### Added

- The config flow tries to connect once and, if it cannot, shows the error,
  the signal strength and the common causes, and lets you add the hub
  anyway.

## [1.0.0] - 2026-01-20

First release, by RookieIVG: the temperatures (ambient A/B, probes 1/2), the
battery, the connection, the probes and the eco mode of the hub, with
Bluetooth discovery.
