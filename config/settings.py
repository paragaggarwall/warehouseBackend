"""All configuration comes from environment variables, with safe local defaults."""
import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_list(name, default=""):
    """Read a comma-separated environment variable."""
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


SQLITE_PATH = os.environ.get("SQLITE_PATH", "")
# An explicit SQLITE_PATH wins, so a local evaluation never touches a hosted database.
DATABASE_URL = "" if SQLITE_PATH else os.environ.get("DATABASE_URL", "")
# Vercel sets VERCEL=1. A DATABASE_URL also means this is not a throwaway local run.
ON_VERCEL = "VERCEL" in os.environ
IS_HOSTED = bool(DATABASE_URL) or ON_VERCEL

if ON_VERCEL and not DATABASE_URL:
    # Vercel does not keep local files, so SQLite there would silently lose data.
    raise ImproperlyConfigured("Set DATABASE_URL on Vercel.")

DEBUG = os.environ.get("DJANGO_DEBUG", "").lower() in ("1", "true", "yes")

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if IS_HOSTED:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY on a hosted deployment.")
    SECRET_KEY = "local-only-insecure-key"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")
if os.environ.get("VERCEL_PROJECT_PRODUCTION_URL"):
    ALLOWED_HOSTS.append(os.environ["VERCEL_PROJECT_PRODUCTION_URL"])

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "corsheaders",
    "rest_framework",
    "knox",
    "accounts",
    "warehouse",
]

# No session or CSRF middleware: the API authenticates only with the Authorization
# header, which a browser never attaches to a cross-site request by itself.
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=60,
            conn_health_checks=True,
            # Required by transaction-mode connection poolers such as Neon's.
            disable_server_side_cursors=True,
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": SQLITE_PATH or BASE_DIR / "db.sqlite3",
            # SQLite allows one writer. Take the write lock when a transaction starts
            # and wait up to 20 seconds for it, instead of failing midway.
            "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [{"NAME": "accounts.validators.PasswordRulesValidator"}]

REST_FRAMEWORK = {
    # Secure by default: a view must opt out to be public.
    "DEFAULT_AUTHENTICATION_CLASSES": ["knox.auth.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_THROTTLE_RATES": {"login": os.environ.get("LOGIN_RATE_LIMIT", "30/min")},
}

REST_KNOX = {"TOKEN_TTL": timedelta(hours=12)}

CORS_ALLOWED_ORIGINS = [
    origin.rstrip("/")
    for origin in env_list(
        "CORS_ALLOWED_ORIGINS",
        "" if IS_HOSTED else "http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:5173,https://warehouseui.paragaggarwall.com/",
    )
]

if IS_HOSTED:
    # TLS ends at the host's proxy, which reports the original scheme in this header.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LANGUAGE_CODE = "en-us"
USE_I18N = False
TIME_ZONE = "UTC"
USE_TZ = True
# Timestamps are stored in UTC. A dashboard "day" is a calendar day in this zone.
WAREHOUSE_TIME_ZONE = "Asia/Kolkata"

# Print server errors to the console even when DEBUG is off.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"django.request": {"handlers": ["console"], "level": "ERROR"}},
}