import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "development-only-secret-key")
DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = [host.strip() for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if host.strip()]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "routing",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "fuel_route.urls"
TEMPLATES = []
WSGI_APPLICATION = "fuel_route.wsgi.application"
ASGI_APPLICATION = "fuel_route.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "route_cache",
        "TIMEOUT": 60 * 60 * 24 * 7,
    }
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

OSRM_BASE_URL = os.getenv("OSRM_BASE_URL", "https://router.project-osrm.org")
NOMINATIM_BASE_URL = os.getenv("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org")
ROUTING_HTTP_TIMEOUT_SECONDS = float(os.getenv("ROUTING_HTTP_TIMEOUT_SECONDS", "10"))
ROUTING_USER_AGENT = os.getenv("ROUTING_USER_AGENT", "fuel-route-assignment/1.0 (contact: candidate@example.com)")
ROUTE_CACHE_SECONDS = int(os.getenv("ROUTE_CACHE_SECONDS", str(60 * 60 * 24)))
GEOCODE_CACHE_SECONDS = int(os.getenv("GEOCODE_CACHE_SECONDS", str(60 * 60 * 24 * 30)))
VEHICLE_RANGE_MILES = float(os.getenv("VEHICLE_RANGE_MILES", "500"))
VEHICLE_MPG = float(os.getenv("VEHICLE_MPG", "10"))
MAX_STATION_DETOUR_MILES = float(os.getenv("MAX_STATION_DETOUR_MILES", "25"))

