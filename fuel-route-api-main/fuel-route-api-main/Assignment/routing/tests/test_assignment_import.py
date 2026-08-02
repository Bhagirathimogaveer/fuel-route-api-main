from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from routing.models import FuelStation


class AssignmentImportTests(TestCase):
    def test_filters_non_us_and_retains_lowest_duplicate_price(self):
        path = Path(__file__).parent / "fixtures" / "dedup_fuel_prices.csv"
        call_command("import_fuel_prices", path, replace=True)
        self.assertEqual(FuelStation.objects.count(), 1)
        station = FuelStation.objects.get(external_id="100")
        self.assertEqual(str(station.price_per_gallon), "3.199")
