# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **Home Assistant 2027.1.x+ readiness** ([#301](https://github.com/tinkerologie/ha-wattpilot/issues/301), [#297](https://github.com/tinkerologie/ha-wattpilot/issues/297)):
  - Deduplicated repeated config flow strings in `strings.json` using `[%key:component::wattpilot::config::step::...%]` references to satisfy Home Assistant 2027.1 Hassfest translation checks while preserving resolved strings in `translations/en.json` and `translations/de.json`.
  - Added `"connectivity": ["cloud", "network"]` to `manifest.json` and updated `hacs.json` minimums to Home Assistant `2026.12.0` and HACS `2.0.5`.
  - Converted `SUPPORTED_PLATFORMS` to `homeassistant.const.Platform` enum values and standardized `StaticPathConfig` import to `homeassistant.components.http`.
  - Added `remove_extra_js_url` cleanup on unload when the last config entry is unloaded (and re-registration on subsequent setup).
  - Added the pinned Hassfest validation job to `.github/workflows/validate.yml` and updated its `quality-scale` Python version to `3.14.2`.

## [2026.12.2] - 2026-12-13

### Added

- **Charging permission binary sensor (`allow_charging`)**: Exposed the charger's charging permission property (`alw`) as a primary, enabled-by-default `binary_sensor` entity so automations can directly observe whether the Wattpilot permits the vehicle to draw power ([#276](https://github.com/tinkerologie/ha-wattpilot/issues/276)).
- **Session liveness diagnostic sensor (`last_message`) and freshness documentation**: Added an opt-in, disabled-by-default diagnostic `TIMESTAMP` sensor (`last_message`) backed by `charger.last_message_at` with `session_id` in its extra state attributes. Steady-state writes are throttled to at most once every 30 seconds (`LAST_MESSAGE_WRITE_INTERVAL`) with a trailing-edge flush and support for non-property WebSocket frames (`on_message`), while initial setup and session reconnects write immediately and disconnects immediately transition the entity to `unavailable`. Documented the push/delta session-liveness freshness model, Fronius Wattpilot 11 kW firmware `42.5` compatibility, and concurrent WebSocket caveats in `README.md` ([#278](https://github.com/tinkerologie/ha-wattpilot/issues/278)).

### Changed

- Updated `wattpilot-api` requirement to `>=1.7.0` (adds disconnect state invalidation, `on_connection_change` lifecycle callbacks, `session_id`, and `last_message_at`) ([#277](https://github.com/tinkerologie/ha-wattpilot/issues/277)).

### Fixed

- **Immediate `unavailable` on disconnect and stale-free reconnect**: subscribe `WattpilotCoordinator` to `charger.on_connection_change` (cleaned up on unload) so unexpected WebSocket drops and `wattpilot.disconnect_charger` immediately invalidate coordinator data and mark every Wattpilot entity `unavailable`. On reconnect (`on_connection_change(True)` or `wattpilot.reconnect_charger`), stateful entities reset their unchanged-value write throttle and synchronize from the fresh session snapshot before writing Home Assistant state, preventing pre-disconnect values from briefly flashing ([#277](https://github.com/tinkerologie/ha-wattpilot/issues/277)).

## [2026.12.1] - 2026-12-13

### Changed

- **Fewer recorder rows for unchanged values**: entities write a state whose value did not change at most once per minute (`ATTR_ONLY_WRITE_INTERVAL`, 60 s). The charger pushes Charging Power (`nrg`) about once per second, also at 0 W, because the per-phase voltages in its attributes change; every write created a recorder states row, about 86,000 rows per day for this one sensor (measured: 617,065 rows in 7 days, of which 38,654 were value changes; the charging station temperature added 132,195 rows for 35,318 changes). Value changes are still written immediately; attributes of an unchanged value can lag up to a minute. Ported from mk-maddin/wattpilot-HA c7445ec, adapted because sensor validation already stores the new value in `_attr_native_value`, so the throttle compares against the last written value.

## [2026.12.0] - 2026-12-06

### Fixed

- Minify multiline whitespace inside `css`, `html`, and `svg` template literals during the frontend production build so `wattpilot-cards.js` is emitted as a compact minified bundle (reducing bundle size and resolving CodeQL alert #9 on bundled `lit-html`) ([#248](https://github.com/tinkerologie/ha-wattpilot/issues/248)).

## [2026.11.2] - 2026-11-27

### Changed

- Updated `wattpilot-api` requirement to `>=1.6.1` (adds `pdt` property definition with `jsonType: integer`).

## [2026.11.1] - 2026-11-27

### Added

- **Built-in Charging Timer Schedules (`sch_week`, `sch_satur`, `sch_sund`)**:
  - Added 3 `select` entities (`schedule_weekday_control`, `schedule_saturday_control`, `schedule_sunday_control`) to view and modify the Wattpilot Charging Timer control mode (`Disabled`, `Allow Charging`, `Block Charging`, `Allow Charging + PV Surplus`, `Block Charging + PV Surplus`) with formatted `range_1` and `range_2` state attributes.
  - Added 12 `time` entities (`schedule_weekday_start_1`, `schedule_weekday_end_1`, `schedule_weekday_start_2`, `schedule_weekday_end_2`, `schedule_saturday_start_1`, `schedule_saturday_end_1`, `schedule_saturday_start_2`, `schedule_saturday_end_2`, `schedule_sunday_start_1`, `schedule_sunday_end_1`, `schedule_sunday_start_2`, `schedule_sunday_end_2`) to view and modify both time windows for weekdays, Saturday, and Sunday directly from Home Assistant (Slot 2 entities are disabled by default to keep the Device page uncluttered).
  - Added `wattpilot.set_charging_schedule` service to update control mode and/or time windows for `weekday`, `saturday`, `sunday`, `weekend`, or `all` in a single service call.
  - Added `custom:wattpilot-schedule-card` dashboard card to view and edit weekday, Saturday, and Sunday charging schedules and copy weekday settings to the weekend.

### Changed

- Explicit `NumberMode.BOX` and `NumberMode.SLIDER` input modes on `number` entities so wide-range values (`start_charging_at`, `next_trip_charging`, `max_price`, `three_phase_power_level`, `phase_switch_delay`, `phase_switch_interval`) render as clean numeric boxes on the Device page instead of 0–999999 sliders, while percentage/minute thresholds (`pv_battery_threshold`, `boost_discharges_until`, `pv_battery_discharges_until`, `ohmpilot_threshold`, `min_charging_time`) render as sliders.

### Fixed

- Unscaled integer `number` entities (`set_type="int"`) now send `int` values to the charger instead of `float`, fixing `value must be uint8_t` rejections when setting `pv_battery_discharges_until` (`pdt`) ([#224](https://github.com/tinkerologie/ha-wattpilot/issues/224)).

## [2026.11.0] - 2026-11-10

### Changed

- Development and CI now use Home Assistant's official `pytest-homeassistant` plugin. HA Next uses a matching harness on each channel and reports when only the import and Hassfest checks ran ([#200](https://github.com/tinkerologie/ha-wattpilot/issues/200)).
- Verify Wattpilot's device info on Home Assistant 2026.11 without relying on legacy dictionary access ([#198](https://github.com/tinkerologie/ha-wattpilot/issues/198)).

## [2026.10.3] - 2026-10-30

### Added

- **Release zip** ([#189](https://github.com/tinkerologie/ha-wattpilot/issues/189)): each release ships `wattpilot.zip`, a `SHA256SUMS` file and a signed build provenance attestation. `hacs.json` sets `zip_release` and `filename`, so HACS and the Marketplace install the zip and show how often the latest release was downloaded. The zip is built reproducibly by `scripts/build_release_zip.py` from the files Git tracks under `custom_components/wattpilot/` (at the zip root), and the build fails when a required file, the card bundle `frontend.py` serves, or a frontend import is missing, or when `manifest.json` does not match the release tag. The README explains manual installation from the zip and how to verify it.

### Fixed

- **Entities no longer drop to unavailable every ~20 seconds** ([#188](https://github.com/tinkerologie/ha-wattpilot/issues/188)). A charger on both Ethernet and Wi-Fi announces both addresses over zeroconf, in varying order. Since 2026.10.2, each announcement could switch the stored address, and each switch reloaded the integration, so every entity went unavailable for about 2 seconds and `car_connected` automations fired again. Discovery now keeps the configured address while the charger still announces it, changes it only when the charger has moved, and ignores link-local (169.254.x.x) addresses.
- **Less work on every property push** ([#187](https://github.com/tinkerologie/ha-wattpilot/issues/187)), following the "Updating state for …plug_connected took 0.530 seconds" warning. Every pushed property notified every entity, and each property-backed entity rewrote its unchanged state. They now write only when their availability changes; their values still arrive through their own push. One availability check now copies the charger's property dictionary twice instead of five times.
- Entities keep running when their entity ID is changed on Home Assistant 2026.11 and later. The base entity and the button override `async_added_to_hass` without defining `async_entity_id_changed`, so Home Assistant removed and re-added every Wattpilot entity on a rename instead of changing it in place, a fallback Home Assistant 2027.11 drops. The base entity and the button now define the hook ([#190](https://github.com/tinkerologie/ha-wattpilot/issues/190)).

### Changed

- The manifest no longer lists `packaging`. Home Assistant already depends on it, and Home Assistant 2026.11's Hassfest rejects a custom integration that lists one of Home Assistant's own dependencies ([#190](https://github.com/tinkerologie/ha-wattpilot/issues/190)).
- Availability is logged once per change, with its reason, instead of on every state write.
- Diagnostics include the coordinator state (`last_update_success`, consecutive failures) and the `websockets` version. The README lists what to collect for dropout reports.
- Tests fail on deprecated use by the integration: `DeprecationWarning` and `PendingDeprecationWarning` raised from its modules are errors, and Home Assistant deprecation reports that name `wattpilot` (all three log formats) fail the test that logged them. `scripts/import_smoke.py` imports every module in a clean interpreter. A weekly, non-blocking **HA Next** workflow runs the import check, the tests (when a matching test harness exists) and Hassfest against the newest Home Assistant on PyPI (beta included) and against Core `dev`, keeping one `ha-next` and `bug` issue per channel. A weekly developer blog watch opens an `ha-dev-blog` and `enhancement` issue for each post that names code the integration uses. `scripts/hassfest` runs Hassfest from a Home Assistant Core checkout, including Home Assistant 2026.11's packaged validator ([#190](https://github.com/tinkerologie/ha-wattpilot/issues/190)).
- **Release workflow**: a build job builds and attests the zip, then a publish job checks the checksum and attestation, creates a draft release with `wattpilot.zip`, `SHA256SUMS` and `CHANGELOG.md`, publishes it and verifies the immutable release. Release notes still come from the version's `CHANGELOG.md` section. Pull request CI builds the zip twice and checks that the bytes match.

### Security

- Development and test environments now use Pillow 13.0.0 (via a uv override), fixing the 33 Pillow security advisories reported by Dependabot against `uv.lock` ([#183](https://github.com/tinkerologie/ha-wattpilot/issues/183)). Pillow comes in only through the `homeassistant` dev dependency, which still pins 12.3.0; the integration itself does not use or ship Pillow.

## [2026.10.2] - 2026-10-27

### Added

- **Dashboard cards** ([#176](https://github.com/tinkerologie/ha-wattpilot/issues/176)): three Lit cards written in TypeScript 7 ship with the integration and register themselves (no manual resource step): `wattpilot-charger-card` (status, live power ring, session distance and energy, start/stop, solar/battery/grid flow, PV quick settings page, per-phase information), `wattpilot-mode-card` (Standard/Eco/Next trip, charging from the PV battery, charging speed, phase mode) and `wattpilot-next-trip-card` (departure time, trip energy, stay in Eco). Each card has a visual editor (`getConfigForm`), Sections-view sizing, a card-picker suggestion, English and German text, and theme, dark-mode, RTL, keyboard and screen-reader support.
- **PV sensors**: PV power, grid power, PV battery power, PV battery state of charge and cable current limit, created when the charger reports them.
- **Reconfigure and reauthentication flows**: change the address or password from the integration menu; a rejected password now opens a reauthentication prompt instead of retrying forever.
- **`set_goe_cloud` response**: the action returns the cloud API key and URL when enabling.
- Brand icons are included in `brand/` for Home Assistant 2026.3+ and HACS.
- **Zeroconf discovery**: chargers on the network are discovered (`_http._tcp`, `devicefamily=wattpilot`) and set up with just the password; a known charger's IP address is updated when it changes.
- **Integration Quality Scale: Platinum** (`quality_scale.yaml`), with `mypy --strict` enforced in CI.

### Changed

- **Minimum Home Assistant version is now 2026.9.**
- Requires `wattpilot-api>=1.6.0`, which waits for the charger to acknowledge each write.
- Setup tests the connection before creating an entry, uses the charger serial as unique ID, and starts with a local/cloud menu. Existing entries keep working unchanged.
- The options flow is replaced by **Reconfigure** (Home Assistant 2026.12 rejects update listeners combined with reload helpers).
- Actions are registered once in `async_setup`, validate their input, and raise translated errors instead of only logging failures.
- Schemas use `probatio`, the validation library of Home Assistant 2026.9+.
- The configured connection timeout is passed to the charger client.
- CI runs the tests, strict mypy and the frontend checks, and uploads Python and frontend coverage to Codecov.
- Scheduled workflows and Dependabot run on Australia/Brisbane time; the Validate workflow (HACS, version, quality scale) is enabled again.

### Fixed

- **Blocking call on the event loop** ([#173](https://github.com/tinkerologie/ha-wattpilot/issues/173)): `wattpilot-api` loaded its API definition (`wattpilot.yaml`) on the first property write, which Home Assistant reported as blocking `import_module`, `open` and `read_text` calls. The definition is now loaded in the executor before connecting.
- Removed the use of `DeviceEntry.config_entries`, which logs deprecation warnings from Home Assistant 2026.10.
- Service calls for a charger that is not loaded no longer fail silently.
- Switch, number, select, button and time changes that the charger refuses, does not acknowledge, or cannot receive now raise a translated error with the charger's message instead of being logged and ignored ([tinkerologie/wattpilot-api#38](https://github.com/tinkerologie/wattpilot-api/issues/38)).

### Removed

- The options flow (use **Reconfigure**).

## [2026.10.1] - 2026-10-19

### Changed

- Updated dependency to `wattpilot-api>=1.5.1`.

- Pull requests get path labels and at most one type label, `bug` or `enhancement`, from the shared tinkerologie PR labeler. Dependabot pull requests whose largest update is a patch or minor version merge automatically once the checks and commit statuses on their head commit have finished without a failure (a Codecov check that is still pending is not waited for; a Codecov failure blocks); majors, and pull requests with open review threads, stay for review.
- Dependabot updates `uv.lock` (the `uv` ecosystem instead of `pip`), so version and security updates reach the lock file; `uv.lock` is refreshed to match `pyproject.toml`.
- Release workflows hardened (least-privilege job permissions, no expressions in shell scripts, no persisted checkout credentials, no dependency caches); scheduled workflows run on Australia/Brisbane time. LICENSE now contains the complete Apache License 2.0 text.
- Workflow layout tidied after the release hardening (no behaviour change): `permissions:` blocks moved back to the top of their workflow or job in `release.yml`; blank-line layout restored in `ci.yml`, `validate.yml`.
- Repository standardised to the tinkerologie layout (STANDARDS.md in tinkerologie/.github): workflows renamed to the standard set (CI, Validate, Release, PR Governance, ...), every action pinned to a commit SHA, shared Dependabot, `.editorconfig`, `.gitattributes` and `CODEOWNERS` files, and organization-wide labels and community files.
- Lint now fails the build on ruff violations; fixed the two existing ones (`import datetime as dt`).
- Tinkerologie-Bot's comment is now a readable "Pull request checklist": each problem is a numbered heading with plain-English guidance and its items listed underneath, and report updates for a pull request are serialised so an older run can never overwrite a newer one.
- Contribution governance: issues without a `bug` or `enhancement` label are labeled automatically when their type can be determined (issues labeled `question`, `duplicate`, `invalid`, `wontfix`, or `no-type` are skipped), so CodeRabbit can plan them. Pull requests that conflict with the default branch are labeled, and their authors are notified in a comment. Stale issues and pull requests are labeled after 14 days without activity and closed 30 days later. PR governance now re-validates a human-authored, non-draft PR when a bot such as CodeRabbit edits its description, instead of skipping the check and reporting a pass, only maintainers with write access may use `None` instead of linking an issue, and a link to an issue that does not exist now fails the check.
- Tinkerologie-Bot now posts one comment on pull requests that fail PR governance, listing every problem to fix, and updates it once they are fixed. PR governance runs from the default branch's workflow (`pull_request_target`), so a pull request cannot change its own check.

### Fixed

- **Handshake Connection Drop Resilience**: Updated `wattpilot-api` to `>=1.5.1`, resolving transport drops during initial authentication handshake being misclassified as authentication errors and breaking auto-reconnection ([tinkerologie/wattpilot-api#25](https://github.com/tinkerologie/wattpilot-api/issues/25)).
- **Async Password Hash Caching**: Updated `wattpilot-api` to `>=1.5.1`, which offloads PBKDF2/bcrypt hashing to a worker thread and caches hashes, eliminating event loop stalls on connection/reconnection ([tinkerologie/wattpilot-api#26](https://github.com/tinkerologie/wattpilot-api/issues/26)).

## [2026.10.0] - 2026-10-08

### Fixed

- **Current Card ID Entity Preservation**: Fixed setup property filtering in `filter_descriptions()` and `ChargerPlatformEntity.__init__` so supported properties with null values (such as `trx` when no charging transaction is active at startup) keep their entities instead of being treated as missing properties (fixes #139).
- **ID Chip Current Sensor State Mapping**: Added enum default fallback so that `trx=None` resolves to default state `999` and renders as `"No Transaction"` in Home Assistant, preserving entity unique ID and registry attachments while correctly handling subsequent transaction updates.
- **Empty Card Slot Log Level**: Changed namespacelist slot missing/empty logging in `ChargerPlatformEntity.__init__` from ERROR to DEBUG level to avoid spurious error logs when fewer than 10 RFID cards are configured on the charger.
- **Home Assistant 2026.10 Device Registry Modernization**: Modernized device registry lookups in `utils.py` to use `device.config_entry_id` per Home Assistant 2026.10 best practices and avoid deprecated `device.config_entries` access.

## [2026.9.2] - 2026-09-21

### Fixed

- Fixed `push_entities` overwrite bug across entity platforms during integration startup (fixes #129). Centralized entity registration via `register_push_entity()` across `binary_sensor`, `sensor`, `number`, `select`, `switch`, `time`, and `update` platforms so entities sharing the same charger property identifier (e.g. `binary_sensor.wattpilot_charging`, `binary_sensor.wattpilot_plug_connected`, and `sensor.wattpilot_car_state` all monitoring property `car`) receive real-time push updates without clobbering each other.
- Fixed initial state loading for `SOURCE_ATTRIBUTE` entities in `async_added_to_hass()` and added `_handle_coordinator_update()` dispatch for attribute-based entities (e.g. `phases_in_use`).

## [2026.9.1] - 2026-09-20

### Added

- Added `binary_sensor` platform with `plug_connected` and `charging` binary sensors (closes #127).
  - `plug_connected` (`device_class: plug`): ON when car plug is connected (`car` in `{2, 3, 4}`).
  - `charging` (`device_class: battery_charging`): ON when vehicle is actively charging (`car == 2`).
- Added `phases_in_use` sensor exposing the number of phases actively used for charging from `wattpilot-api` client attribute (closes #88).
- Multi-entity local push support: runtime data now supports multiple push entities registered to the same charger property identifier.

### Changed

- Updated dependency to `wattpilot-api>=1.5.0` and `packaging>=26.2`.
- Scaled `min_charging_time` (`fmt`) number entity to minutes (`min`) with range 1–60 and step 1 (closes #128). Automatically converts to/from milliseconds for charger communication.

## [2026.9.0] - 2026-09-04

### Fixed

- Fixed `session_energy` reset handling: allow significant value drops (>= 1.0) to pass through so true resets (e.g. starting a new charging session) work, while preserving monotonicity protection against small floating-point measurement noise.
- Renamed sensor from "Connection Charged" to "Session Energy" in translations, matching the official Solar.WattPilot app naming.
- Contributor: [@TiSocks](https://github.com/TiSocks) in [#118](https://github.com/tinkerologie/ha-wattpilot/pull/118).

### Security

- Resolved 30+ dependency vulnerabilities by unlocking and updating `uv.lock`:
  - Upgraded `aiohttp` to 3.14.3 (fixes CVE-2026-54273, CVE-2026-54277, CVE-2026-54278, GHSA-4fvr-rgm6-gqmc, GHSA-63hw-fmq6-xxg2, GHSA-g3cq-j2xw-wf74, GHSA-2765-552w-jh52, and related DoS/memory bypass advisories).
  - Upgraded `cryptography` to 48.0.1 (fixes Bleichenbacher timing oracle and path-building advisories).
  - Upgraded `pillow` to 12.3.0 (fixes heap out-of-bounds write, command injection, and decompression bomb advisories).
  - Upgraded `pyjwt` to 2.13.0 (fixes JWKS SSRF and DoS advisories).
  - Upgraded `pip` to 26.2.1 (fixes path traversal in entry point names).

### Changed

- Updated development dependencies:
  - `homeassistant>=2026.9.0` ([#121](https://github.com/tinkerologie/ha-wattpilot/pull/121))
  - `pytest-homeassistant-custom-component>=0.13.363` ([#120](https://github.com/tinkerologie/ha-wattpilot/pull/120))
  - `ruff>=0.16.6` ([#119](https://github.com/tinkerologie/ha-wattpilot/pull/119))
- Relaxed `pytest>=9.0.0` in `pyproject.toml` and added `pytest` to Dependabot ignore list in `.github/dependabot.yml` to track `pytest-homeassistant-custom-component`'s pinned version and maintain lockfile stability.

## [2026.8.0] - 2026-08-30

### Fixed

- Updated the `car_connected` sensor to report simplified connection states derived from car status: `Disconnected` (`1`) and `Connected` (`2`, `3`, `4`), with `Unknown` (`0`) and `Error` (`5`) retained.
- Updated `car_connected` sensor description text to match the new binary-style connection reporting.
- Contributor: [@TiSocks](https://github.com/TiSocks) in [#105](https://github.com/tinkerologie/ha-wattpilot/pull/105).

## [2026.6.2] - 2026-06-14

### Fixed

- `session_energy` (`wh`) and `total_energy` (`eto`) sensors no longer trigger Home Assistant recorder warnings about `TOTAL_INCREASING` state class violations:
  - Negative values (caused by measurement noise from the charger, e.g. `-0.003 Wh`) are now clamped to `0` before being reported to HA (closes #62).
  - Tiny floating-point decrements (e.g. `7826.313309` → `7826.31043`) caused by rounding errors are eliminated by rounding to 2 decimal places before reporting (closes #61).
  - A monotonicity guard now prevents any rounded value from being reported lower than the previously reported value, ensuring strict non-decreasing behavior required by `TOTAL_INCREASING`.
- Added `suggested_display_precision=2` to both energy sensor descriptions for consistent display rounding in the UI.
- `car_connected` sensor now displays human-readable labels (e.g. `Idle`, `Charging`, `Wait Car`, `Complete`) instead of raw integers (`1`, `2`, `3`, `4`). The underlying API attribute returns the same integer as the `car_state` property, and no enum mapping was previously applied (closes #63).

## [2026.6.1] - 2026-06-12

### Fixed

- Start/Stop/Force-charging and Restart buttons no longer report being pressed thousands of days ago. The raw charger property value (e.g. `frc=0/1/2`) was written into the button state, which Home Assistant restored and rendered as a bogus timestamp. Stateless (button) entities no longer receive charger property state, and an invalid restored "last pressed" state is discarded on startup.
- The `local_time` diagnostic sensor (`loc`) now converts the charger's time string into a timezone-aware datetime, preventing a `ValueError` from its `timestamp` device class when the entity is enabled.
- Firmware version constraints now fall back to the installed firmware property (`fwv`) instead of the latest available online version (`onv`) when the API client does not expose a `firmware` attribute.
- Probing for charger properties that a device does not support no longer spams the Home Assistant log with ERROR messages during setup (now logged at debug level).

### Changed

- Raised the minimum supported Home Assistant version in `hacs.json` to 2026.5.0 (integration requires Python 3.14).
- `PARALLEL_UPDATES` is now declared in every entity platform module (0 for sensors, 1 for action platforms) as required by the Home Assistant integration quality scale; the previous declaration in `entities.py` had no effect.

## [2026.6.0] - 2026-05-30

### Changed

- Updated integration requirements to the latest supported releases:
  - `wattpilot-api>=1.4.0` (was `>=1.2.0`)
  - `packaging>=26.2` (was `>=24.0`)

### Fixed

- Resolved an unsatisfiable dependency constraint where `pytest-asyncio>=1.4.0` conflicted with the `pytest-asyncio==1.3.0` pin from `pytest-homeassistant-custom-component`, which had left `uv.lock` out of sync.

## [2026.4.0] - 2026-04-12

### Changed

- Updated dependency baselines to latest supported releases for security and compatibility:
  - `homeassistant>=2026.4.1`
  - `pytest>=9.0.0`
  - `pytest-asyncio>=1.3.0`
  - `pytest-cov>=7.0.0`
  - `pytest-homeassistant-custom-component>=0.13.322`
- Raised Python baseline to `>=3.14.2` to remove older dependency resolution branches and avoid version pinning blockers.
- Updated development container image to Python 3.14 to align with the project runtime baseline.

### Fixed

- Resolved dependency-resolution blockers caused by older pinned transitive versions in the Python 3.13 dependency path.
- Unblocked upgrades to latest secure dependency branches by aligning runtime, test tooling, and Home Assistant versions.
- Addressed [#12](https://github.com/tinkerologie/ha-wattpilot/issues/12): Error Validating platform state 100055.
- Addressed [#11](https://github.com/tinkerologie/ha-wattpilot/issues/11): expose next trip time.

## [2026.2.0] - 2026-02-11

### Added

- Migrated integration to the wattpilot-api
- Integration now follows Home Assistant versioning scheme (YYYY.MAJOR.MINOR) with date-based major version and semantic minor/patch versions

## [0.5.0] - 2026-02-03

### Added

- **DataUpdateCoordinator**: Implemented coordinator pattern wrapping WebSocket push-based updates for centralized availability handling and coordinated entity updates
- **CoordinatorEntity Base**: All platform entities now inherit from `CoordinatorEntity` for proper availability management
- **Comprehensive Test Suite**: Added 50 tests including coordinator tests, diagnostics tests, config flow tests, and sensor tests
- **Test Infrastructure**: Created test fixtures with mock charger properties and expected entity states for reliable testing
- **Diagnostics Platform**: Added diagnostics support with sensitive data redaction (passwords, WiFi credentials, serial numbers)
- **Exception Translations**: Added new exception translation keys `charger_unavailable`, `update_failed`, and `entry_cannot_connect` with messages in English and German, replacing the old keys `charger_not_found`, `connection_failed`, and `invalid_property`
- **Service Icons**: Added icons for all services (set_next_trip, set_goe_cloud, disconnect_charger, reconnect_charger)
- **Type Annotations**: Added `py.typed` marker file for PEP 561 compliance indicating inline type annotations
- **Pre-commit Hooks**: Configured pre-commit with ruff, codespell, yamllint, and prettier for code quality
- **CI/CD Workflow**: Added continuous integration with pytest, coverage reporting, and Codecov integration
- **UV Dependency Management**: Migrated from pip/Poetry to uv with PEP 621 pyproject.toml for faster dependency resolution
- **UV Pre-commit Hook**: Added `uv-lock-check` hook to validate lock file synchronization
- **Translation Enhancements**: Added missing `invalid_connection` abort reason and `update_failed`, `entry_cannot_connect` exception keys

### Changed

- **Quality Scale Upgrade**: Integration upgraded from Bronze to Silver tier following Home Assistant quality scale guidelines
- **Entity Base Class**: `ChargerPlatformEntity` now extends `CoordinatorEntity` with coordinator availability checks
- **Runtime Data Structure**: Added `coordinator` field to `WattpilotRuntimeData` for centralized data management
- **Property Update Handler**: Updated to notify coordinator of property changes for coordinated entity updates
- **Sensor Configuration**: Enhanced Energy Dashboard sensor descriptions and updated state classes (`total_increasing` for energy sensors)
- **Test Configuration**: Enhanced pytest configuration with async support and coverage settings
- **Documentation**: Updated README with improved badges and codecov integration
- **Build Backend**: Switched from poetry-core to hatchling for PEP 621 compliance
- **Python Requirement**: Updated to >=3.13.2 matching Home Assistant core requirements
- **Scripts**: Updated setup, lint, and test scripts to use `uv run` commands
- **Translation Keys**: Aligned options flow step keys across all translation files (config_connection, config_local, config_cloud)

### Removed

- **Dead Code**: Removed unused constants (FUNC_OPTION_UPDATES, FUNC_PROPERTY_UPDATES_CALLBACK, CONF_CHARGERS, CONF_DBG_PROPS)
- **Dead Attributes**: Removed write-only entity attributes (\_fw_supported, \_variant_supported, \_connection_supported)
- **Dead Methods**: Removed unused `_get_platform_specific_state()` from number.py
- **Dead Fields**: Removed `debug_properties` field and all references, `id_status` field from update entity descriptions
- **Dead Test Code**: Removed unused test fixture `get_expected_entity_states()` and expected_entity_states.json
- **Redundant Code**: Removed 5 gratuitous `asyncio.sleep(0)` calls and resulting dead asyncio imports
- **Redundant Icons**: Removed 64 redundant `icon=` attributes from descriptions.py (icons.json provides all entity icons)
- **Old Exception Keys**: Replaced old exception translation keys (`charger_not_found`, `connection_failed`, `invalid_property`) with new keys (`charger_unavailable`, `update_failed`, `entry_cannot_connect`)
- **Requirements.txt**: Removed in favor of uv.lock as single source of truth
- **Embedded Library**: Removed embedded wattpilot library files (now using wattpilot-api package exclusively)

### Fixed

- **Coordinator Await TypeError**: Fixed `TypeError: object NoneType can't be used in 'await' expression` — `async_handle_property_update` is a sync `@callback` method, not async; removed incorrect `await` in property update handler
- **Numeric Sensor Default State**: Fixed `ValueError` for sensors with numeric device classes (e.g., temperature) by returning `None` instead of `STATE_UNKNOWN` string when no value is available — HA requires `None` for numeric sensors, not the string `"unknown"`
- **Sensor Device Classes**: Fixed device_class string to enum conversion preventing Energy Dashboard recognition
- **Availability Handling**: Entities now properly check coordinator availability before reporting their own status
- **Error Logging**: Improved logging when charger becomes unavailable with translation support
- **Missing Property Log Level**: Changed missing charger property log from ERROR to WARNING for optional properties that may not exist on all charger variants
- **Entity Filtering for Missing Properties**: Added property-existence check to `filter_descriptions()` — entities with `source=SOURCE_PROPERTY` whose charger property doesn't exist are now filtered out before entity creation, eliminating spurious log warnings (e.g., `trx` on chargers without NFC chip support)
- **Translation Formatting**: Fixed corrupted escaped quotes in German translations (de.json)
- **Code Quality**: Replaced unnecessary lambda wrapper in test fixtures (ruff PLW0108)
- **Test Fixture**: Fixed `test_select_current_option_reverse_lookup_fails` to use `select_options=` (correct field) instead of `options=`

## [0.4.2] - 2025-12-09

### Added

- Thin schema validation for `wattpilot.yaml` on shell startup to fail fast when definitions are malformed.
- MQTT client disconnect handler with retry/backoff in `wattpilotshell`.

### Changed

- `wattpilotshell` now parses boolean env vars (e.g. `WATTPILOT_SPLIT_PROPERTIES`) correctly, replaces `exit()` with typed exceptions, and improves logging setup without overriding existing handlers.
- Resource loading uses `importlib.resources` with a pkgutil fallback; package data now ships `wattpilot/resources/wattpilot.yaml` for pip installs.
- Additional guards around MQTT property set commands and child property resolution to avoid crashes on missing data.

## [0.4.1] - 2025-12-09

### Added

- `quality_scale.yaml` scaffold declaring Bronze rules (runtime_data, unique IDs, entity names, action setup) to align with HA 2025 quality scale guidance.

### Changed

- Services are now registered once globally (guarded in `async_setup`/`async_setup_entry`) to avoid duplicate registrations when multiple chargers exist.
- Changelog and manifest version bumped to 0.4.1.
- Code formatting improvements and style consistency fixes across the codebase

### Fixed

- Entity polling now awaits `async_local_poll` directly (no misuse of `async_create_task`).
- Property update handling refactored to use `entry.runtime_data` exclusively (no `hass.data` dependency), improving push updates and reload resilience.
- Timeout/connection lookups now read from `runtime_data.params`; `carConnected` sensor displays the corrected friendly name.
- **Git-LFS dependency**: Removed Git-LFS configuration and hooks from repository. The repository no longer requires Git-LFS as it's not necessary for Python Home Assistant integration distribution.

## [0.3.9] - 2025-12-01

### Added

- GitHub Actions workflow for automated releases when version is bumped
- GitHub Actions workflow for PR validation (lint, version check, HACS validation)

## [0.3.8] - 2025-12-01

### Fixed

- **Switch entities infinite recursion**: Fixed `RecursionError` caused by `is_on` property calling `self.state` which in turn calls `is_on` in Home Assistant's `SwitchEntity` base class. Switch entities now use `_internal_state` to store state instead of conflicting with `SwitchEntity.state` property.

- **Switch entities failing to initialize**: Fixed "property 'state' of 'ChargerSwitch' object has no setter" error that prevented multiple switch entities (ebe, fap, fre, ful, loe, lse, nmo, pdte, su, tse, upo, wda) from loading.

- **Number entity temperature conversion error**: Fixed `TypeError: can't multiply sequence by non-int of type 'float'` for `ohmpilot_threshold` and similar number entities. Added `native_value` property override to handle list/tuple values from the charger API by extracting the first element and converting to float.

- **PropertyUpdateHandler KeyError**: Fixed `KeyError: 'wattpilot'` spam in logs when property updates arrive before the integration data structure is fully initialized. Now checks if `DOMAIN` exists in `hass.data` before accessing.

### Changed

- `ChargerSwitch` class now overrides `_state_attr` to use `_internal_state` instead of `state`
- `ChargerSwitch.is_on` property now returns `None` for unknown states instead of comparing against `STATE_ON`
- `ChargerNumber` now overrides `native_value` property to handle list/tuple values at the property level
- `PropertyUpdateHandler` now safely checks for domain existence before accessing `hass.data[DOMAIN]`

### Documentation

- Restructured README.md to match standard integration format with clear sections for Features, Installation, Configuration, Entities, Services, Troubleshooting, and Contributing
- Updated info.md (HACS description) to match new README structure
- Added HACS installation badge and repository links
- Fixed typos throughout codebase:
  - `reverese enginered` → `reverse-engineered`
  - `prerequsites` → `prerequisites`
  - `wihtin` → `within`
  - `objec` → `object`
  - `Asnyc` → `Async`
  - `enitity` → `entity`
  - `unitl` → `until`
  - `untest` → `untested`
  - `mutliple wiht` → `multiple with`
  - `photovoltaik` → `photovoltaic`
  - `directy` → `directly`
  - `greate` → `great`
  - `timesamp` → `timestamp`
  - `specific` → `specify`
  - `ressources` → `resources` (folder rename in embedded wattpilot library)

## [0.3.7] - Previous Release

- Initial tracked version
