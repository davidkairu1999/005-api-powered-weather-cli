"""Synthetic API payloads exercise validation without network access."""

import math
from copy import deepcopy
from datetime import UTC, datetime

import pytest

from weather_cli.models import (
    WeatherError,
    expected_units,
    parse_timestamp,
    validate_city,
    validate_coordinates,
    validate_country,
    validate_geocoding,
    validate_weather,
)


def payload(units="metric"):
    return {
        "latitude": 42.375,
        "longitude": -71.0625,
        "utc_offset_seconds": 0,
        "current_units": expected_units(units),
        "current": {
            "time": "2026-12-01T12:00",
            "interval": 900,
            "temperature_2m": 12.5,
            "apparent_temperature": 11,
            "relative_humidity_2m": 50,
            "wind_speed_10m": 8.2,
            "weather_code": 2,
        },
    }


@pytest.mark.parametrize("units", ["metric", "imperial"])
def test_weather_contract(units):
    weather = validate_weather(payload(units), units)
    assert weather.temperature == 12.5
    assert weather.condition == "Partly cloudy"
    assert weather.valid_at == "2026-12-01T12:00:00+00:00"


def test_unit_spelling():
    assert expected_units("imperial")["wind_speed_10m"] == "mp/h"
    with pytest.raises(WeatherError, match="Units"):
        expected_units("kelvin")


@pytest.mark.parametrize(
    "latitude,longitude",
    [
        (math.nan, 0),
        (math.inf, 0),
        (0, -math.inf),
        (91, 0),
        (0, -181),
        (None, 0),
        (0, None),
        ("1", 0),
        (True, 0),
        (10**1000, 0),
    ],
)
def test_invalid_coordinates(latitude, longitude):
    with pytest.raises(WeatherError):
        validate_coordinates(latitude, longitude)


def test_coordinate_boundaries():
    assert validate_coordinates(-90, 180) == (-90.0, 180.0)


@pytest.mark.parametrize("city", [None, "", " ", "a" * 101, "Bad\nCity", "Bad\x1bCity"])
def test_invalid_city(city):
    with pytest.raises(WeatherError):
        validate_city(city)


def test_city_and_country_normalization():
    assert validate_city("  São Paulo ") == "São Paulo"
    assert validate_country("ke") == "KE"


@pytest.mark.parametrize("country", [None, "USA", "U1", "ZZ", " us "])
def test_invalid_country(country):
    with pytest.raises(WeatherError):
        validate_country(country)


def test_geocoding_optional_fields_and_empty_results():
    assert validate_geocoding({}) == []
    assert validate_geocoding({"results": []}) == []
    location = validate_geocoding(
        {"results": [{"name": "Boston", "latitude": 42, "longitude": -71}]}
    )[0]
    assert location.region is None
    assert location.country is None
    assert location.country_code is None
    full = validate_geocoding(
        {
            "results": [
                {
                    "name": "Boston",
                    "latitude": 42,
                    "longitude": -71,
                    "admin1": "Massachusetts",
                    "country": "United States",
                    "country_code": "US",
                }
            ]
        }
    )[0]
    assert full.region == "Massachusetts"
    assert full.country_code == "US"


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"error": True},
        {"results": None},
        {"results": {}},
        {"results": [None]},
        {"results": [{}]},
        {"results": [{}] * 101},
        {
            "results": [
                {"name": "Boston", "latitude": 42, "longitude": -71, "country": 42}
            ]
        },
    ],
)
def test_bad_geocoding(data):
    with pytest.raises(WeatherError):
        validate_geocoding(data)


@pytest.mark.parametrize(
    "value",
    [
        None,
        "2026-12-01",
        "2026-12-01T12:00",
        "2026-12-01T12:00-05:00",
        "2026-02-30T12:00Z",
        "2026-12-01T25:00Z",
        1796120000,
    ],
)
def test_bad_timestamp(value):
    with pytest.raises(WeatherError):
        parse_timestamp(value)


def test_timestamp_offset_and_seconds():
    assert parse_timestamp("2026-12-01T12:00:30+00:00") == datetime(
        2026, 12, 1, 12, 0, 30, tzinfo=UTC
    )
    data = payload()
    data["current"]["time"] = "2026-12-01T12:00:30Z"
    assert validate_weather(data, "metric").valid_at.endswith("30+00:00")


@pytest.mark.parametrize(
    "field,value",
    [
        ("temperature_2m", None),
        ("temperature_2m", math.nan),
        ("temperature_2m", -151),
        ("apparent_temperature", "12"),
        ("apparent_temperature", math.inf),
        ("relative_humidity_2m", 101),
        ("relative_humidity_2m", -1),
        ("wind_speed_10m", -1),
        ("wind_speed_10m", 501),
        ("wind_speed_10m", True),
        ("weather_code", 2.5),
        ("weather_code", True),
        ("weather_code", 100),
        ("interval", None),
        ("interval", 0),
        ("interval", 86401),
        ("interval", True),
        ("time", None),
    ],
)
def test_bad_current_fields(field, value):
    data = payload()
    data["current"][field] = value
    with pytest.raises(WeatherError):
        validate_weather(data, "metric")


@pytest.mark.parametrize("field", list(payload()["current"]))
def test_missing_current_fields(field):
    data = payload()
    del data["current"][field]
    with pytest.raises(WeatherError):
        validate_weather(data, "metric")


@pytest.mark.parametrize("data", [[], {"error": True}, {}])
def test_invalid_weather_object(data):
    with pytest.raises(WeatherError):
        validate_weather(data, "metric")


@pytest.mark.parametrize(
    "field,value",
    [
        ("utc_offset_seconds", None),
        ("utc_offset_seconds", False),
        ("utc_offset_seconds", 3600),
        ("current", None),
        ("current_units", None),
        ("latitude", 91),
    ],
)
def test_bad_weather_metadata(field, value):
    data = payload()
    data[field] = value
    with pytest.raises(WeatherError):
        validate_weather(data, "metric")


def test_unit_validation_and_unknown_code():
    data = payload()
    for field in data["current_units"]:
        bad = deepcopy(data)
        bad["current_units"][field] = "unexpected"
        with pytest.raises(WeatherError, match="unit"):
            validate_weather(bad, "metric")
    data["current"]["weather_code"] = 42
    weather = validate_weather(data, "metric")
    assert weather.weather_code == 42
    assert weather.condition == "Unknown weather code"
