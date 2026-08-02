import json
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache

from .exceptions import InvalidLocation, RoutingError
from .geo import is_in_usa

_geocode_lock = threading.Lock()
_last_geocode_at = 0.0


def _get_json(url):
    request = Request(url, headers={"User-Agent": settings.ROUTING_USER_AGENT, "Accept": "application/json"})
    try:
        with urlopen(request, timeout=settings.ROUTING_HTTP_TIMEOUT_SECONDS) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RoutingError(f"Mapping provider returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, ValueError) as exc:
        raise RoutingError("Mapping provider is temporarily unavailable.") from exc


def geocode_us_location(value):
    global _last_geocode_at
    normalized = " ".join(value.strip().split())
    if not normalized:
        raise InvalidLocation("Location must not be empty.")
    cache_key = f"geocode:v1:{normalized.casefold()}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    query = urlencode({"q": normalized, "format": "jsonv2", "limit": 1, "countrycodes": "us", "addressdetails": 1})
    with _geocode_lock:
        wait = 1.0 - (time.monotonic() - _last_geocode_at)
        if wait > 0:
            time.sleep(wait)
        data = _get_json(f"{settings.NOMINATIM_BASE_URL.rstrip('/')}/search?{query}")
        _last_geocode_at = time.monotonic()
    if not data:
        raise InvalidLocation(f"Could not find a US location matching '{normalized}'.")
    item = data[0]
    if item.get("address", {}).get("country_code", "").lower() != "us":
        raise InvalidLocation(f"Location '{normalized}' is outside the USA.")
    result = {
        "latitude": float(item["lat"]),
        "longitude": float(item["lon"]),
        "label": item.get("display_name", normalized),
    }
    cache.set(cache_key, result, settings.GEOCODE_CACHE_SECONDS)
    return result


def resolve_location(value):
    if isinstance(value, str):
        return geocode_us_location(value)
    if not isinstance(value, dict):
        raise InvalidLocation("Each location must be a US place string or an object with latitude and longitude.")
    try:
        latitude = float(value["latitude"])
        longitude = float(value["longitude"])
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidLocation("Coordinate locations require numeric latitude and longitude.") from exc
    if not is_in_usa(latitude, longitude):
        raise InvalidLocation("Coordinates must be within the USA.")
    return {"latitude": latitude, "longitude": longitude, "label": value.get("label", f"{latitude},{longitude}")}


def fetch_route(start, finish):
    coordinate_pair = (
        f"{start['longitude']:.6f},{start['latitude']:.6f};"
        f"{finish['longitude']:.6f},{finish['latitude']:.6f}"
    )
    cache_key = f"osrm-route:v1:{coordinate_pair}"
    cached = cache.get(cache_key)
    if cached:
        return cached
    query = urlencode({"overview": "full", "geometries": "geojson", "steps": "false", "alternatives": "false"})
    data = _get_json(f"{settings.OSRM_BASE_URL.rstrip('/')}/route/v1/driving/{coordinate_pair}?{query}")
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError("No driving route was found between these locations.")
    provider_route = data["routes"][0]
    route = {
        "distance_miles": provider_route["distance"] / 1609.344,
        "duration_minutes": provider_route["duration"] / 60,
        "coordinates": [[lat, lon] for lon, lat in provider_route["geometry"]["coordinates"]],
    }
    cache.set(cache_key, route, settings.ROUTE_CACHE_SECONDS)
    return route

