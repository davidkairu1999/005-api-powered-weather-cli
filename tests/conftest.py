from copy import deepcopy
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
GEO = {
    "results": [
        {
            "name": "Nairobi",
            "latitude": -1.2833,
            "longitude": 36.8167,
            "country": "Kenya",
            "country_code": "KE",
            "admin1": "Nairobi County",
        }
    ]
}
WEATHER = {
    "latitude": -1.25,
    "longitude": 36.8,
    "utc_offset_seconds": 0,
    "current_units": {
        "time": "iso8601",
        "interval": "seconds",
        "temperature_2m": "°C",
        "relative_humidity_2m": "%",
        "apparent_temperature": "°C",
        "wind_speed_10m": "km/h",
        "weather_code": "wmo code",
    },
    "current": {
        "time": "2026-12-01T15:00",
        "interval": 900,
        "temperature_2m": 23.5,
        "relative_humidity_2m": 60,
        "apparent_temperature": 24.1,
        "wind_speed_10m": 12.3,
        "weather_code": 2,
    },
}


@pytest.fixture
def weather_data():
    return deepcopy(WEATHER)


@pytest.fixture
def geo_data():
    return deepcopy(GEO)
