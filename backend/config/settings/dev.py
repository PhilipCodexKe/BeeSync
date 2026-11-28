"""
Local development settings.
Supports wildcard *.localhost subdomains and Vite dev proxy on :5173.
"""
from .base import *  # noqa: F401, F403

DEBUG = True

ALLOWED_HOSTS = ["localhost", "127.0.0.1", ".localhost", "testserver"]

CORS_ALLOWED_ORIGIN_REGEXES = [
    r"^http://([a-z0-9-]+\.)?localhost:5173$",
    r"^http://127\.0\.0\.1:5173$",
]

CSRF_TRUSTED_ORIGINS = [
    "http://localhost:5173",
    "http://*.localhost:5173",
    "http://127.0.0.1:5173",
]

SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

# Allow X-Tenant-Slug header override strictly in DEBUG dev mode
BEESYNC_ALLOW_HEADER_TENANT = True
