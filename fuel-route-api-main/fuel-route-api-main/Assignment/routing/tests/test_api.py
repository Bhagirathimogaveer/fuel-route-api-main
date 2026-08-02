import json
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from routing.models import FuelStation


class OptimizeRouteApiTests(TestCase):
    def setUp(self):
        FuelStation.objects.create(
            external_id="cheap", name="Cheap Fuel", address="1 Main St", city="Middle", state="KS",
            price_per_gallon="3.000", latitude=39.0, longitude=-97.0,
        )
        FuelStation.objects.create(
            external_id="expensive", name="Expensive Fuel", address="2 Main St", city="Middle", state="KS",
            price_per_gallon="4.000", latitude=39.2, longitude=-97.0,
        )

    def test_rejects_missing_locations(self):
        response = self.client.post(reverse("optimize-route"), data="{}", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_request")

    @patch("routing.views.fetch_route")
    @patch("routing.views.resolve_location")
    def test_returns_geojson_stop_and_cost(self, resolve_location, fetch_route):
        resolve_location.side_effect = [
            {"latitude": 39.0, "longitude": -105.0, "label": "Start"},
            {"latitude": 39.0, "longitude": -89.0, "label": "Finish"},
        ]
        fetch_route.return_value = {
            "distance_miles": 850.0,
            "duration_minutes": 780.0,
            "coordinates": [[39.0, -105.0], [39.0, -97.0], [39.0, -89.0]],
        }
        response = self.client.post(
            reverse("optimize-route"),
            data=json.dumps({"start": "Denver, CO", "finish": "St Louis, MO"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["map"]["type"], "FeatureCollection")
        self.assertGreaterEqual(body["fuel_plan"]["stop_count"], 1)
        self.assertEqual(body["fuel_plan"]["stops"][0]["station_id"], "cheap")
        self.assertGreater(float(body["fuel_plan"]["estimated_total_cost_usd"]), 0)
        fetch_route.assert_called_once()

    @patch("routing.views.fetch_route")
    @patch("routing.views.resolve_location")
    def test_short_trip_needs_no_stop(self, resolve_location, fetch_route):
        resolve_location.side_effect = [
            {"latitude": 39.0, "longitude": -98.0, "label": "A"},
            {"latitude": 39.0, "longitude": -97.0, "label": "B"},
        ]
        fetch_route.return_value = {"distance_miles": 100.0, "duration_minutes": 90.0, "coordinates": [[39.0, -98.0], [39.0, -97.0]]}
        response = self.client.post(reverse("optimize-route"), data=json.dumps({"start": "A", "finish": "B"}), content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["fuel_plan"]["stop_count"], 0)
        self.assertEqual(response.json()["fuel_plan"]["estimated_gallons"], 10.0)

