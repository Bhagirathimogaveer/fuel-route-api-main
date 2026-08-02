from django.urls import path

from .views import health, optimize_route

urlpatterns = [
    path("health/", health, name="health"),
    path("api/v1/routes/optimize/", optimize_route, name="optimize-route"),
]

