import json
import subprocess
import sys
from copy import deepcopy
from datetime import timedelta

import pytest
from conftest import GEO, NOW, WEATHER

from weather_cli.cache import Cache, CacheError
from weather_cli.cli import main
from weather_cli.client import GEOCODING_URL, WEATHER_URL
from weather_cli.models import WeatherError
from weather_cli.reporting import render, report_dict
from weather_cli.service import WeatherService, geocoding_params


class FakeClient:
    def __init__(self, geo=None, weather=None):
        self.geo = deepcopy(GEO if geo is None else geo)
        self.weather = deepcopy(WEATHER if weather is None else weather)
        self.calls = []

    def get(self, endpoint, params):
        self.calls.append((endpoint, params))
        return deepcopy(self.geo if endpoint == GEOCODING_URL else self.weather)


def service(client=None, cache=None, clock=lambda: NOW):
    return WeatherService(client or FakeClient(), cache, clock)


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"city": "Nairobi", "lat": 1, "lon": 2},
        {"lat": 1},
        {"lon": 2},
        {"lat": 1, "lon": 2, "country": "KE"},
        {"lat": 1, "lon": 2, "select": 1},
        {"city": ""},
        {"city": "A" * 201},
        {"city": "x\x1b"},
        {"city": "Nairobi", "country": "K"},
        {"city": "Nairobi", "select": 0},
        {"city": "Nairobi", "select": True},
        {"city": "Nairobi", "units": "kelvin"},
        {"lat": float("nan"), "lon": 2},
        {"lat": 91, "lon": 2},
        {"lat": 1, "lon": 181},
        {"city": "Nairobi", "offline": True},
    ],
)
def test_invalid_location_before_network(kwargs):
    client = FakeClient()
    with pytest.raises(WeatherError):
        service(client).current(**kwargs)
    assert client.calls == []


def test_city_query_and_report():
    client = FakeClient()
    result = service(client).current(city=" Nairobi ", country="ke")
    assert client.calls[0] == (GEOCODING_URL, geocoding_params("Nairobi", "KE"))
    assert result.location.name == "Nairobi"
    assert result.source == "live"
    assert result.retrieved_at == NOW
    assert client.calls[1][0] == WEATHER_URL
    assert client.calls[1][1]["timezone"] == "GMT"


def test_ambiguity_requires_selection():
    geo = {"results": [*GEO["results"], {**GEO["results"][0], "name": "Nairobi East"}]}
    client = FakeClient(geo=geo)
    with pytest.raises(
        WeatherError, match=r"(?s)Ambiguous.*1\. Nairobi.*2\. Nairobi East"
    ):
        service(client).current(city="Nairobi")
    assert len(client.calls) == 1
    assert (
        service(client).current(city="Nairobi", select=2).location.name
        == "Nairobi East"
    )
    with pytest.raises(WeatherError, match="between 1 and 2"):
        service(client).current(city="Nairobi", select=3)


@pytest.mark.parametrize(
    "geo,match",
    [
        ({}, "No locations"),
        ({"results": []}, "No locations"),
        ({"results": [{**GEO["results"][0], "country_code": "US"}]}, "outside"),
    ],
)
def test_missing_or_wrong_country(geo, match):
    with pytest.raises(WeatherError, match=match):
        service(FakeClient(geo=geo)).current(city="Nairobi", country="KE")


def test_optional_geocoding_fields():
    geo = {"results": [{"name": "Place", "latitude": 0, "longitude": 0}]}
    result = service(FakeClient(geo=geo)).current(city="Place", country="KE")
    assert result.location.country is None
    assert "Place (0" in render(result, "text")


def test_imperial_report_consistency():
    weather = deepcopy(WEATHER)
    weather["current_units"].update(
        temperature_2m="°F", apparent_temperature="°F", wind_speed_10m="mp/h"
    )
    result = service(FakeClient(weather=weather)).current(
        lat=1, lon=2, units="imperial"
    )
    data = json.loads(render(result, "json"))
    text = render(result, "text")
    assert data == report_dict(result)
    assert data["units"]["wind_speed"] == "mph"
    assert str(data["weather"]["temperature"]) in text
    assert data["weather"]["valid_at"] in text
    assert "°F" in text and "mph" in text and "not direct station" in text


def test_cache_offline_zero_requests_and_expiration(tmp_path):
    client = FakeClient()
    now = [NOW]
    cache = Cache(tmp_path, clock=lambda: now[0])
    app = service(client, cache, clock=lambda: now[0])
    first = app.current(city="Nairobi", country="KE")
    assert first.source == "live" and len(client.calls) == 2
    client.calls.clear()
    result = app.current(city="Nairobi", country="KE", offline=True)
    assert result.source == "cache" and result.location_source == "cache"
    assert result.retrieved_at == first.retrieved_at and client.calls == []
    now[0] += timedelta(minutes=10)
    with pytest.raises(CacheError, match="[Ee]xpired"):
        app.current(city="Nairobi", country="KE", offline=True)
    assert client.calls == []
    assert app.current(city="Nairobi", country="KE").source == "live"
    assert len(client.calls) == 1


def test_cache_missing_units_separate(tmp_path):
    client = FakeClient()
    app = service(client, Cache(tmp_path, clock=lambda: NOW))
    app.current(lat=1, lon=2)
    client.calls.clear()
    with pytest.raises(CacheError):
        app.current(lat=1, lon=2, units="imperial", offline=True)
    assert client.calls == []


@pytest.mark.parametrize("timestamp", ["2026-11-30T15:00", "2026-12-01T16:00"])
def test_not_current_rejected_before_cache(tmp_path, timestamp):
    weather = deepcopy(WEATHER)
    weather["current"]["time"] = timestamp
    with pytest.raises(WeatherError, match="not current"):
        service(FakeClient(weather=weather), Cache(tmp_path)).current(lat=1, lon=2)
    assert list(tmp_path.iterdir()) == []


def test_cached_schema_revalidated(tmp_path):
    from weather_cli.models import Location
    from weather_cli.service import weather_params

    cache = Cache(tmp_path, clock=lambda: NOW)
    cache.put(
        WEATHER_URL,
        weather_params(Location("Coordinates", 1.0, 2.0), "metric"),
        {},
        NOW,
    )
    client = FakeClient()
    with pytest.raises(WeatherError):
        service(client, cache).current(lat=1, lon=2, offline=True)
    assert client.calls == []


def test_cli_json_and_error_streams(capsys):
    assert (
        main(["current", "--city", "Nairobi", "--format", "json"], service=service())
        == 0
    )
    out, err = capsys.readouterr()
    assert json.loads(out)["source"] == "live" and err == ""
    assert main(["current", "--format", "json"], service=service()) == 1
    out, err = capsys.readouterr()
    assert out == "" and "exactly one" in err


def test_cli_actual_offline_missing(tmp_path, capsys):
    assert (
        main(
            [
                "current",
                "--lat",
                "1",
                "--lon",
                "2",
                "--cache-dir",
                str(tmp_path),
                "--offline",
            ]
        )
        == 1
    )
    assert capsys.readouterr().out == ""
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "args,code",
    [
        (["--help"], 0),
        (["--version"], 0),
        ([], 2),
        (["current", "--units", "bad"], 2),
        (["current", "--select", "foo"], 2),
    ],
)
def test_parser_exit(args, code):
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == code


def test_installed_entrypoints():
    from pathlib import Path

    console = Path(sys.executable).parent / "weather-cli"
    for command in [[str(console)], [sys.executable, "-m", "weather_cli"]]:
        result = subprocess.run(
            [*command, "--version"], capture_output=True, text=True, check=True
        )
        assert result.stdout.strip() == "weather-cli 1.0.0"
