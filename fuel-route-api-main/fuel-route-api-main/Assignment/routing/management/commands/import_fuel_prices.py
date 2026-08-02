import csv
import io
import re
import urllib.request
import zipfile
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from routing.models import FuelStation

US_STATES = frozenset(
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS "
    "MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split()
)
CENSUS_FILES = {
    "places": "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_place_national.zip",
    "subdivisions": "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_cousubs_national.zip",
}
ALIASES = {
    "external_id": ("opis truckstop id", "truckstop id", "station id", "id"),
    "name": ("truckstop name", "station name", "name"),
    "address": ("address", "street address", "street"),
    "city": ("city",),
    "state": ("state", "state code"),
    "price": ("retail price", "price", "fuel price", "price per gallon"),
    "latitude": ("latitude", "lat"),
    "longitude": ("longitude", "lon", "lng", "long"),
}
PLACE_SUFFIXES = re.compile(
    r"\s+(CITY|TOWN|VILLAGE|BOROUGH|CDP|MUNICIPALITY|TOWNSHIP|PLANTATION|DISTRICT|PRECINCT|UT)$"
)


def normalize_header(value):
    return re.sub(r"[^a-z0-9]+", " ", value.strip().lower()).strip()


def normalize_place(value):
    cleaned = re.sub(r"[^A-Z0-9]+", " ", value.strip().upper()).strip()
    return PLACE_SUFFIXES.sub("", cleaned).strip()


def ensure_census_file(cache_dir, label, url, stdout):
    target = cache_dir / Path(url).name
    if not target.exists():
        cache_dir.mkdir(parents=True, exist_ok=True)
        stdout.write(f"Downloading public Census {label} reference...")
        request = urllib.request.Request(url, headers={"User-Agent": "fuel-route-assignment/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=120) as response, target.open("wb") as output:
                output.write(response.read())
        except (OSError, urllib.error.URLError) as exc:
            raise CommandError(f"Could not download Census {label} reference: {exc}") from exc
    return target


def load_place_coordinates(cache_dir, stdout):
    """Build a local city/state lookup; no assignment data leaves the machine."""
    by_state = {}
    for label, url in CENSUS_FILES.items():
        archive = ensure_census_file(cache_dir, label, url, stdout)
        try:
            with zipfile.ZipFile(archive) as bundle:
                text_name = next(name for name in bundle.namelist() if name.lower().endswith(".txt"))
                with bundle.open(text_name) as raw:
                    reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"), delimiter="|")
                    for row in reader:
                        state = row["USPS"].strip().upper()
                        name = normalize_place(row["NAME"])
                        key = (state, name)
                        # Incorporated places take precedence over subdivisions.
                        if key not in by_state:
                            by_state[key] = (float(row["INTPTLAT"]), float(row["INTPTLONG"]))
        except (OSError, zipfile.BadZipFile, KeyError, StopIteration, ValueError) as exc:
            raise CommandError(f"Invalid Census {label} reference: {exc}") from exc
    return by_state


def find_coordinates(state, city, places, names_by_state):
    normalized_city = normalize_place(city)
    exact = places.get((state, normalized_city))
    if exact:
        return exact
    # Handles source abbreviations such as "Haines" for "Haines City" only
    # when there is exactly one unambiguous prefix match in that state.
    matches = [
        name for name in names_by_state.get(state, ())
        if name.startswith(normalized_city + " ") or normalized_city.startswith(name + " ")
    ]
    if len(matches) == 1:
        return places[(state, matches[0])]
    return None


class Command(BaseCommand):
    help = "Import the assignment CSV, retaining US stations and locally resolving city coordinates."

    def add_arguments(self, parser):
        parser.add_argument("csv_path", type=Path)
        parser.add_argument("--replace", action="store_true", help="Replace all existing fuel stations.")
        parser.add_argument(
            "--geocode", action="store_true",
            help="Accepted for backward compatibility; missing coordinates are resolved locally from Census files.",
        )

    def handle(self, *args, **options):
        path = options["csv_path"]
        if not path.is_file():
            raise CommandError(f"CSV file does not exist: {path}")

        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            headers = {normalize_header(header): header for header in (reader.fieldnames or [])}
            columns = {
                field: next((headers[name] for name in aliases if name in headers), None)
                for field, aliases in ALIASES.items()
            }
            missing = [field for field in ("external_id", "name", "city", "state", "price") if not columns[field]]
            if missing:
                raise CommandError(f"CSV is missing required columns: {', '.join(missing)}")

            raw_count = non_us_count = duplicate_count = 0
            # OPIS ID identifies a physical station. When the source repeats an
            # ID at several prices, retain the lowest price for cost optimization.
            records = {}
            for row_number, row in enumerate(reader, start=2):
                raw_count += 1
                state = row[columns["state"]].strip().upper()
                if state not in US_STATES:
                    non_us_count += 1
                    continue
                try:
                    station_id = row[columns["external_id"]].strip()
                    price = float(row[columns["price"]].replace("$", "").strip())
                    if not station_id or price <= 0:
                        raise ValueError("blank station ID or non-positive price")
                    record = {
                        "external_id": station_id,
                        "name": row[columns["name"]].strip(),
                        "address": row[columns["address"]].strip() if columns["address"] else "",
                        "city": row[columns["city"]].strip(),
                        "state": state,
                        "price_per_gallon": price,
                        "latitude": float(row[columns["latitude"]]) if columns["latitude"] and row[columns["latitude"]].strip() else None,
                        "longitude": float(row[columns["longitude"]]) if columns["longitude"] and row[columns["longitude"]].strip() else None,
                    }
                except (ValueError, TypeError) as exc:
                    raise CommandError(f"Invalid data on CSV row {row_number}: {exc}") from exc
                existing = records.get(station_id)
                if existing:
                    duplicate_count += 1
                if existing is None or price < existing["price_per_gallon"]:
                    records[station_id] = record

        unresolved = [record for record in records.values() if record["latitude"] is None or record["longitude"] is None]
        if unresolved:
            cache_dir = Path(__file__).resolve().parents[3] / "data" / ".cache"
            places = load_place_coordinates(cache_dir, self.stdout)
            names_by_state = {}
            for state, name in places:
                names_by_state.setdefault(state, []).append(name)
            for record in unresolved:
                coordinates = find_coordinates(record["state"], record["city"], places, names_by_state)
                if coordinates:
                    record["latitude"], record["longitude"] = coordinates

        unmatched = [record for record in records.values() if record["latitude"] is None or record["longitude"] is None]
        if unmatched:
            self.stdout.write(self.style.WARNING(f"Skipped {len(unmatched)} stations without an unambiguous US city match."))

        with transaction.atomic():
            if options["replace"]:
                FuelStation.objects.all().delete()
            created = updated = 0
            for record in records.values():
                if record["latitude"] is None or record["longitude"] is None:
                    continue
                station_id = record.pop("external_id")
                _, was_created = FuelStation.objects.update_or_create(external_id=station_id, defaults=record)
                created += int(was_created)
                updated += int(not was_created)

        self.stdout.write(
            self.style.SUCCESS(
                f"Read {raw_count} rows: imported {created} new and {updated} updated US stations; "
                f"filtered {non_us_count} non-US rows and collapsed {duplicate_count} duplicate price rows."
            )
        )
