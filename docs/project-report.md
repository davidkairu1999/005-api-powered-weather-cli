# Project 005/100 — API-Powered Weather CLI

Report date: 2026-12-01 (America/New_York). Prepared for Google Docs and the résumé
evidence bank; no document or résumé has been sent to another service.

## Mission status

**PASS — Implemented.** Implementation, local quality checks, public publication,
matching GitHub Actions, portfolio deployment/live verification, and master-index
synchronization all passed. There are no remaining publication blockers. Personal
learning remains pending; this project is not Completed.

## Authorization and workspace

Active GitHub login: `davidkairu1999`. Repository-local configured and effective
author/committer: David Kairu,
`362967615+davidkairu1999@users.noreply.github.com`.
Independent project root and Git metadata are within the authorized Project100
workspace; the initial repository was empty and initialized on `main`. The
portfolio and index owner, physical roots, metadata, fetch/push destinations and
identities were verified. Both were clean and synchronized with origin before
integration. No global identity or authentication settings were changed.

Authorized publication targets:

- https://github.com/davidkairu1999/005-api-powered-weather-cli
- https://github.com/davidkairu1999/davidkairu1999.github.io
- https://github.com/davidkairu1999/project100-index

## Implemented application

Installable Python 3.12 CLI with `weather-cli` and `python -m weather_cli`, explicit
city/country/candidate selection or coordinates, strict ambiguity handling,
metric/imperial units, UTC weather-valid and retrieval times, text/JSON output,
model-derived labels, provider/data attribution, and optional local cache/offline
mode. No automatic geolocation, paid credentials, subscriptions, live portfolio
weather calls or forecast feature were added.

The standard-library transport uses fixed HTTPS endpoints, certificate
verification, encoded parameters, 10-second socket timeouts, a 256 KiB response
limit, at most two attempts, bounded backoff, and Retry-After handling up to five
seconds. Redirects, invalid schemas, permanent client errors and TLS failures do
not cause retries. Response validation checks types, finite ranges, actual units,
UTC timestamps and unknown weather codes.

Caching is explicit and private: deterministic endpoint/parameter keys, an owned
versioned namespace, UTC retrieval times, 24-hour geocoding and 10-minute weather
TTLs, and atomic replacement. Symlinks, hardlinks, special files and unrecognized
records fail closed. Offline reads use valid unexpired data and make zero network
requests. No silent stale fallback is allowed. Single-operator filesystem race
limitations are documented.

## Verification evidence

207 tests passed, zero skips. Statement coverage: 490/502 (97.61%). Branch
coverage: 162/168 (96.43%). Combined: 652/670 (97.31%). Ruff lint and formatting,
`pip check`, pinned-dependency audit (no known vulnerabilities), source/wheel
builds and clean installed-wheel verification passed. Runtime dependency count is
zero. See [verification.md](verification.md) for exact commands and limitations.

[demo.txt](demo.txt) and [demo.png](demo.png) are actual captured installed-wheel
output using clearly labeled synthetic fixtures. Console and module entry points
produce matching offline reports. The separate live Boston-coordinate smoke test
succeeded at 16:15 UTC on 2026-12-01; live geocoding and imperial responses were not
smoke tested. CI never depends on live weather API availability.

## Verified publication and synchronization

| Target | Verified commit / result |
|---|---|
| Application implementation | `1925366cb23f48cea69149a090de7a35884cfbc8` on public `main` |
| Application CI | [Python quality and package verification, run 46691054733](https://github.com/davidkairu1999/005-api-powered-weather-cli/actions/runs/46691054733), success for that exact implementation SHA |
| Portfolio | `e80ab6d013da7a6ce412821abbf46fac8bfe2ccb` |
| Portfolio deployment | [Validate and deploy portfolio, run 46691490032](https://github.com/davidkairu1999/davidkairu1999.github.io/actions/runs/46691490032), validation and deployment success for that exact portfolio SHA |
| Master index | `5aec6d23ea15cc00481083a22f26f4d7ec624637`, remote `main` and README verified |

This final report is an evidence-only follow-up to the implementation commit. The
same application CI workflow also runs for this report revision; its immutable
run and final SHA are included in the session's final delivery. The code,
configuration, tests and captured demonstration match the validated implementation.

All six requested portfolio commands passed: `npm ci`, `npm run lint`,
`npm run typecheck`, `npm test` (73 tests), `npm run build`, and `npm run test:e2e`
(20 browser/accessibility tests). The existing repository-local Node 24.22.3
runtime was used. The only portfolio changes are the existing Project 005
progress update and `public/demos/project-005-terminal.png`.

Live browser verification at `2026-12-01T16:29:40.243Z` confirmed:

- [The live portfolio](https://davidkairu1999.github.io/#project100) returned HTTP 200;
  search for 005 exposed its Implemented status and actual test/architecture evidence.
- The Project 005 source link resolved to the authorized public repository with HTTP 200.
- The demonstration image loaded with HTTP 200 and matched the captured file's
  SHA-256: `1a5f9416c3a0be71e074318a5b6bfc0c8ee0bcba06b064829d2b110db5f179de`.
- No browser errors or weather API requests were observed. All three learning
  flags remain false and the displayed completion count remains `0 / 100`.

The [remote master README](https://github.com/davidkairu1999/project100-index#readme)
was fetched through GitHub and matched the committed local README byte-for-byte.
Only row 005 changed from Planned to Implemented with the verified source link.
The 100 original project IDs, titles, levels and ordering, all other rows, and
Completed count were preserved. An initial local verification helper accidentally
included the level-summary table's numeric rows; correcting its selection to
three-digit project IDs confirmed all 100 records. No curriculum repair was needed.

## Architecture and learning evidence

[architecture.md](architecture.md) explains client/server communication, HTTP,
queries/status codes, contracts, validation, retries, dependency injection and
cache expiration. [learning-guide.md](learning-guide.md) provides code-reading,
prediction/debugging exercises, interview questions and the reserved challenge.

All three learning gates remain false/pending: documentationReviewed,
personalWalkthrough, independentChange. Independent challenge: implement a
three-day forecast command with documented daily date/min/max/code arrays, both
location modes, units, length/date validation, separate cache keys, text/JSON and
focused mocked tests while preserving current behavior. This was not implemented.

## Draft résumé evidence

Built and published a Python weather CLI with validated HTTPS API integration,
bounded retries, atomic local caching and offline support; verified 207 mocked
tests with 97.61% statement and 96.43% branch coverage and automated package checks.

This draft describes verified implementation and publication evidence. Personal
mastery and independent practice have not been claimed or verified.

## Limitations and scope protection

Educational/non-commercial Open-Meteo use only. Current conditions are model
output, not station observations. Service availability and accuracy are external;
conservative validation may reject future provider contract changes. Cache files
reveal searched locations and timestamps. Socket timeout is not a total wall-clock
deadline against a continuously slow sender. Cache storage assumes one trusted
operator. Dependency versions are pinned without artifact hashes.

Projects 001–004, their learning flags, ancestor Git metadata, the GitHub profile
repository, global Git identity/authentication and unrelated repositories were not
modified. Project 006 was not started. Preserve the original 100-project
curriculum and Completed count of zero throughout synchronization.
