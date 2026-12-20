"""Django settings. Every value that differs between environments comes from the environment."""

import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv

from config.env import env_bool, env_float, env_list, env_str

BASE_DIR = Path(__file__).resolve().parent.parent
# Values already set in the real environment win over the .env file.
load_dotenv(BASE_DIR / ".env", override=False)

# The vercel-cache package sends usage telemetry to Vercel unless this is set. The app has no need
# for it, so it is off (set before the package is imported, which reads it once).
os.environ.setdefault("VERCEL_TELEMETRY_DISABLED", "1")

# Vercel sets VERCEL=1 in its builds and functions.
ON_VERCEL = env_bool("VERCEL", default=False)

DEBUG = env_bool("DJANGO_DEBUG", default=False)
SECRET_KEY = env_str("DJANGO_SECRET_KEY", "dev-only-insecure-key" if DEBUG else "")
if not SECRET_KEY:
    raise RuntimeError("Set DJANGO_SECRET_KEY (or DJANGO_DEBUG=true for local development).")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [])
if ON_VERCEL:
    # Vercel ends HTTPS in front of the function and says so in this header.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "routeplanner",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]

# The API keeps no relational data: stops load from a file, results live in the cache.
DATABASES: dict[str, dict[str, str]] = {}

# Geocoding answers and routes are cached. Locally and in Docker: on disk, so the cache survives
# restarts and is shared by every worker process; the same folder holds the rate-limit lock
# files. On Vercel, functions share no disk: the cache is Vercel's Runtime Cache, shared by every
# server copy in the region, and the lock files live in /tmp.
_DEFAULT_CACHE_DIR = Path(tempfile.gettempdir()) / "fuel-route-planner" if ON_VERCEL else ".cache"
CACHE_DIR = BASE_DIR / env_str("CACHE_DIR", str(_DEFAULT_CACHE_DIR))
CACHE_TIMEOUT_S = 7 * 24 * 3600
CACHES: dict[str, dict[str, object]] = {
    "default": (
        {
            "BACKEND": "config.vercel_cache.VercelRuntimeCache",
            "LOCATION": "fuel-route-planner",
            "TIMEOUT": CACHE_TIMEOUT_S,
        }
        if ON_VERCEL
        else {
            "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
            "LOCATION": str(CACHE_DIR),
            "TIMEOUT": CACHE_TIMEOUT_S,
            "OPTIONS": {"MAX_ENTRIES": 5000},
        }
    )
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

# Under /api/, because on Vercel only /api/ reaches Django (the React app has the rest).
STATIC_URL = "api/static/"
# Docker runs collectstatic into this folder; on Vercel the files are served from the app.
STATIC_ROOT = None if ON_VERCEL else BASE_DIR / "staticfiles"
# Serve the app's few static files (Leaflet) straight from the app folder, so no
# collectstatic step is needed in any setup.
WHITENOISE_USE_FINDERS = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "routeplanner.api.errors.exception_handler",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Fuel Route API",
    "DESCRIPTION": "Plans a US truck route and the cheapest fuel stops along it.",
    "VERSION": "1.0.0",
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env_str("LOG_LEVEL", "INFO")},
    # httpx logs every request at INFO; the shared cache alone makes several per trip.
    "loggers": {name: {"level": "WARNING"} for name in ("httpx", "httpx2", "httpcore")},
}

# --- Application settings -------------------------------------------------------------------

STOPS_FILE = Path(env_str("STOPS_FILE", str(BASE_DIR / "data" / "stops.csv")))
PLACES_FILE = Path(env_str("PLACES_FILE", str(BASE_DIR / "data" / "us_places.csv")))
US_BOUNDARY_FILE = Path(env_str("US_BOUNDARY_FILE", str(BASE_DIR / "data" / "us_boundary.json")))

# Outside services. All free and keyless; see docs/DECISIONS.md.
HTTP_USER_AGENT = env_str(
    "HTTP_USER_AGENT", "fuel-route-planner/1.0 (+set HTTP_USER_AGENT in .env)"
)
HTTP_CONNECT_TIMEOUT_S = env_float("HTTP_CONNECT_TIMEOUT_S", 3.0)
HTTP_READ_TIMEOUT_S = env_float("HTTP_READ_TIMEOUT_S", 20.0)

GEOCODER = env_str("GEOCODER", "nominatim")  # "nominatim" or "none" (local lookup only)
NOMINATIM_URL = env_str("NOMINATIM_URL", "https://nominatim.openstreetmap.org")
VALHALLA_URL = env_str("VALHALLA_URL", "https://valhalla1.openstreetmap.de")
OSRM_URL = env_str("OSRM_URL", "https://router.project-osrm.org")
# Above this straight-line distance the Valhalla public server refuses a route, so OSRM is used.
VALHALLA_MAX_STRAIGHT_LINE_MILES = env_float("VALHALLA_MAX_STRAIGHT_LINE_MILES", 925.0)

# The vehicle and the planning rules (see the README's assumptions).
VEHICLE_RANGE_MILES = env_float("VEHICLE_RANGE_MILES", 500.0)
VEHICLE_MPG = env_float("VEHICLE_MPG", 10.0)
# Stops whose location is less certain than this are not used (state-centre guesses).
MAX_STOP_UNCERTAINTY_MILES = env_float("MAX_STOP_UNCERTAINTY_MILES", 15.0)
