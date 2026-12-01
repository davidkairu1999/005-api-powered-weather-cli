"""Run real installed entry points against synthetic, validated offline records."""

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from weather_cli.cache import Cache
from weather_cli.client import GEOCODING_URL, WEATHER_URL
from weather_cli.models import validate_geocoding, validate_weather
from weather_cli.service import geocoding_params, weather_params


def run_demo(cache_dir: Path) -> str:
    now = datetime.now(UTC)
    geo = {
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
    location = validate_geocoding(geo)[0]
    weather = {
        "latitude": -1.25,
        "longitude": 36.8,
        "utc_offset_seconds": 0,
        "current_units": {
            "time": "iso8601",
            "interval": "seconds",
            "temperature_2m": "°C",
            "apparent_temperature": "°C",
            "relative_humidity_2m": "%",
            "wind_speed_10m": "km/h",
            "weather_code": "wmo code",
        },
        "current": {
            "time": now.replace(second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M"),
            "interval": 900,
            "temperature_2m": 23.5,
            "apparent_temperature": 24.1,
            "relative_humidity_2m": 60,
            "wind_speed_10m": 12.3,
            "weather_code": 2,
        },
    }
    validate_weather(weather, "metric")
    cache = Cache(cache_dir)
    cache.put(GEOCODING_URL, geocoding_params("Nairobi", "KE"), geo, now)
    cache.put(WEATHER_URL, weather_params(location, "metric"), weather, now)
    console = str(Path(sys.executable).parent / "weather-cli")
    args = [
        "current",
        "--city",
        "Nairobi",
        "--country",
        "KE",
        "--cache-dir",
        str(cache_dir),
        "--offline",
    ]
    transcript = [
        "PROJECT 005 — ACTUAL INSTALLED CLI / SYNTHETIC FIXTURE DEMONSTRATION",
        "Weather values are fabricated educational fixtures, NOT live weather.",
        "Timestamps are assigned at demonstration time; no API requests are made.",
        "",
    ]
    outputs = []
    for command, display in [
        ([console, *args], "weather-cli"),
        (
            [sys.executable, "-m", "weather_cli", *args, "--format", "json"],
            "python -m weather_cli",
        ),
    ]:
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        assert result.stderr == ""
        outputs.append(result.stdout)
        flags = " --format json" if display.startswith("python") else ""
        transcript.extend(
            [
                f"$ {display} current --city Nairobi --country KE "
                f"--cache-dir <demo-cache> --offline{flags}",
                result.stdout.rstrip(),
                "",
            ]
        )
    data = json.loads(outputs[1])
    assert data["source"] == "cache" and data["weather"]["temperature"] == 23.5
    assert data["location"]["name"] == "Nairobi"
    assert data["retrieved_at"] in outputs[0]
    transcript.append(
        "Verified: console + module entry points; text/JSON agree; "
        "cached synthetic data."
    )
    return "\n".join(transcript) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    transcript = run_demo(args.cache_dir)
    if args.output:
        args.output.write_text(transcript)
    print(transcript, end="")
