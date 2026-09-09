from typing import Any

from django.conf import settings

from .base import *  # noqa: F403
from .base import BASE_DIR

DEBUG = True

ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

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
