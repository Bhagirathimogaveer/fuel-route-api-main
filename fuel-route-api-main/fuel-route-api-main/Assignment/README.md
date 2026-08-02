# Fuel Route API

A Django 6 API that returns an OSRM driving route as GeoJSON, cost-effective fuel stops, and estimated fuel spend for a 500-mile-range vehicle achieving 10 MPG.

## Quick start on Windows

Python 3.12+ is required. These commands do not require PowerShell script activation:

```powershell
cd Assignment
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createcachetable
.\.venv\Scripts\python.exe manage.py import_fuel_prices .\data\fuel-prices-for-be-assessment.csv --replace
.\.venv\Scripts\python.exe manage.py runserver
```

The first real-data import downloads two public US Census Gazetteer archives (about 3 MB total) and caches them under `data/.cache/`. The assignment CSV itself is processed locally and is not uploaded to Census or another geocoder.

## Request

`POST http://127.0.0.1:8000/api/v1/routes/optimize/`

Coordinates are fastest and cause only one cached OSRM route request:

```json
{
  "start": {"latitude": 32.7767, "longitude": -96.7970, "label": "Dallas, TX"},
  "finish": {"latitude": 39.7392, "longitude": -104.9903, "label": "Denver, CO"}
}
```

US place names are also supported. They add up to two cached Nominatim geocoding calls:

```json
{
  "start": "Dallas, TX",
  "finish": "Denver, CO"
}
```

The response includes:

- route distance and estimated drive time;
- ordered, cost-effective fuel stops;
- gallons and estimated total fuel cost;
- a GeoJSON `FeatureCollection` containing the route and stop markers.

## Assignment dataset handling

The supplied file has 8,151 rows but also contains Canadian provinces, repeated OPIS station IDs at different prices, and no coordinates. The importer:

1. retains only the 50 US states and DC;
2. treats OPIS Truckstop ID as the station identity;
3. keeps the lowest listed price when an ID is repeated;
4. resolves city/state coordinates locally from the official 2025 US Census Places and County Subdivisions Gazetteers;
5. skips ambiguous or unmatched cities instead of guessing.

The verified import loaded 6,245 US stations, filtered 620 non-US rows, collapsed 905 repeated price rows, and skipped 381 ambiguous location matches.

The source has highway-exit-style addresses rather than conventional street addresses, so city representative coordinates are used. That is appropriate for route-corridor selection but the reported detour distance is an estimate, not turn-by-turn navigation to a pump.

## Design and performance

- OSRM supplies the route. Its public demo URL is configurable through `OSRM_BASE_URL`; production should use a hosted or self-hosted OSRM instance.
- Route responses are cached for 24 hours; text geocodes are cached for 30 days.
- Full OSRM geometry is preserved in the returned map, while station projection uses an evenly sampled 500-point working line. This reduced a cached Dallas-to-Denver real-data request from about 21 seconds to about 1.4 seconds locally.
- An indexed database bounding box reduces the station set before exact route projection.
- Dynamic programming selects the lowest modeled-cost feasible stop sequence while ensuring every route leg plus estimated detours remains within the 500-mile range.
- Planned gallons equal route-plus-detour miles divided by 10 MPG.
- SQLite is adequate for the exercise. PostGIS and Redis are recommended for a production deployment.

Environment variables include `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `OSRM_BASE_URL`, `NOMINATIM_BASE_URL`, `ROUTING_USER_AGENT`, `ROUTING_HTTP_TIMEOUT_SECONDS`, `ROUTE_CACHE_SECONDS`, `GEOCODE_CACHE_SECONDS`, `VEHICLE_RANGE_MILES`, `VEHICLE_MPG`, and `MAX_STATION_DETOUR_MILES`.

## Verification

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
```


{
  "start": {
    "latitude": 32.7767,
    "longitude": -96.797,
    "label": "Dallas, TX"
  },
  "finish": {
    "latitude": 39.7392,
    "longitude": -104.9903,
    "label": "Denver, CO"
  }
}

POST http://127.0.0.1:8000/api/v1/routes/optimize/