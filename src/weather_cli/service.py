"""Application operations; clocks, HTTP and cache are replaceable dependencies."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from weather_cli.cache import Cache, CacheExpired, CacheMiss
from weather_cli.client import GEOCODING_URL, WEATHER_URL, JsonClient
from weather_cli.models import (
    Location,
    Weather,
    WeatherError,
    parse_timestamp,
    validate_city,
    validate_coordinates,
    validate_country,
    validate_geocoding,
    validate_weather,
)

CURRENT_VARIABLES = (
    "temperature_2m,relative_humidity_2m,apparent_temperature,"
    "wind_speed_10m,weather_code"
)
GEOCODING_TTL = timedelta(hours=24)
WEATHER_TTL = timedelta(minutes=10)


def utc_now() -> datetime:
    return datetime.now(UTC)


def geocoding_params(city: str, country: str | None = None) -> dict:
    params = {"name": city, "count": 100, "language": "en", "format": "json"}
    if country:
        params["countryCode"] = country
    return params


def weather_params(location: Location, units: str) -> dict:
    return {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "current": CURRENT_VARIABLES,
        "timezone": "GMT",
        "timeformat": "iso8601",
        "temperature_unit": "celsius" if units == "metric" else "fahrenheit",
        "wind_speed_unit": "kmh" if units == "metric" else "mph",
        "forecast_days": 1,
    }


def location_label(location: Location) -> str:
    parts = dict.fromkeys(
        part for part in [location.name, location.region, location.country] if part
    )
    return ", ".join(parts)


@dataclass(frozen=True)
class Report:
    location: Location
    weather: Weather
    units: str
    retrieved_at: datetime
    source: str
    location_source: str


class WeatherService:
    def __init__(
        self,
        client: JsonClient | None = None,
        cache: Cache | None = None,
        clock: Callable[[], datetime] = utc_now,
    ):
        self.client = client if client is not None else JsonClient()
        self.cache = cache
        self.clock = clock

    def _request(self, endpoint, params, ttl, validator, offline):
        if self.cache is not None:
            try:
                data, retrieved_at = self.cache.get(endpoint, params, ttl)
            except (CacheMiss, CacheExpired):
                if offline:
                    raise
            else:
                return validator(data), retrieved_at, "cache"
        if offline:
            raise WeatherError("Offline mode requires an explicit cache directory.")
        data = self.client.get(endpoint, params)
        value = validator(data)
        retrieved_at = self.clock()
        if self.cache is not None:
            self.cache.put(endpoint, params, data, retrieved_at)
        return value, retrieved_at, "live"

    def current(
        self,
        *,
        city=None,
        country=None,
        select=None,
        lat=None,
        lon=None,
        units="metric",
        offline=False,
    ) -> Report:
        if units not in ("metric", "imperial"):
            raise WeatherError("Units must be metric or imperial.")
        if offline and self.cache is None:
            raise WeatherError("Offline mode requires an explicit cache directory.")
        has_coordinates = lat is not None or lon is not None
        if (city is not None) == has_coordinates:
            raise WeatherError(
                "Provide exactly one location: --city OR --lat and --lon."
            )
        if city is None:
            if country is not None or select is not None:
                raise WeatherError("--country and --select require --city.")
            lat, lon = validate_coordinates(lat, lon)
            location = Location("Coordinates", lat, lon)
            location_source = "explicit coordinates"
        else:
            city = validate_city(city)
            country = validate_country(country) if country is not None else None
            if select is not None and (type(select) is not int or select < 1):
                raise WeatherError("--select must be a positive candidate number.")
            candidates, _, location_source = self._request(
                GEOCODING_URL,
                geocoding_params(city, country),
                GEOCODING_TTL,
                validate_geocoding,
                offline,
            )
            if not candidates:
                raise WeatherError(
                    "No locations found. Try a different city or coordinates."
                )
            if country and any(
                c.country_code is not None and c.country_code != country
                for c in candidates
            ):
                raise WeatherError(
                    "Provider returned a location outside the requested country."
                )
            if select is None and len(candidates) > 1:
                choices = "\n".join(
                    f"  {i}. {location_label(c)} ({c.latitude}, {c.longitude})"
                    for i, c in enumerate(candidates, 1)
                )
                raise WeatherError(
                    "Ambiguous city. Choose --select NUMBER or use coordinates.\n"
                    + choices
                )
            if select is not None and select > len(candidates):
                raise WeatherError(f"--select must be between 1 and {len(candidates)}.")
            location = candidates[(select or 1) - 1]

        def validate_current(data):
            value = validate_weather(data, units)
            # Bound what this application calls 'current', independently of cache age.
            delta = self.clock() - parse_timestamp(value.valid_at)
            if delta < -timedelta(minutes=15) or delta > timedelta(hours=2):
                raise WeatherError("Provider weather-valid timestamp is not current.")
            return value

        weather, retrieved_at, source = self._request(
            WEATHER_URL,
            weather_params(location, units),
            WEATHER_TTL,
            validate_current,
            offline,
        )
        return Report(location, weather, units, retrieved_at, source, location_source)
