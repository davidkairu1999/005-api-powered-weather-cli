# Learning guide — Project 005

This guide turns a working application into material for your own study. The
implementation and automated checks are evidence about the software. They do
not establish that you have reviewed the documentation, explained the code, or
made an independent change. All three personal learning activities remain
**pending** until you perform and verify them.

## Outcomes to work toward

After completing the exercises, you should be able to:

- Trace a command from parsed arguments through an HTTP request to a report.
- Explain URL encoding, response statuses, and the difference between JSON syntax and a data contract.
- Distinguish retryable failures from failures that should stop immediately.
- Explain why valid timestamps, units, numeric types, and ranges matter at an API boundary.
- Design a cache key and reason about exact expiration boundaries.
- Replace networking, time, or sleeping in a test without changing production behavior.
- Compare a source-checkout test with testing an installed wheel.

Record explanations in your own words. Do not mark an outcome complete merely
because the implementation contains that concept.

## Suggested source-reading order

1. **README.md and `cli.py`:** List the accepted commands, mutually exclusive
   location modes, defaults, and exit codes. Identify which errors are usage
   errors and which are application failures.
2. **`models.py`:** Find the boundary between untrusted JSON and validated values.
   Trace one valid temperature and one invalid humidity through that boundary.
3. **`reporting.py`:** Compare the text and JSON representations. Explain why
   weather-valid time and retrieval time are separate.
4. **`client.py`:** Follow URL encoding, HTTPS transport, the response-size limit,
   and each retry decision. Identify where certificate verification happens.
5. **`cache.py`:** Work through key construction, metadata validation, expiry,
   safe path handling, and atomic replacement.
6. **`service.py`:** Trace a city request, an explicit-coordinate request, a cache
   hit, and an offline miss. Explain why ambiguous cities stop before weather is
   fetched.
7. **Tests, `pyproject.toml`, and CI:** Relate each important behavior to a focused
   test. Locate the executable entry point and explain how the wheel verifies it.

Use [architecture.md](architecture.md) as a map. Read short sections of source
alongside the matching tests rather than trying to memorize whole modules.

## Concepts to explain in your own words

**Client and server.** The CLI asks Open-Meteo for data; it does not compute a
weather forecast locally. A successful response depends on both transport and a
shared data contract.

**Encoding and validation.** URL encoding preserves a value in a request.
Validation determines whether that value is acceptable. Encoding an invalid
latitude does not make it a valid latitude.

**Two kinds of time.** Provider time says when the weather values apply. Retrieval
time says when the application received them. Reading the cache changes neither
one. A short cache TTL limits reuse, but does not turn model output into a direct
measurement.

**Types and units.** A JSON number alone is not enough: a temperature needs its
unit, and a humidity needs a valid range. Python treats booleans as integers in
some contexts, so a validator must make its intended type rules explicit.

**Retries.** One retry can help with a temporary failure. Repeating a malformed
request usually repeats the failure. Retry limits and backoff protect both the
user's waiting time and the provider.

**Cache identity.** A result is reusable only for a matching request. A key that
contains a city but omits units can mislabel Celsius as Fahrenheit. A cache hit
must also satisfy freshness and validation rules.

**Dependency injection.** Supplying a fake transport or clock makes one condition
repeatable. A test should prove behavior at that boundary, not merely repeat the
implementation in different words.

## Prediction exercises

Before running a command or test, write your expected exit code, stdout/stderr
behavior, and number of network requests. Then compare the observed result.

| Scenario | Questions to predict |
| --- | --- |
| `weather-cli current` | Which required location rule fails? Does HTTP run? |
| City plus latitude/longitude | Why is combining modes unsafe or ambiguous? |
| Latitude is `nan` | Can a float parser accept it? Which later check rejects it? |
| City returns two candidates | Is weather fetched? How does `--select 2` change the flow? |
| Metric response labeled `°F` | Is it converted, accepted, or rejected? Why? |
| Weather code is an unknown valid integer | How does the report preserve uncertainty? |
| First request times out, second succeeds | How many attempts and sleeps occur? |
| HTTP 400 | Why should a retry not happen? |
| HTTP 429 with a long `Retry-After` | Does the client wait indefinitely or retry early? |
| Cache age is exactly ten minutes | Is the weather record still usable? |
| Offline cache contains geocoding only | Can the service still contact the weather API? |
| Cache file is a symbolic link | Why should even a readable target be rejected? |

Do network-related exercises with mocked tests or synthetic fixtures. Avoid
deliberately triggering real rate limits or sending malformed requests to the
provider.

## Debugging exercises

1. In a synthetic response, remove a required current field. Follow the failure
   from validation to the CLI's error and exit status. Restore the fixture.
2. Change the fake provider unit while keeping its numeric value. Explain why
   displaying the requested unit without checking the response would be wrong.
3. Use a controlled clock to test one instant before expiration, the exact
   boundary, and one instant after. Write the inequality that explains all three.
4. Make an injected transport fail if invoked. Run an offline success and an
   offline miss and show that neither calls it.
5. Simulate an eligible transient error followed by success, then two failures.
   Inspect attempts and requested backoff without making the test actually sleep.
6. Corrupt an application cache record in a temporary test directory. Explain
   why JSON parsing and cached schema validation are both necessary. Do not use
   personal or unrelated files for this exercise.
7. Install the built wheel in a new virtual environment and run both entry
   points outside the source directory. Explain which packaging defect this can
   reveal that an editable install can hide.

Keep each change focused and restore deliberate faults before committing your
exercise solution. Record the command, observed outcome, and explanation; do not
replace observed results with expected ones.

## Independent challenge: three-day forecast

**Reserved for the learner; not implemented in the initial mission.**

Add a three-day forecast command using the provider's documented daily API.
Before coding, review the current
[daily-variable and timezone documentation](https://open-meteo.com/en/docs).
Explain how the new request differs from the current-condition request.

Acceptance criteria:

- Request the documented daily minimum temperature, maximum temperature, and
  weather-code variables for three days.
- Report a calendar date, minimum, maximum, and numeric/described weather code
  for each day.
- Support both existing explicit location modes, country filtering/candidate
  selection where applicable, and metric/imperial options.
- Choose and document the timezone/date-boundary behavior; request timezone
  explicitly rather than assuming the machine's local timezone.
- Validate actual calendar dates, expected array lengths, aligned data, required
  numeric values, units, and the relationship between minimum and maximum.
- Use separate forecast cache identities and a justified expiration period.
  Preserve offline guarantees and cache path protections.
- Support text and JSON while keeping diagnostics on stderr.
- Add focused mocked tests for valid data, invalid/misaligned arrays, dates,
  units, cache separation, and offline behavior.
- Preserve all existing current-weather behavior and run the relevant quality
  checks against the final change.

Start with a written plan and a synthetic response contract. Implement a small
vertical slice, then add validation and cache integration. Do not copy a completed
solution without being able to explain its choices.

Evidence to retain: your design notes, a meaningful commit, actual check results,
an example command/output, and a short explanation of one bug you found or one
tradeoff you chose. This evidence supports verification of independent practice;
the existence of this checklist does not complete it.

## Interview and walkthrough questions

1. Why can HTTP 200 still be an application failure?
2. What can happen if city text is concatenated directly into a URL?
3. Why must certificate verification remain enabled?
4. Which failure classes are retried, and why is the total attempt count bounded?
5. What does `Retry-After` mean, and why must a client not retry before a long
   requested delay simply because it has a short backoff cap?
6. What is the difference between an HTTP timeout and provider-data freshness?
7. Why is `isinstance(True, int)` relevant to API validation?
8. Which request parameters belong in a cache key?
9. Why should a future retrieval timestamp be rejected?
10. What does atomic replacement protect against, and what concurrency problems
    does it leave unsolved?
11. How would you prove offline mode makes zero requests?
12. How do separate stdout and stderr streams help another program consume JSON?
13. Why should cached results keep their original timestamps?
14. Why is a fixture-backed demonstration different evidence from a live smoke test?
15. What is the difference between application implementation and your personal
    learning completion?

## Personal learning record

| Activity | Current status | Evidence required |
| --- | --- | --- |
| Documentation reviewed | Pending | Your dated notes and explanations |
| Personal code walkthrough | Pending | Your trace of inputs, requests, validation, caching, and output |
| Independent change | Pending | Your implementation and verified checks for the forecast challenge |

Do not update portfolio learning flags until the corresponding activity has
actually been verified. Project 005 can be **Implemented** after verified
implementation, tests, and publication while all three learning activities remain
pending.
