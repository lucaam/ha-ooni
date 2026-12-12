# Contributing

Thanks for contributing to `ha-ooni`. Bugs and ideas go to the
[issues](https://github.com/lucaam/ha-ooni/issues); changes come as pull
requests. Contributions are licensed under the MIT License of the project.

## Development environment

Requirements: Python 3.14 (3.13 for the tests against the oldest supported
Home Assistant), git, and Node.js 22 or newer for commitlint (pre-commit
installs actionlint, shellcheck and zizmor by itself).

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
npm ci                                    # commitlint
pre-commit install --hook-type pre-commit --hook-type pre-push --hook-type commit-msg
```

The integration is `custom_components/ooni_connect/`:

| File | What |
| --- | --- |
| `coordinator.py` | The Bluetooth connection: started in the background (at setup, on an advertisement of the hub, at the 60 s update), with a backoff; the last packet, None while disconnected |
| `entity.py`, `sensor.py`, `binary_sensor.py` | The entities (temperatures, battery, connection, probes, eco mode): unavailable while disconnected, except the connection sensor |
| `config_flow.py`, `__init__.py` | Discovery, the user step, the connection check; setup and unload |
| `diagnostics.py` | The connection state and the last packet, raw and decoded |
| `ooni_connect_bluetooth/` | The protocol library, vendored (its repository was removed): GATT service, packet decoding, client |
| `translations/*.json` | Texts (`en.json` is the source; `de.json`, `it.json`): config flow and entity names |
| `brand/` | Icons shown by Home Assistant 2026.3+ (`python scripts/brand_icon.py`) |

## Tests

```bash
python -m pytest -q
```

The tests use no network and no hub (the Bluetooth stack is mocked: see the
`FakeHub` of `tests/conftest.py`, which sends packets and drops the
connection), and need 100% line and branch coverage. CI runs them twice:
against the latest Home Assistant (`requirements-test.txt`) and against the
oldest one `hacs.json` allows (`requirements-test-min.txt`, Python 3.13):

```bash
python3.13 -m venv .venv-min && .venv-min/bin/pip install -r requirements-test-min.txt
.venv-min/bin/python -m pytest -q
```

Every new feature or fix comes with its tests. `tests/test_metadata.py` keeps
the manifest, `hacs.json`, the translations (every language has every English
key), the brand images and the pinned versions consistent.

## Code style

- `ruff` with every rule (`.ruff.toml`, Python 3.12 syntax: the oldest one
  Home Assistant 2024.12 runs on) and `ruff format`. The ruff version is
  pinned in `requirements-lint.txt` and `.pre-commit-config.yaml`: update
  them together.
- Never change the unique id of an entity (`<address>_<key>`) or the keys of
  the entity descriptions: the entity ids of every installation depend on
  them.
- User texts go to `translations/en.json` and, translated, to the other
  languages (Home Assistant does not read `strings.json` for custom
  integrations).
- No new runtime requirement (`requirements` in `manifest.json` stays empty:
  bleak and bleak-retry-connector come with Home Assistant's Bluetooth
  integration).
- The hub accepts one connection: never open a second one (the config flow
  skips its connection check when the integration is already connected), and
  keep the reconnection backoff (ESPHome proxies have few connection slots).

```bash
pre-commit run --all-files
```

## Conventional Commits

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/)
(commitlint, `commitlint.config.mjs`). Pull requests are **squash-merged**:
the commit that lands on `main` is the **title of the pull request**, which
the `commitlint` check lints and which decides the automatic release:

- `feat: ...` → minor release
- `fix: ...`, `perf: ...`, `revert: ...`, `build(deps): ...` → patch
- breaking change: `feat!: ...` (the `!` in the title) → major. The
  description needs a paragraph starting with `BREAKING CHANGE: ` that says
  what users must do: it goes into the release notes.
- `refactor:`, `docs:`, `test:`, `chore:`, `ci:`, `style:` → no release (they
  ship with the next one)

The summary of the `commitlint` check says what the pull request releases;
`python scripts/release/version.py check-title "<title>"` does the same
locally. `scripts/commit-msg-fix.sh` (the `commit-msg` hook) shortens headers
over 120 characters and runs commitlint.

## CI

| Workflow | When | What |
| --- | --- | --- |
| `ci.yml` | pull requests; on `main` called by `release.yml`; every Monday | tests (latest and minimum Home Assistant), pre-commit, actionlint + zizmor, hassfest, HACS validation; on pull requests the release dry run (plan and zip, uploaded as the `release-dry-run` artifact to try the change in a Home Assistant) |
| `pr-title.yml` | pull requests | the title (job `commitlint`) and what merging releases |
| `release.yml` | push to `main`, manual run | the checks of `ci.yml`, then version, zip, tag and GitHub release ([RELEASE.md](RELEASE.md)) |

Actions are pinned by commit SHA and every job declares only the permissions
it uses. Renovate updates the dependencies every day and merges them once
the checks pass ([RELEASE.md](RELEASE.md#dependencies-renovate)).

## Release

Automatic: every merge to `main` with a releasable commit publishes the zip,
the tag and the GitHub release, with no manual step. Details in
[RELEASE.md](RELEASE.md).
