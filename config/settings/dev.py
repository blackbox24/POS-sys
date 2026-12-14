from typing import Any

import dj_database_url
from django.conf import settings

from .base import *  # noqa: F403
from .base import BASE_DIR, config

DEBUG = True

ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

DATABASE_URL = config(
    "DATABASE_URL",
    cast=str,
    default="postgresql://pos_sys:pos_sys_dev@localhost:5432/pos_sys_db",
)
DATABASES = {
    "default": dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=60,
        conn_health_checks=True,
    )
}

# Relaxed security for local development
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_HSTS_SECONDS = 0

CSRF_TRUSTED_ORIGINS = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]

STATICFILES_DIRS = [BASE_DIR / "statics"]

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Optional: show more logs in development
logging_dict: dict[str, Any] = settings.LOGGING
logging_dict["root"]["level"] = "DEBUG"
logging_dict["handlers"]["console"]["level"] = "DEBUG"
