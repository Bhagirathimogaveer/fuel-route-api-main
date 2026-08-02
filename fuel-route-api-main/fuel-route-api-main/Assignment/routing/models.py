from django.db import models


class FuelStation(models.Model):
    external_id = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=120)
    state = models.CharField(max_length=2, db_index=True)
    price_per_gallon = models.DecimalField(max_digits=6, decimal_places=3, db_index=True)
    latitude = models.FloatField(db_index=True)
    longitude = models.FloatField(db_index=True)

    class Meta:
        ordering = ("price_per_gallon", "name")

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state})"

