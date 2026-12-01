"""Command parsing and predictable stdout/stderr boundaries."""

import argparse
import sys
from pathlib import Path

from weather_cli import __version__
from weather_cli.cache import Cache
from weather_cli.models import WeatherError
from weather_cli.reporting import render
from weather_cli.service import WeatherService


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="weather-cli",
        description="Explicit-location, model-derived current weather.",
    )
    result.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    commands = result.add_subparsers(dest="command", required=True)
    current = commands.add_parser(
        "current", help="Retrieve current model-derived weather"
    )
    current.add_argument("--city", help="City name; ambiguous matches require --select")
    current.add_argument("--country", help="ISO two-letter country code, e.g. KE")
    current.add_argument("--select", type=int, help="One-based city candidate number")
    current.add_argument("--lat", type=float, help="Explicit latitude (-90 to 90)")
    current.add_argument("--lon", type=float, help="Explicit longitude (-180 to 180)")
    current.add_argument("--units", choices=("metric", "imperial"), default="metric")
    current.add_argument("--format", choices=("text", "json"), default="text")
    current.add_argument(
        "--cache-dir", type=Path, help="Explicit private local cache directory"
    )
    current.add_argument(
        "--offline", action="store_true", help="Use unexpired cache only"
    )
    return result


def main(argv=None, *, service=None) -> int:
    args = parser().parse_args(argv)
    try:
        if service is None:
            service = WeatherService(
                cache=Cache(args.cache_dir) if args.cache_dir else None
            )
        report = service.current(
            city=args.city,
            country=args.country,
            select=args.select,
            lat=args.lat,
            lon=args.lon,
            units=args.units,
            offline=args.offline,
        )
        print(render(report, args.format))
    except (WeatherError, OSError) as error:
        # Keep diagnostics readable while preventing terminal control sequences.
        message = "".join(
            c if c.isprintable() or c == "\n" else "?" for c in str(error)
        )
        print(f"weather-cli: {message}", file=sys.stderr)
        return 1
    return 0
