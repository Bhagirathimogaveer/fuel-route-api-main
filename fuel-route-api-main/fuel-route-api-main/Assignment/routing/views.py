import json

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .services.exceptions import InvalidLocation, NoFeasibleFuelPlan, RoutingError
from .services.optimizer import money, number, optimize_fuel_stops
from .services.providers import fetch_route, resolve_location


def _error(message, status, code):
    return JsonResponse({"error": {"code": code, "message": message}}, status=status)


@require_GET
def health(request):
    return JsonResponse({"status": "ok"})


@require_POST
def optimize_route(request):
    if len(request.body) > 16_384:
        return _error("Request body is too large.", 413, "request_too_large")
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error("Request body must be valid JSON.", 400, "invalid_json")
    if not isinstance(payload, dict) or "start" not in payload or "finish" not in payload:
        return _error("JSON body requires 'start' and 'finish'.", 400, "invalid_request")
    try:
        start = resolve_location(payload["start"])
        finish = resolve_location(payload["finish"])
        route = fetch_route(start, finish)
        stops, planned_distance, gallons, total_cost, average_price = optimize_fuel_stops(route)
    except InvalidLocation as exc:
        return _error(str(exc), 400, "invalid_location")
    except NoFeasibleFuelPlan as exc:
        return _error(str(exc), 422, "no_feasible_fuel_plan")
    except RoutingError as exc:
        return _error(str(exc), 502, "routing_provider_error")

    stop_payload, point_features = [], []
    for sequence, candidate in enumerate(stops, start=1):
        station = candidate.station
        item = {
            "sequence": sequence,
            "station_id": station.external_id,
            "name": station.name,
            "address": station.address,
            "city": station.city,
            "state": station.state,
            "latitude": station.latitude,
            "longitude": station.longitude,
            "price_per_gallon_usd": str(station.price_per_gallon),
            "route_mile_marker": number(candidate.mile_marker, 1),
            "one_way_detour_miles": number(candidate.detour_miles, 1),
        }
        stop_payload.append(item)
        point_features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [station.longitude, station.latitude]}, "properties": {"kind": "fuel_stop", **item}})

    return JsonResponse({
        "start": start,
        "finish": finish,
        "route": {
            "distance_miles": number(route["distance_miles"], 1),
            "estimated_drive_time_minutes": number(route["duration_minutes"], 1),
            "planned_distance_including_detours_miles": number(planned_distance, 1),
        },
        "vehicle": {"maximum_range_miles": settings.VEHICLE_RANGE_MILES, "fuel_economy_mpg": settings.VEHICLE_MPG},
        "fuel_plan": {
            "stops": stop_payload,
            "stop_count": len(stop_payload),
            "estimated_gallons": number(gallons, 2),
            "estimated_average_price_per_gallon_usd": money(average_price),
            "estimated_total_cost_usd": money(total_cost),
        },
        "map": {
            "type": "FeatureCollection",
            "features": [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[lon, lat] for lat, lon in route["coordinates"]]}, "properties": {"kind": "route"}}, *point_features],
            "attribution": "Routing © OSRM; map data © OpenStreetMap contributors",
        },
    })

