"""One report mapping feeds both text and JSON views."""

import json
from dataclasses import asdict

from weather_cli.service import Report, location_label

ATTRIBUTION = {
    "weather": "Open-Meteo — https://open-meteo.com/",
    "license": "CC BY 4.0 — https://creativecommons.org/licenses/by/4.0/",
    "geocoding": "GeoNames — https://www.geonames.org/",
    "changes": "Selected fields, normalized UTC timestamps and formatted descriptions.",
}


def report_dict(report: Report) -> dict:
    return {
        "location": asdict(report.location),
        "weather": asdict(report.weather),
        "units": {
            "system": report.units,
            "temperature": "°C" if report.units == "metric" else "°F",
            "wind_speed": "km/h" if report.units == "metric" else "mph",
            "relative_humidity": "%",
        },
        "retrieved_at": report.retrieved_at.isoformat(),
        "source": report.source,
        "location_source": report.location_source,
        "data_kind": (
            "model-derived current conditions; not direct station observations"
        ),
        "attribution": ATTRIBUTION,
    }


def render(report: Report, output_format: str) -> str:
    data = report_dict(report)
    if output_format == "json":
        return json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    weather, units = data["weather"], data["units"]
    return "\n".join(
        [
            f"Location: {location_label(report.location)} "
            f"({report.location.latitude}, {report.location.longitude})",
            f"Conditions: {weather['condition']} (code {weather['weather_code']})",
            f"Temperature: {weather['temperature']:g} {units['temperature']}",
            f"Feels like: {weather['apparent_temperature']:g} {units['temperature']}",
            f"Relative humidity: {weather['relative_humidity']:g}%",
            f"Wind: {weather['wind_speed']:g} {units['wind_speed']}",
            f"Weather valid at: {weather['valid_at']}",
            f"Retrieved at: {data['retrieved_at']}",
            f"Source: {report.source}; location: {report.location_source}; "
            f"units: {report.units}",
            f"Data: {data['data_kind']}",
            *[f"Attribution ({key}): {value}" for key, value in ATTRIBUTION.items()],
        ]
    )
