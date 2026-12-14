from typing import Any

import dj_database_url
from decouple import Csv
from django.conf import settings

from .base import *  # noqa: F403
from .base import MIDDLEWARE, config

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

ALLOWED_HOSTS = config("ALLOWED_HOSTS", cast=Csv())
MIDDLEWARE += [
    "django_smart_ratelimit.middleware.RateLimitMiddleware",
]


# Strong security
SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", cast=bool, default=True)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = config("SECURE_HSTS_SECONDS", cast=int, default=0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = config(
    "SECURE_HSTS_INCLUDE_SUBDOMAINS",
    cast=bool,
    default=False,
)
SECURE_HSTS_PRELOAD = config("SECURE_HSTS_PRELOAD", cast=bool, default=False)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


SECURE_REDIRECT_EXEMPT = [
    r"^health/$",  # Adjust this regex to match your specific health check URL path
]

CSRF_TRUSTED_ORIGINS = config(
    "CSRF_TRUSTED_ORIGINS",
    cast=lambda v: [s.strip() for s in v.split(",") if s.strip()],
    default=[],
)
REDIS_URL = config("REDIS_URL", cast=str)

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": f"{REDIS_URL}/1?protocol=2",
        "TIMEOUT": 300,  # Expire keys after 5 minutes (None = never expire)
    },
    "axes": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": f"{REDIS_URL}/1?protocol=2",
        "TIMEOUT": 300,  # Expire keys after 5 minutes (None = never expire)
    },
}

RATELIMIT_BACKEND = "redis"
RATELIMIT_REDIS = {"url": REDIS_URL}

# Production email
EMAIL_BACKEND = "django_ses.SESBackend"

AWS_SES_REGION_NAME = config("AWS_SES_REGION_NAME", cast=str)
AWS_SES_REGION_ENDPOINT = "email." + str(AWS_SES_REGION_NAME) + ".amazonaws.com"

# If you want to use the SESv2 client
USE_SES_V2 = True

DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", cast=str)
SUPPORT_EMAIL = config("SUPPORT_EMAIL", default=DEFAULT_FROM_EMAIL)

AWS_STORAGE_BUCKET_NAME = config("AWS_STORAGE_BUCKET_NAME", cast=str)
AWS_S3_REGION_NAME = config("AWS_S3_REGION_NAME", cast=str)
AWS_S3_SIGNATURE_VERSION = "s3v4"
AWS_DEFAULT_ACL = None
AWS_QUERYSTRING_AUTH = True
AWS_QUERYSTRING_EXPIRE = 300

STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "location": "media",
            "default_acl": None,
            "querystring_auth": True,
            "querystring_expire": 300,
            "object_parameters": {"CacheControl": "private, no-store"},
        },
    },
    "staticfiles": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "location": "static",
            "default_acl": None,
            "querystring_auth": True,
            "querystring_expire": 3600,
            "object_parameters": {"CacheControl": "private, max-age=3600"},
        },
    },
}

STATIC_URL = "/static/"
MEDIA_URL = "/media/"

# Tighter logging in production
logging_dict: dict[str, Any] = settings.LOGGING
logging_dict["root"]["level"] = "WARNING"
logging_dict["handlers"]["console"]["level"] = "WARNING"
logging_dict["root"]["handlers"] = ["console"]
for logger_config in logging_dict["loggers"].values():
    logger_config["handlers"] = ["console"]
logging_dict["handlers"].pop("file", None)
