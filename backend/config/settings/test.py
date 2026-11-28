"""
Pytest test settings — uses real PostgreSQL RLS when DATABASE_URL is configured,
or fast SQLite fallback for unit tests when Postgres is not running locally.
"""
from .base import *  # noqa: F401, F403

DEBUG = False
BEESYNC_ALLOW_HEADER_TENANT = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", ".localhost", "testserver"]

# Fast LocMem cache in tests unless explicitly testing Redis
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "beesync-test-cache",
    }
}

SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
