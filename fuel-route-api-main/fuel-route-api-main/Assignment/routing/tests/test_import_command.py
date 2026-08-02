from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from routing.models import FuelStation


class ImportFuelPricesTests(TestCase):
    def test_imports_common_assignment_headers(self):
        path = Path(__file__).resolve().parents[2] / "data" / "sample_fuel_prices.csv"
        call_command("import_fuel_prices", path)
        station = FuelStation.objects.get(external_id="SAMPLE-001")
        self.assertEqual(str(station.price_per_gallon), "3.459")
