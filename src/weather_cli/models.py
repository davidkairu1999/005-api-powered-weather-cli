"""Validated provider contracts; no network or filesystem access."""

import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime


class WeatherError(Exception):
    """A safe, actionable error for the CLI to report without a traceback."""


@dataclass(frozen=True)
class Location:
    name: str
    latitude: float
    longitude: float
    region: str | None = None
    country: str | None = None
    country_code: str | None = None


@dataclass(frozen=True)
class Weather:
    temperature: float
    apparent_temperature: float
    relative_humidity: float
    wind_speed: float
    weather_code: int
    condition: str
    valid_at: str


# ISO 3166-1 alpha-2 codes. Input normalization is independent of the network.
COUNTRY_CODES = frozenset(
    "AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL "
    "BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV "
    "CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD "
    "GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM "
    "IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK "
    "LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW "
    "MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR "
    "PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS "
    "ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY "
    "UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW".split()
)

CONDITIONS = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Slight or moderate thunderstorm",
    96: "Thunderstorm with slight hail",
    97: "Heavy thunderstorm",
    99: "Thunderstorm with heavy hail",
}


def _number(value: object, label: str, low: float, high: float) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not low <= value <= high
        or not math.isfinite(value)
    ):
        raise WeatherError(f"{label} must be a finite number between {low} and {high}.")
    return float(value)


def validate_coordinates(latitude: object, longitude: object) -> tuple[float, float]:
    return (
        _number(latitude, "Latitude", -90, 90),
        _number(longitude, "Longitude", -180, 180),
    )


def validate_city(city: object) -> str:
    if not isinstance(city, str):
        raise WeatherError("City must be a nonempty string of at most 100 characters.")
    city = city.strip()
    if not 1 <= len(city) <= 100 or not city.isprintable():
        raise WeatherError("City must contain 1–100 printable characters.")
    return city


def validate_country(country: object) -> str:
    if not isinstance(country, str) or country.upper() not in COUNTRY_CODES:
        raise WeatherError(
            "Country must be an assigned two-letter ISO country code, e.g. US or KE."
        )
    return country.upper()


def _optional_text(value: object, label: str) -> str | None:
    if value is None:
        return None
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 200
        or not value.isprintable()
    ):
        raise WeatherError(f"Invalid geocoding {label}.")
    return value.strip()


def validate_geocoding(data: object) -> list[Location]:
    if not isinstance(data, dict) or data.get("error"):
        raise WeatherError("Invalid geocoding response.")
    results = data.get("results", [])
    if not isinstance(results, list) or len(results) > 100:
        raise WeatherError("Invalid geocoding results list.")
    locations = []
    for result in results:
        if not isinstance(result, dict):
            raise WeatherError("Invalid geocoding result.")
        lat, lon = validate_coordinates(result.get("latitude"), result.get("longitude"))
        country_code = result.get("country_code")
        locations.append(
            Location(
                name=validate_city(result.get("name")),
                latitude=lat,
                longitude=lon,
                region=_optional_text(result.get("admin1"), "region"),
                country=_optional_text(result.get("country"), "country"),
                country_code=validate_country(country_code)
                if country_code is not None
                else None,
            )
        )
    return locations


def expected_units(units: str) -> dict[str, str]:
    if units not in {"metric", "imperial"}:
        raise WeatherError("Units must be metric or imperial.")
    temperature = "°C" if units == "metric" else "°F"
    return {
        "time": "iso8601",
        "interval": "seconds",
        "temperature_2m": temperature,
        "relative_humidity_2m": "%",
        "apparent_temperature": temperature,
        "wind_speed_10m": "km/h" if units == "metric" else "mp/h",
        "weather_code": "wmo code",
    }


def parse_timestamp(value: object) -> datetime:
    """Parse an explicitly UTC ISO datetime; reject dates and ambiguous local times."""
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|\+00:00)", value
    ):
        raise WeatherError("Timestamp must be an ISO 8601 UTC datetime.")
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except ValueError as exc:
        raise WeatherError(
            "Timestamp contains an invalid calendar date or time."
        ) from exc


def validate_weather(data: object, units: str) -> Weather:
    required_units = expected_units(units)
    if not isinstance(data, dict) or data.get("error"):
        raise WeatherError("Invalid weather response.")
    validate_coordinates(data.get("latitude"), data.get("longitude"))
    offset = data.get("utc_offset_seconds")
    if type(offset) is not int or offset != 0:
        raise WeatherError("Weather response must use UTC (utc_offset_seconds=0).")
    current = data.get("current")
    actual_units = data.get("current_units")
    if not isinstance(current, dict) or not isinstance(actual_units, dict):
        raise WeatherError("Weather response is missing current data or units.")
    for variable, unit in required_units.items():
        if actual_units.get(variable) != unit:
            raise WeatherError(
                f"Unexpected provider unit for {variable}; expected {unit}."
            )
    timestamp = current.get("time")
    if isinstance(timestamp, str) and re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?", timestamp
    ):
        timestamp += (
            "Z"  # UTC offset was verified before interpreting provider-local time.
        )
    valid_at = parse_timestamp(timestamp).isoformat()
    interval = current.get("interval")
    if type(interval) is not int or not 1 <= interval <= 86400:
        raise WeatherError(
            "Current-weather interval must be an integer from 1 to 86400 seconds."
        )
    code = current.get("weather_code")
    if type(code) is not int or not 0 <= code <= 99:
        raise WeatherError("Weather code must be an integer between 0 and 99.")
    tmin, tmax = (-150, 100) if units == "metric" else (-238, 212)
    amin, amax = (-200, 150) if units == "metric" else (-328, 302)
    return Weather(
        temperature=_number(current.get("temperature_2m"), "Temperature", tmin, tmax),
        apparent_temperature=_number(
            current.get("apparent_temperature"), "Apparent temperature", amin, amax
        ),
        relative_humidity=_number(
            current.get("relative_humidity_2m"), "Relative humidity", 0, 100
        ),
        wind_speed=_number(
            current.get("wind_speed_10m"),
            "Wind speed",
            0,
            500 if units == "metric" else 311,
        ),
        weather_code=code,
        condition=CONDITIONS.get(code, "Unknown weather code"),
        valid_at=valid_at,
    )
