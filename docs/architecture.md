# Architecture and API engineering

This project keeps the application small enough to follow in one reading while
making external trust boundaries visible. Python's standard library provides the
runtime; development tools are installed only in the local virtual environment.

## Request lifecycle and responsibilities

```text
argv
  │
  ▼
cli.py ── parse flags, command syntax, and output format
  │
  ▼
service.py ── validate location mode; resolve city or accept coordinates
  │              │
  │              ├── cache.py: read a usable validated record
  │              └── client.py: fixed HTTPS endpoint → bounded JSON
  │                                      │
  │                                models.py: contract validation
  │                                      │
  ├── request current conditions ─────────┘
  │
  ▼
reporting.py ── text or JSON, timestamps, source, and attribution
```

The CLI checks argument syntax. The service validates the combination of location
options, owns the order of operations, and avoids weather requests when a city
remains ambiguous. The client handles remote communication without deciding what weather
means. Models turn untrusted values into validated application data. The cache
owns persistence. Reporting consumes validated data and never triggers networking.

Keeping these concerns apart makes a failure easier to locate: a timeout belongs
to transport, an impossible humidity value to validation, and a stale offline
entry to caching. It also lets tests replace a boundary without replacing the
whole program.

## Client-server communication

The CLI is an HTTP client; Open-Meteo operates the server. For a city request, the
client first sends a geocoding request and receives candidate locations. After
unambiguous resolution or explicit selection, it requests weather for the chosen
coordinates. Coordinate mode skips geocoding.

A request has a method, URL, headers, and optional body. These endpoints use GET,
with parameters in the URL query rather than a request body. The response carries
an HTTP status, headers, and a body. A successful status alone does not guarantee
usable weather: the body still has to satisfy the expected JSON contract.

HTTPS encrypts communication and verifies the server certificate. The application
keeps normal certificate checks enabled. Provider endpoints are fixed, and
redirect handling prevents a response from moving the request to an unauthorized
host. No API credentials are required for this educational use.

## Query parameters and location intent

`urllib.parse` encodes query values correctly, including spaces, punctuation, and
non-ASCII city names. Concatenating raw input into a URL would confuse city text
with separators such as `&` and `=`. The geocoding API's country-filter parameter
is `countryCode`; the returned field is named `country_code`. Those names are not
interchangeable. [Geocoding contract](https://open-meteo.com/en/docs/geocoding-api)

The application requires either a bounded, nonempty city string or both finite
coordinates. It rejects mixed modes and out-of-range latitude/longitude values.
Country and candidate-selection options only apply to city mode. It never infers
the user's physical location.

Geocoding results are candidates, not proof of the intended destination. Multiple
matches require a numbered selection or explicit coordinates. Missing optional
region/country labels do not make otherwise valid coordinates unusable. Empty
results produce a location-resolution error rather than an invented location.

## API contracts and JSON validation

JSON parsing answers, “Is this serialized data readable?” Contract validation asks,
“Does this data mean what this operation requires?” Both steps are necessary.
An object with a missing temperature, a null humidity, or the wrong units can be
valid JSON and still be an invalid weather response.

Validation rejects wrong types, missing required fields, nonfinite numbers,
invalid ranges, malformed timestamps, and inconsistent units. In Python, `bool`
is a subclass of `int`; a numeric validator must therefore reject `True` and
`False` explicitly. Unexpected optional fields can be ignored because the
provider may extend responses without changing the fields this client needs.

The application's accepted limits are deliberately broad safeguards, not
provider guarantees or meteorological record claims:

| Value | Accepted range or form |
| --- | --- |
| City | 1–100 printable characters after trimming |
| Optional region/country label, when provided | 1–200 printable characters |
| Country code | Member of the bundled assigned ISO alpha-2 set |
| Temperature | -150 to 100 °C; -238 to 212 °F |
| Apparent temperature | -200 to 150 °C; -328 to 302 °F |
| Relative humidity | 0–100% |
| Wind speed | 0–500 km/h; 0–311 mph |
| Weather code | Integer 0–99; unknown codes remain visible |
| Current interval | Integer 1–86,400 seconds |

The service separately bounds provider weather-valid time to between two hours
before its clock and 15 minutes after it, inclusive. This policy protects against
clearly old or future “current” data even when a cache record was just retrieved.
It does not promise that the provider's underlying model run was initialized at
that valid time.

The five requested current variables are temperature, apparent temperature,
relative humidity, wind speed, and weather code. Metric and imperial choices map
to explicit provider parameters, and returned unit labels are checked before
rendering. No unit label is inferred solely from the command the user typed.

The provider's `current.time` indicates when conditions are valid. Retrieval time
records when this client obtained that response. Both are UTC and remain distinct
in reports and cache records. Open-Meteo timestamps can omit a zone suffix; the
explicit UTC request and zero UTC offset establish how they should be interpreted.
The returned weather coordinates describe a model grid cell, which may differ
from the requested coordinates. [Forecast contract](https://open-meteo.com/en/docs)

Weather descriptions are a lookup from known provider codes. An unrecognized code
stays visible with a neutral description; the client must not guess a condition.
Current conditions are derived from weather models, so reports must not describe
them as direct station measurements.

## HTTP statuses, timeouts, and retries

Successful HTTP responses still pass through size, JSON, and schema checks.
Permanent client failures such as HTTP 400 do not improve by repeating the same
request. HTTP 429 signals rate limiting; selected server errors and transient
network failures can justify one retry. The maximum is **two attempts per
request**, including the first attempt.

Ten-second timeouts bound socket operations. A 256 KiB response-size limit also
bounds how much data the application accepts; it does not trust a server's claimed
`Content-Length` as the only protection. Malformed or oversized payloads fail
before becoming reports or validated cache entries.

Backoff normally waits 0.25 seconds. A valid `Retry-After` value up to five seconds
sets the wait; a longer requested delay stops the command with an explanation,
rather than sleeping indefinitely or retrying before the provider permits it.
Certificate errors, permanent HTTP failures, and invalid schemas are not retried.
Retry limits control this program's behavior but do not guarantee provider uptime
or impose a global rate limit across several independent CLI processes.

## Dependency injection

Dependency injection means supplying a collaborator instead of constructing it
deep inside application logic. Here, a small transport boundary lets tests return
synthetic responses or raise controlled network errors. An injected clock makes
cache expiration deterministic; an injected sleeper records a requested backoff
without slowing tests down.

This is deliberately simpler than an HTTP framework. Production uses the real
standard-library networking path. Tests exercise the same application decisions
with controlled boundaries, including proof that offline mode never invokes the
transport.

## Cache identity, expiration, and storage

A cache key identifies a request, not merely a city label. It includes the
endpoint and all parameters that can change the response, such as coordinates,
country filtering, requested variables, and units. Canonical serialization plus
a deterministic digest creates stable filesystem-safe names. Different unit
systems therefore produce different weather keys.

Records under `<cache-dir>/weather-cli-v1/` contain a format version, endpoint,
request parameters, UTC retrieval timestamp, and response data. The `.owner`
marker identifies this application namespace. These fields verify format,
request identity, retrieval time, and payload. Reading a file does not make its content trustworthy:
cached data is validated again. A record is usable only while
`0 <= now - retrieved_at < TTL`. A future timestamp is invalid; equality at the
TTL boundary is expired. Geocoding TTL is 24 hours and current-weather TTL is 10
minutes.

Caching is opt-in through an explicit directory. Online cache misses and expired
records can be refreshed; corrupt records fail closed rather than being silently
replaced. Offline misses do not create directories. Offline mode requires that
directory and uses only valid, unexpired records. A city lookup can fail offline
if its geocoding entry exists but the matching weather entry does not. The service
does not silently turn an expired report into “current” weather when the network
is unavailable.

Writes create a temporary file and atomically replace an owned destination, so a
normal reader sees a
complete old or new record rather than a half-written JSON document. The cache
rejects parent traversal, symbolic links, nonregular or multiply linked entries,
and unrelated data at owned filenames. It never searches for unrelated files to delete.

Atomic replacement does not create a multi-user database. This design assumes a
single operator and a directory they control; it does not provide concurrent
writer coordination or defend against an adversary mutating the directory during
an operation. Records reveal location queries and times even when filenames are
hashed. They should remain local and outside version control.

## Reporting and failure boundaries

Text and JSON are two representations of the same validated report. Both retain
the location, values, units, provider weather-valid time, retrieval time, source,
and attribution. A cache hit is explicitly labeled and preserves original times.
Formatting a number does not change its original unit or pretend that a cached
response was just retrieved.

JSON success stdout contains one parseable JSON document. Diagnostics belong on
stderr, allowing tools to redirect or parse stdout safely. Argument-parser errors
exit with 2; application failures, including invalid location combinations or
coordinates, exit with 1; success, help, and version exit with 0.
Failures must not produce a partially populated weather report.

## Verification and deliberate limits

Mocked tests cover inputs, response contracts, retry decisions, cache boundaries,
offline behavior, and output consistency. Installed-wheel checks exercise both
`weather-cli` and `python -m weather_cli`. They matter because tests against an
editable checkout can pass even when a built package omits a module or entry
point. See [verification.md](verification.md) for measured results.

The three-day forecast feature is reserved for independent practice. The initial
application stays focused on current conditions, not alerts, history, accounts,
background refreshes, or commercial hosting. The portfolio uses a sanitized,
captured synthetic demonstration and never turns its visitors into free-API
clients. Provider usage remains subject to the current
[terms](https://open-meteo.com/en/terms) and
[attribution requirements](https://open-meteo.com/en/licence).
