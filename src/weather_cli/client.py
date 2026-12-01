"""Small bounded HTTPS transport for the two fixed Open-Meteo endpoints."""

import errno
import http.client
import json
import math
import socket
import ssl
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .models import WeatherError

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
MAX_RESPONSE_BYTES = 256 * 1024
TIMEOUT_SECONDS = 10
MAX_RETRY_DELAY = 5
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class NoRedirects(HTTPRedirectHandler):
    """Refuse all redirects, including redirects away from the trusted hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _utc_now():
    return datetime.now(UTC)


def _reject_constant(value):
    raise ValueError(f"Invalid JSON number: {value}")


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Nonfinite JSON number.")
    return number


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object field.")
        result[key] = value
    return result


def _transient(reason):
    if isinstance(reason, ssl.SSLError):
        return False
    if isinstance(reason, (TimeoutError, ConnectionError, http.client.IncompleteRead)):
        return True
    if isinstance(reason, socket.gaierror):
        return reason.errno == socket.EAI_AGAIN
    return isinstance(reason, OSError) and reason.errno in {
        errno.ETIMEDOUT,
        errno.ECONNRESET,
        errno.ECONNREFUSED,
        errno.ENETUNREACH,
        errno.EHOSTUNREACH,
    }


class JsonClient:
    def __init__(self, opener=None, sleeper=time.sleep, clock=_utc_now):
        self.opener = opener if opener is not None else build_opener(NoRedirects()).open
        self.sleeper = sleeper
        self.clock = clock

    def _retry_delay(self, headers):
        value = headers.get("Retry-After") if headers is not None else None
        delay = 0.25
        if value is not None:
            try:
                if value.isascii() and value.isdigit():
                    delay = int(value)
                else:
                    retry_at = parsedate_to_datetime(value)
                    if retry_at.tzinfo is None:
                        raise ValueError("Retry-After date lacks timezone.")
                    delay = max(0, (retry_at - self.clock()).total_seconds())
            except (TypeError, ValueError, OverflowError):
                raise WeatherError(
                    "Provider sent an invalid Retry-After; retry later."
                ) from None
        if delay > MAX_RETRY_DELAY:
            raise WeatherError(
                "Provider requested a retry delay longer than 5 seconds; retry later."
            )
        return delay

    def get(self, endpoint: str, params: dict) -> dict:
        if endpoint not in {GEOCODING_URL, WEATHER_URL}:
            raise WeatherError("Only the fixed Open-Meteo HTTPS endpoints are allowed.")
        request = Request(
            endpoint + "?" + urlencode(params),
            headers={
                "Accept": "application/json",
                "User-Agent": "project100-weather-cli/1.0",
            },
        )
        for attempt in range(2):
            try:
                with self.opener(request, timeout=TIMEOUT_SECONDS) as response:
                    body = response.read(MAX_RESPONSE_BYTES + 1)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise WeatherError("Provider response exceeded the 256 KiB limit.")
                try:
                    result = json.loads(
                        body.decode("utf-8"),
                        parse_constant=_reject_constant,
                        parse_float=_finite_float,
                        object_pairs_hook=_unique_object,
                    )
                except (UnicodeError, ValueError, RecursionError):
                    raise WeatherError("Provider returned malformed JSON.") from None
                if not isinstance(result, dict):
                    raise WeatherError("Provider JSON response must be an object.")
                return result
            except HTTPError as exc:
                status, headers = exc.code, exc.headers
                exc.close()
                if status in RETRY_STATUSES and attempt == 0:
                    self.sleeper(self._retry_delay(headers))
                    continue
                if 300 <= status < 400:
                    raise WeatherError(
                        "Provider redirect refused; only fixed endpoints are allowed."
                    ) from None
                raise WeatherError(
                    f"Provider returned HTTP {status}; request failed."
                ) from None
            except (URLError, OSError, http.client.IncompleteRead) as exc:
                reason = exc.reason if isinstance(exc, URLError) else exc
                if _transient(reason) and attempt == 0:
                    self.sleeper(0.25)
                    continue
                if isinstance(reason, ssl.SSLError):
                    raise WeatherError(
                        "TLS certificate/connection verification failed; "
                        "no retry performed."
                    ) from None
                raise WeatherError(
                    "Network request failed or timed out; check connectivity and retry."
                ) from None
            except http.client.HTTPException:
                raise WeatherError(
                    "Provider returned an invalid HTTP response; request failed."
                ) from None
