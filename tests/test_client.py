"""Transport is replaced completely; tests never reach the public provider."""

import errno
import http.client
import socket
import ssl
from datetime import UTC, datetime
from email.message import Message
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import pytest

from weather_cli.client import (
    GEOCODING_URL,
    MAX_RESPONSE_BYTES,
    WEATHER_URL,
    JsonClient,
    NoRedirects,
)
from weather_cli.models import WeatherError


class StubTransport:
    def __init__(self, *results):
        self.results = iter(results)
        self.calls = []

    def __call__(self, request, timeout):
        self.calls.append((request, timeout))
        result = next(self.results)
        if isinstance(result, Exception):
            raise result
        return BytesIO(result)


def http_error(status, retry_after=None):
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return HTTPError(WEATHER_URL, status, "synthetic", headers, BytesIO(b""))


def test_encoded_query_and_bounded_timeout():
    transport = StubTransport(b'{"results": []}')
    assert JsonClient(opener=transport).get(
        GEOCODING_URL, {"name": "São Paulo & east", "countryCode": "BR"}
    ) == {"results": []}
    request, timeout = transport.calls[0]
    assert timeout == 10
    assert request.full_url.startswith(GEOCODING_URL + "?")
    assert parse_qs(urlsplit(request.full_url).query) == {
        "name": ["São Paulo & east"],
        "countryCode": ["BR"],
    }
    assert request.get_header("Accept") == "application/json"


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://api.open-meteo.com/v1/forecast",
        "https://evil.example/",
        WEATHER_URL + "?extra=1",
    ],
)
def test_fixed_endpoints(endpoint):
    transport = StubTransport()
    with pytest.raises(WeatherError, match="fixed"):
        JsonClient(opener=transport).get(endpoint, {})
    assert not transport.calls


def test_redirect_handler_refuses_following():
    assert (
        NoRedirects().redirect_request(
            None, None, 302, "redirect", {}, "https://evil.example"
        )
        is None
    )
    transport = StubTransport(http_error(302))
    with pytest.raises(WeatherError, match="redirect refused"):
        JsonClient(opener=transport).get(WEATHER_URL, {})
    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    "failure",
    [
        TimeoutError(),
        URLError(TimeoutError()),
        ConnectionResetError(),
        URLError(socket.gaierror(socket.EAI_AGAIN, "try again")),
        OSError(errno.ENETUNREACH, "unreachable"),
        http.client.IncompleteRead(b"partial"),
    ],
)
def test_transient_network_retried_once(failure):
    transport = StubTransport(failure, b"{}")
    sleeps = []
    assert (
        JsonClient(opener=transport, sleeper=sleeps.append).get(WEATHER_URL, {}) == {}
    )
    assert len(transport.calls) == 2
    assert sleeps == [0.25]


def test_exhausted_timeout():
    transport = StubTransport(TimeoutError(), TimeoutError())
    sleeps = []
    with pytest.raises(WeatherError, match="timed out"):
        JsonClient(opener=transport, sleeper=sleeps.append).get(WEATHER_URL, {})
    assert len(transport.calls) == 2
    assert sleeps == [0.25]


@pytest.mark.parametrize(
    "failure",
    [
        URLError(ssl.SSLCertVerificationError("synthetic certificate error")),
        ssl.SSLError("synthetic TLS error"),
    ],
)
def test_certificate_errors_not_retried(failure):
    transport = StubTransport(failure)
    with pytest.raises(WeatherError, match="TLS"):
        JsonClient(opener=transport).get(WEATHER_URL, {})
    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    "failure",
    [
        URLError(socket.gaierror(socket.EAI_NONAME, "not found")),
        URLError("unknown error"),
        OSError(errno.EACCES, "denied"),
    ],
)
def test_permanent_network_errors_not_retried(failure):
    transport = StubTransport(failure)
    with pytest.raises(WeatherError, match="Network"):
        JsonClient(opener=transport).get(WEATHER_URL, {})
    assert len(transport.calls) == 1


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_transient_http_retried(status):
    transport = StubTransport(http_error(status), b"{}")
    sleeps = []
    assert (
        JsonClient(opener=transport, sleeper=sleeps.append).get(WEATHER_URL, {}) == {}
    )
    assert sleeps == [0.25]
    assert len(transport.calls) == 2


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422, 501, 505])
def test_permanent_http_not_retried(status):
    transport = StubTransport(http_error(status))
    with pytest.raises(WeatherError, match=f"HTTP {status}"):
        JsonClient(opener=transport).get(WEATHER_URL, {})
    assert len(transport.calls) == 1


def test_exhausted_http():
    transport = StubTransport(http_error(503), http_error(503))
    sleeps = []
    with pytest.raises(WeatherError, match="HTTP 503"):
        JsonClient(opener=transport, sleeper=sleeps.append).get(WEATHER_URL, {})
    assert len(transport.calls) == 2
    assert sleeps == [0.25]


@pytest.mark.parametrize(
    "value,expected",
    [
        ("2", 2),
        ("0", 0),
        ("5", 5),
        ("Tue, 01 Dec 2026 12:00:03 GMT", 3),
        ("Tue, 01 Dec 2026 11:00:00 GMT", 0),
    ],
)
def test_retry_after(value, expected):
    transport = StubTransport(http_error(429, value), b"{}")
    sleeps = []
    client = JsonClient(
        opener=transport,
        sleeper=sleeps.append,
        clock=lambda: datetime(2026, 12, 1, 12, tzinfo=UTC),
    )
    client.get(WEATHER_URL, {})
    assert sleeps == [expected]


@pytest.mark.parametrize("value", ["6", "999999999", "Tue, 01 Dec 2026 13:00:00 GMT"])
def test_long_retry_after_stops_without_sleep(value):
    transport = StubTransport(http_error(429, value))
    sleeps = []
    client = JsonClient(
        opener=transport,
        sleeper=sleeps.append,
        clock=lambda: datetime(2026, 12, 1, 12, tzinfo=UTC),
    )
    with pytest.raises(WeatherError, match="longer than 5"):
        client.get(WEATHER_URL, {})
    assert sleeps == []
    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    "value", ["nonsense", "-1", "NaN", "1.5", "Tue, 01 Dec 2026 13:00:00"]
)
def test_invalid_retry_after_stops(value):
    transport = StubTransport(http_error(429, value))
    with pytest.raises(WeatherError, match="invalid Retry-After"):
        JsonClient(opener=transport).get(WEATHER_URL, {})
    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"\xff",
        b'{"x": NaN}',
        b'{"x": Infinity}',
        b'{"x": 1e999}',
        b'{"x":1,"x":2}',
        b"[" * 2000,
    ],
)
def test_malformed_json_not_retried(body):
    transport = StubTransport(body)
    with pytest.raises(WeatherError, match="malformed JSON"):
        JsonClient(opener=transport).get(WEATHER_URL, {})
    assert len(transport.calls) == 1


@pytest.mark.parametrize("body", [b"[]", b"null", b'"text"', b"4"])
def test_nonobject_json_rejected(body):
    with pytest.raises(WeatherError, match="object"):
        JsonClient(opener=StubTransport(body)).get(WEATHER_URL, {})


def test_oversized_response_not_retried():
    transport = StubTransport(b" " * (MAX_RESPONSE_BYTES + 1))
    with pytest.raises(WeatherError, match="256 KiB"):
        JsonClient(opener=transport).get(WEATHER_URL, {})
    assert len(transport.calls) == 1


def test_exact_response_size_boundary():
    body = b"{}" + b" " * (MAX_RESPONSE_BYTES - 2)
    assert JsonClient(opener=StubTransport(body)).get(WEATHER_URL, {}) == {}


@pytest.mark.parametrize(
    "failure",
    [
        http.client.BadStatusLine("synthetic malformed status"),
        http.client.LineTooLong("synthetic response header"),
    ],
)
def test_invalid_http_protocol_not_retried(failure):
    transport = StubTransport(failure)
    sleeps = []
    with pytest.raises(WeatherError, match="invalid HTTP response"):
        JsonClient(opener=transport, sleeper=sleeps.append).get(WEATHER_URL, {})
    assert len(transport.calls) == 1
    assert sleeps == []
