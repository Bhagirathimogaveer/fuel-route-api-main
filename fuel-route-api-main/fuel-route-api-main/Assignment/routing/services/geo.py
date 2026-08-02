import math

EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(a, b):
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    value = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(value))


def project_onto_route(point, coordinates):
    """Return (mile marker, distance from route) using a local planar projection."""
    if len(coordinates) < 2:
        return 0.0, haversine_miles(point, coordinates[0])

    cumulative = 0.0
    best = (0.0, float("inf"))
    p_lat, p_lon = point
    for first, second in zip(coordinates, coordinates[1:]):
        a_lat, a_lon = first
        b_lat, b_lon = second
        mean_lat = math.radians((a_lat + b_lat + p_lat) / 3)
        x1, y1 = a_lon * math.cos(mean_lat), a_lat
        x2, y2 = b_lon * math.cos(mean_lat), b_lat
        xp, yp = p_lon * math.cos(mean_lat), p_lat
        dx, dy = x2 - x1, y2 - y1
        denominator = dx * dx + dy * dy
        t = 0.0 if denominator == 0 else max(0.0, min(1.0, ((xp - x1) * dx + (yp - y1) * dy) / denominator))
        projected = (a_lat + t * (b_lat - a_lat), a_lon + t * (b_lon - a_lon))
        off_route = haversine_miles(point, projected)
        segment_length = haversine_miles(first, second)
        marker = cumulative + t * segment_length
        if off_route < best[1]:
            best = (marker, off_route)
        cumulative += segment_length
    return best


def is_in_usa(latitude, longitude):
    # Contiguous USA, Alaska, and Hawaii. Provider country-code validation is used
    # for text inputs; these boxes provide a fast sanity check for coordinates.
    boxes = [
        (24.0, 50.0, -125.0, -66.0),
        (51.0, 72.0, -180.0, -129.0),
        (18.0, 23.0, -161.0, -154.0),
    ]
    return any(s <= latitude <= n and w <= longitude <= e for s, n, w, e in boxes)

