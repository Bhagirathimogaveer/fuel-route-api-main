from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings

from routing.models import FuelStation

from .exceptions import NoFeasibleFuelPlan
from .geo import project_onto_route


@dataclass
class Candidate:
    station: FuelStation
    mile_marker: float
    detour_miles: float

    @property
    def price(self):
        return float(self.station.price_per_gallon)


def _simplify_coordinates(coordinates, maximum_points=500):
    """Keep an evenly distributed route line for fast corridor projection."""
    if len(coordinates) <= maximum_points:
        return coordinates
    step = (len(coordinates) - 1) / (maximum_points - 1)
    return [coordinates[round(index * step)] for index in range(maximum_points)]


def _near_route_candidates(coordinates):
    coordinates = _simplify_coordinates(coordinates)
    latitudes = [point[0] for point in coordinates]
    longitudes = [point[1] for point in coordinates]
    # A cheap indexed bounding-box query sharply limits exact projections.
    queryset = FuelStation.objects.filter(
        latitude__range=(min(latitudes) - 0.55, max(latitudes) + 0.55),
        longitude__range=(min(longitudes) - 0.75, max(longitudes) + 0.75),
    ).only(
        "id", "external_id", "name", "address", "city", "state",
        "price_per_gallon", "latitude", "longitude",
    )
    candidates = []
    for station in queryset.iterator(chunk_size=500):
        marker, detour = project_onto_route((station.latitude, station.longitude), coordinates)
        if detour <= settings.MAX_STATION_DETOUR_MILES:
            candidates.append(Candidate(station, marker, detour))
    return sorted(candidates, key=lambda item: item.mile_marker)


def optimize_fuel_stops(route):
    route_distance = route["distance_miles"]
    mpg = settings.VEHICLE_MPG
    max_range = settings.VEHICLE_RANGE_MILES
    candidates = _near_route_candidates(route["coordinates"])

    if route_distance <= max_range:
        prices = [candidate.price for candidate in candidates]
        if not prices:
            prices = [float(value) for value in FuelStation.objects.values_list("price_per_gallon", flat=True)]
        if not prices:
            raise NoFeasibleFuelPlan("No fuel prices are loaded. Import the supplied CSV first.")
        reference_price = min(prices)
        gallons = route_distance / mpg
        return [], route_distance, gallons, gallons * reference_price, reference_price

    if not candidates:
        raise NoFeasibleFuelPlan("No fuel stations with coordinates were found near this route.")

    costs = [float("inf")] * len(candidates)
    previous = [None] * len(candidates)
    driven = [0.0] * len(candidates)

    for index, current in enumerate(candidates):
        first_leg = current.mile_marker + current.detour_miles
        if first_leg <= max_range:
            costs[index] = (first_leg / mpg) * current.price
            driven[index] = first_leg
        for prior_index in range(index - 1, -1, -1):
            prior = candidates[prior_index]
            route_gap = current.mile_marker - prior.mile_marker
            if route_gap > max_range:
                break
            leg = route_gap + prior.detour_miles + current.detour_miles
            if leg <= max_range and costs[prior_index] != float("inf"):
                proposed = costs[prior_index] + (leg / mpg) * current.price
                if proposed < costs[index]:
                    costs[index] = proposed
                    previous[index] = prior_index
                    driven[index] = driven[prior_index] + leg

    best_index = None
    best_cost = float("inf")
    best_total_distance = 0.0
    for index, candidate in enumerate(candidates):
        final_leg = route_distance - candidate.mile_marker + candidate.detour_miles
        if final_leg <= max_range and costs[index] != float("inf"):
            proposed = costs[index] + (final_leg / mpg) * candidate.price
            if proposed < best_cost:
                best_index = index
                best_cost = proposed
                best_total_distance = driven[index] + final_leg

    if best_index is None:
        raise NoFeasibleFuelPlan(
            "The loaded stations cannot form a route with every leg within the 500-mile vehicle range."
        )

    selected = []
    cursor = best_index
    while cursor is not None:
        selected.append(candidates[cursor])
        cursor = previous[cursor]
    selected.reverse()
    gallons = best_total_distance / mpg
    average_price = best_cost / gallons
    return selected, best_total_distance, gallons, best_cost, average_price


def money(value):
    return str(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def number(value, places=2):
    quantum = Decimal(1).scaleb(-places)
    return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))
