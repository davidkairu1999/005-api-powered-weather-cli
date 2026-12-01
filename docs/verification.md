# Verification — Project 005

Verified on 2026-12-01 with Python 3.12.2 on macOS arm64. All automated tests use
synthetic responses and mocked transport; no test relies on Open-Meteo uptime.

| Check | Actual result |
|---|---|
| `ruff check .` | Passed |
| `ruff format --check .` | Passed |
| `pytest --cov=weather_cli --cov-branch --cov-report=term-missing --cov-report=json --cov-report=xml` | 207 passed, zero skips |
| Statement coverage | 490 / 502 = 97.61% |
| Branch coverage | 162 / 168 = 96.43% |
| Combined coverage | 652 / 670 = 97.31% |
| `python -m pip check` | No broken requirements |
| `pip-audit --disable-pip --no-deps -r requirements-dev.txt` | No known vulnerabilities found in the pinned development dependency set |
| `python -m build --no-isolation` | Source distribution and wheel built |
| `python scripts/verify_wheel.py` | Clean wheel installation, both entry points, zero runtime dependencies, offline synthetic text/JSON consistency passed |

Coverage measures the in-process test run. Installed subprocess commands are
verified separately; their execution is not attributed to in-process coverage.
Uncovered lines include defensive filesystem race checks and default clock
helpers. No arbitrary coverage target or test count was used as an acceptance rule.
The audit reports known database findings at run time; it is not a proof of the
absence of all possible vulnerabilities. Development tools are fully version
pinned, but the lock is not hash locked.

## What the tests establish

- Encoded URLs, fixed HTTPS endpoints, redirect refusal, finite socket timeout,
  response size bounds, transient/permanent HTTP and network errors, TLS refusal,
  two-attempt limit, and Retry-After dates/seconds/long delays.
- Strict JSON and provider contracts: missing/null/wrong types, duplicate JSON
  keys, nonfinite values, invalid ranges/timestamps/units, unknown weather codes,
  and malformed HTTP protocol responses.
- Explicit location modes, ISO country membership, city ambiguity, optional
  location fields, candidate bounds, and rejected stale provider timestamps.
- Cache keys including units and all parameters, exact expiration boundaries,
  corruption, unrelated-file preservation, symlink/hardlink/FIFO rejection,
  atomic write failure, and zero network calls during offline hits/misses/expiry.
- Text/JSON agreement, stderr-only diagnostics, parser/application exit codes,
  installed console and module entry points.

## Actual synthetic demonstration

[demo.txt](demo.txt) is captured output from the clean installed wheel;
[demo.png](demo.png) renders its text report as an image. `scripts/demo.py` validates
fabricated Nairobi weather, seeds an explicit separate demo cache, and invokes the
real console and module commands with `--offline`. It verifies JSON parsing and
agreement with text. The demo has no API calls. Its timestamps are assigned at
execution; its weather values are synthetic and must never be described as live.

Reproduce with an installed package:

```sh
python scripts/demo.py --cache-dir .qa/demo-cache --output .qa/demo.txt
```

## Separate optional live smoke test

One educational live forecast request was made on 2026-12-01:

```sh
weather-cli current --lat 42.36 --lon -71.06 --format json
```

It exited 0, returned valid metric JSON with source `live`, weather-valid time
`2026-12-01T16:15:00+00:00`, and retrieval time
`2026-12-01T16:15:58.120082+00:00`. This checks connectivity and the current-weather
contract for public Boston coordinates at that moment. It does not establish
future availability, global coverage, or live geocoding/imperial behavior; those
paths are covered by synthetic tests. Live data is attributed to
[Open-Meteo](https://open-meteo.com/) under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
No live weather is embedded in the promotional portfolio.

## Publication evidence

Application CI [run 46691054733](https://github.com/davidkairu1999/005-api-powered-weather-cli/actions/runs/46691054733)
succeeded for implementation commit `1925366cb23f48cea69149a090de7a35884cfbc8`,
with the same 207 passing tests and coverage totals on Linux Python 3.12.
See [project-report.md](project-report.md) for commit-specific portfolio and index
evidence, successful deployment and actual live verification. CI uploads coverage files, package artifacts and its actual
synthetic wheel-demo transcript. Personal documentation review, walkthrough and
independent work remain pending.
