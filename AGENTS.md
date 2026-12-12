# Instructions for AI agents

Home Assistant custom integration (`custom_components/ooni_connect`) for the
Ooni Connect Digital Temperature Hub (Bluetooth Low Energy, local name
`Ooni_DT_Hub`), distributed through HACS. The protocol library is vendored in
`custom_components/ooni_connect/ooni_connect_bluetooth/`.

## Before changing anything

```bash
pip install -r requirements-dev.txt
python -m pytest -q              # 100% coverage required, no network, no hub
pre-commit run --all-files       # ruff (every rule), actionlint, zizmor, schemas
```

## Rules

- Supported Home Assistant: from `homeassistant` in `hacs.json` (2024.12) to
  the latest. CI tests both ends (`requirements-test.txt`,
  `requirements-test-min.txt`); check that an API exists in 2024.12 (and in
  the bleak / habluetooth versions it pins) before using it.
  `async_setup_entry` / `async_unload_entry` return booleans.
- Never change the unique ids of the entities (`f"{address}_{key}"`), the
  keys of the entity descriptions (`battery`, `ambient_a`, `ambient_b`,
  `probe_p1`, `probe_p2`, `status_connected`, `probe_p1_connected`,
  `probe_p2_connected`, `eco_mode`), the domain or the keys of the config
  entry data: the entity ids and automations of existing installations
  depend on them.
- The hub accepts a single Bluetooth connection and ESPHome proxies have few
  connection slots: keep one connection per hub, the background connection
  (setup never waits for the hub) and the reconnection backoff.
- The temperatures are raw values: a value near 0xFFFF means "no reading".
  Do not reinterpret the flag bits (unit, probes) without packets captured
  from a real hub.
- No version is committed: `manifest.json` keeps `0.0.0`; the release
  workflow writes the tag's version into the zip.
- Commit messages and pull request titles follow Conventional Commits; pull
  requests are squash-merged and their title decides the automatic release
  (`feat` minor, `fix`/`perf`/`revert` patch, `chore`/`docs`/`ci`/... none).
  See `RELEASE.md` and `CONTRIBUTING.md`.
- Every merge to `main` is released and installed by HACS: do not push,
  merge, tag or start a release without the explicit confirmation of the
  user.
