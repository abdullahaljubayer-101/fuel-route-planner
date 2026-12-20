"""Rebuild data/stops.csv: clean the fuel list and place every stop on the map, offline."""

from argparse import ArgumentParser
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand

from routeplanner.stopdata import sources
from routeplanner.stopdata.boundary import build_boundary
from routeplanner.stopdata.build import build, write_places, write_report, write_stops


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser: ArgumentParser) -> None:
        data_dir = Path(settings.BASE_DIR) / "data"
        parser.add_argument(
            "--fuel-csv", type=Path, default=data_dir / "fuel-prices-for-be-assessment.csv"
        )
        parser.add_argument("--raw-dir", type=Path, default=data_dir / "raw")
        parser.add_argument("--out", type=Path, default=settings.STOPS_FILE)
        parser.add_argument("--report", type=Path, default=data_dir / "stops_report.json")
        parser.add_argument("--places-out", type=Path, default=settings.PLACES_FILE)
        parser.add_argument("--boundary-out", type=Path, default=settings.US_BOUNDARY_FILE)
        parser.add_argument(
            "--duplicate-rule",
            choices=["median", "mean", "min", "max", "first", "last"],
            default="median",
            help="Which price to keep when an OPIS ID has several rows (default: median).",
        )
        parser.add_argument(
            "--skip-download", action="store_true", help="Use the files already in --raw-dir."
        )
        parser.add_argument("--force-download", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:  # noqa: ANN401 (Django signature)
        raw_dir: Path = options["raw_dir"]
        if not options["skip_download"]:
            sources.download_all(raw_dir, settings.HTTP_USER_AGENT, force=options["force_download"])
        result = build(options["fuel_csv"], raw_dir, options["duplicate_rule"])
        write_stops(result.stops, options["out"])
        write_places(result.census_places, options["places_out"])
        write_report(result.report, result.stops, options["report"])
        points = build_boundary(raw_dir / sources.US_OUTLINE.filename, options["boundary_out"])
        self.stdout.write(f"Wrote the US outline ({points} points) to {options['boundary_out']}.")
        counts = ", ".join(f"{k}: {v}" for k, v in result.report.precision.most_common())
        self.stdout.write(
            self.style.SUCCESS(f"Wrote {len(result.stops)} stops to {options['out']} ({counts}).")
        )
