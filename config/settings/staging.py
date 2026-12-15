import dj_database_url
from decouple import Csv
from django.conf import settings

from .base import *  # noqa: F403
from .base import BASE_DIR, MIDDLEWARE, config

DEBUG = False

DATABASE_URL = config("DATABASE_URL", cast=str)
DATABASES = {
    "default": dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=60,
        conn_health_checks=True,
        disable_server_side_cursors=True,
        ssl_require=True,
    )
}

render_hostname = config("RENDER_EXTERNAL_HOSTNAME", default="")
ALLOWED_HOSTS = (
    [render_hostname]
    if render_hostname
    else config("ALLOWED_HOSTS", cast=Csv(), default="")
)

MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
MIDDLEWARE += ["django_smart_ratelimit.middleware.RateLimitMiddleware"]

SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 3600
SECURE_REDIRECT_EXEMPT = [r"^health/$"]

CSRF_TRUSTED_ORIGINS = config(
    "CSRF_TRUSTED_ORIGINS",
    cast=lambda value: [origin.strip() for origin in value.split(",") if origin.strip()],
    default="",
)
if render_hostname:
    CSRF_TRUSTED_ORIGINS.append(f"https://{render_hostname}")

REDIS_URL = config("REDIS_URL", cast=str)
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": f"{REDIS_URL}/1?protocol=2",
        "TIMEOUT": 300,
    },
    "axes": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": f"{REDIS_URL}/1?protocol=2",
        "TIMEOUT": 300,
    },
}
RATELIMIT_BACKEND = "redis"
RATELIMIT_REDIS = {"url": REDIS_URL}

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="staging@example.invalid")
SUPPORT_EMAIL = config("SUPPORT_EMAIL", default=DEFAULT_FROM_EMAIL)

STATICFILES_DIRS = [BASE_DIR / "statics"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = BASE_DIR / "media"
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

logging_dict = settings.LOGGING
logging_dict["root"]["handlers"] = ["console"]
logging_dict["handlers"].pop("file", None)
for logger_config in logging_dict["loggers"].values():
    logger_config["handlers"] = ["console"]
