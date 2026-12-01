# Project 005 — API-Powered Weather CLI

An installable Python 3.12 command-line application for retrieving current,
model-derived weather conditions from Open-Meteo. It demonstrates HTTPS API
integration, strict response validation, bounded retries, explicit local caching,
and offline operation without third-party runtime dependencies.

Project 005 belongs to the [Project 100 curriculum](https://github.com/davidkairu1999/project100-index).
Implementation evidence is recorded in [verification](docs/verification.md) and
the [project report](docs/project-report.md). Personal documentation review, code
walkthrough, and independent practice remain **pending**. This project must not be
marked **Completed** until those activities are genuinely verified.

## What it does

- Requires an explicitly supplied city or latitude/longitude; never detects your location.
- Resolves city names, accepts an optional country code, and asks you to select ambiguous results.
- Reports temperature, apparent temperature, relative humidity, wind speed, and a weather code/description.
- Supports metric (Celsius and km/h) and imperial (Fahrenheit and mph) units.
- Distinguishes the provider's weather-valid UTC time from the retrieval UTC time.
- Produces readable text or machine-readable JSON, including source and attribution.
- Optionally caches validated results and supports strict offline use of unexpired records.

The application reports model-derived conditions, not direct weather-station
observations. It is an educational, non-commercial client; it is not an emergency
weather service.

## Install for development

Prerequisites: Python 3.12, Git, and network access for installing development tools.
Run these commands from a checkout of this repository:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip install -e .
weather-cli --version
weather-cli --help
```

On Windows, activate with `.venv\Scripts\Activate.ps1` in PowerShell. Keep tooling
inside the project virtual environment; no global Python changes are required.
Development dependencies are pinned in `requirements-dev.txt`. The application
itself uses only Python's standard library.

To build and install the wheel into a separate environment:

```sh
python -m build
python3.12 -m venv .qa/wheel-env
.qa/wheel-env/bin/python -m pip install dist/*.whl
.qa/wheel-env/bin/weather-cli --help
.qa/wheel-env/bin/python -m weather_cli --version
```

`dist/` should contain the wheel from the current build. Use its exact filename if
you keep multiple releases there. The wheel environment intentionally does not
need pytest, Ruff, or other development dependencies.

## Usage

```sh
weather-cli current --city "Boston" --country US
weather-cli current --city "Boston" --country US --select 1
weather-cli current --lat 42.36 --lon -71.06
weather-cli current --city "Nairobi" --country KE --units metric
weather-cli current --lat 42.36 --lon -71.06 --units imperial
weather-cli current --city "Nairobi" --country KE --format json
python -m weather_cli current --lat 42.36 --lon -71.06
```

Exactly one location mode is allowed. Coordinate mode requires both finite
coordinates, with latitude between -90 and 90 and longitude between -180 and 180.
City names must contain 1–100 printable characters after trimming. Country codes
must belong to the application's assigned ISO two-letter code set; lowercase is
normalized to uppercase. `--country` and `--select` belong to city mode.

When the provider returns several matching places, the CLI prints numbered
choices. Re-run with the displayed `--select` number or supply coordinates. It
never silently chooses the first result. Selection numbers apply to the results
of that particular search; provider ordering may change over time.

Successful JSON output consists of one JSON document on stdout. Diagnostics,
including ambiguous locations, go to stderr. A failed command does not emit a
partial weather report; check the exit status before consuming stdout:

```sh
weather-cli current --lat 42.36 --lon -71.06 --format json > report.json
```

Exit codes: **0** means success; **2** means an argument-parser error, such as an
unknown option or an invalid `--format`; and **1** means an application error,
including invalid location combinations, invalid coordinates, location-resolution,
network, provider, or cache failures. Help and version exit successfully without
networking.

## Optional cache and offline use

```sh
weather-cli current --city "Nairobi" --country KE --cache-dir .qa/weather-cache
weather-cli current --city "Nairobi" --country KE --cache-dir .qa/weather-cache --offline
```

Caching is disabled unless you provide `--cache-dir`. Offline mode requires that
option and makes **zero network requests**. First populate the cache online using
the same city/country or coordinates and unit options. An offline city request
needs both usable geocoding and weather records.

Geocoding records expire after **24 hours**; weather records expire after **10
minutes**, measured from their UTC retrieval time. A record is expired at the
exact expiration boundary. Cached weather keeps its original retrieval and
weather-valid times and is explicitly identified as cached. There is no silent
stale fallback after a network failure.

The cache uses this structure:

```text
<cache-dir>/weather-cli-v1/
├── .owner                  # exact application ownership marker
└── <sha256-request>.json   # version, endpoint, parameters, retrieval time, data
```

Keys include every response-relevant request parameter; metric and imperial
requests cannot share a weather entry. Writes use atomic replacement; paths
containing `..`, symbolic links, nonregular or multiply linked entries, and
unrecognized content at an application-owned filename are rejected instead of
overwritten. Missing/expired records are refreshed online; corrupt records fail
closed even online. Offline misses do not create a cache directory or make a
request. Missing, expired, and corrupt offline data produce actionable errors.

Choose a private directory under your control. Cache contents can reveal searched
places, coordinates, and usage times; hashed filenames do not anonymize the
records. The CLI does not upload cache files. It sends explicitly requested
locations to Open-Meteo during online operation, where the provider can also see
your network address. Do not publish caches or use sensitive locations in demos.
The cache is intended for one operator, not concurrent writers or directories
that an adversary can modify during execution. Remove only the cache directory
you deliberately created when you want to clear it; the CLI does not sweep or
delete unrelated files.

## Reliability and scope

The client uses fixed HTTPS endpoints, normal certificate verification, encoded
query parameters, 10-second socket timeouts, a 256 KiB response-body limit, and at
most two attempts for eligible transient failures. A retry normally waits 0.25
seconds. Valid `Retry-After` delays up to five seconds are honored; longer delays
stop the command instead of prompting an early retry. Permanent client errors,
certificate failures, and invalid payloads are not retried. All redirects are
refused.

Response validation checks required fields, types, numeric ranges, UTC timestamps,
and the units actually returned. Missing/null weather values are errors, and
unrecognized weather codes retain their numeric value with a neutral description.
The application also rejects weather-valid timestamps older than two hours or
more than 15 minutes in the future, independently of cache age. Its broad numeric
plausibility limits are documented in the [architecture guide](docs/architecture.md).
Open-Meteo can return model-grid coordinates slightly different from the requested
location; the CLI keeps the requested/resolved location meaningful without
claiming that a weather station exists there.

There are no accounts, API keys, background refreshes, automatic geolocation,
forecast command, or hosted live-weather demonstration. Internet availability,
provider coverage, and provider terms can change. Local tests use synthetic
responses and do not establish live-service availability.

## Architecture and checks

```text
CLI arguments → service → cache / HTTP client → response validation
                    ↓
             report → text or JSON
```

`cli.py` handles arguments and exit codes; `service.py` coordinates requests;
`client.py` handles HTTP; `models.py` validates data; `cache.py` owns local storage;
and `reporting.py` formats results. See the
[architecture guide](docs/architecture.md) for the request lifecycle and design
tradeoffs, and the [learning guide](docs/learning-guide.md) for a code-reading plan.

```sh
ruff check .
ruff format --check .
pytest --cov=weather_cli --cov-branch --cov-report=term-missing
pip-audit -r requirements-dev.txt
python -m build
python scripts/verify_wheel.py
```

Automated tests use mocked transport, synthetic fixtures, and controlled clocks
or sleepers where needed. CI checks linting, formatting, statement/branch
coverage, dependencies, packaging, and installation. Actual counts and results,
including clean installed-wheel checks, belong in
[verification.md](docs/verification.md), not an assumed badge or target. The
[terminal demonstration](docs/demo.txt) is explicitly synthetic; any live smoke
test is recorded separately. To reproduce a fresh synthetic demonstration after
installing the package:

```sh
python scripts/demo.py --cache-dir .qa/demo-cache --output .qa/demo.txt
```

This seeds fabricated data into the chosen demonstration cache and runs the real
console and module entry points offline. Keep that cache separate from any live
cache. Its timestamps describe the demonstration run, not a provider observation.

## Provider attribution and terms

Weather data: [Open-Meteo](https://open-meteo.com/), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Location data: [GeoNames](https://www.geonames.org/), accessed through Open-Meteo's
geocoding API. The CLI selects and reformats returned fields and adds descriptions
for numeric weather codes; this does not imply provider endorsement. Synthetic
fixtures and demo values are invented for testing and are not real observations.

The free API is limited to non-commercial use. Educational use is permitted;
commercial products and promotional activities require different arrangements.
Published free-service limits are fewer than 10,000 calls/day, 5,000/hour, and
600/minute. Accuracy and continuous availability are not guaranteed. The portfolio
therefore displays only a captured synthetic demonstration and makes no live API
requests. Review the current [terms](https://open-meteo.com/en/terms) and
[license](https://open-meteo.com/en/licence) before reusing the service.

Official references reviewed on **2026-12-01**:

- [Forecast API and weather-code reference](https://open-meteo.com/en/docs)
- [Geocoding API](https://open-meteo.com/en/docs/geocoding-api)
- [Terms and privacy](https://open-meteo.com/en/terms)
- [Attribution and license](https://open-meteo.com/en/licence)

## Reserved independent challenge

Implement a **three-day forecast command** after reviewing this project. It must
use documented daily variables, preserve current-weather behavior, validate dates
and array lengths, support both location modes and unit systems, use distinct
cache keys, and include focused mocked tests. Full acceptance criteria are in the
[learning guide](docs/learning-guide.md#independent-challenge-three-day-forecast).
This feature is deliberately unimplemented, and its learning evidence is pending.
