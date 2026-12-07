from typing import Any

from decouple import Csv
from django.conf import settings

from .base import *  # noqa: F403
from .base import MIDDLEWARE, config, logger

DEBUG = False

ALLOWED_HOSTS = config("ALLOWED_HOSTS", cast=Csv())
MIDDLEWARE += [
    "django_smart_ratelimit.middleware.RateLimitMiddleware",
]


# Strong security
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000  # 1 year
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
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
logger.info(f"ORIGINS: {CSRF_TRUSTED_ORIGINS}")
REDIS_URL = config("REDIS_URL", cast=str, default="6379")
logger.info(f"REDIS URL: {REDIS_URL}")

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

# Additionally, if you are not using the default AWS region of us-east-1,
# you need to specify a region, like so:
AWS_SES_REGION_NAME = config("AWS_SES_REGION_NAME")
AWS_SES_REGION_ENDPOINT = "email." + str(AWS_SES_REGION_NAME) + ".amazonaws.com"

# If you want to use the SESv2 client
USE_SES_V2 = True


# EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = config("EMAIL_HOST")
EMAIL_PORT = config("EMAIL_PORT", cast=int)
EMAIL_HOST_USER = config("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = False
EMAIL_USE_SSL = config("EMAIL_USE_SSL", cast=bool, default=False)
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="noreply@csvdash.net")
SUPPORT_EMAIL = config("SUPPORT_EMAIL", default="noreply@csvdash.net")

logger.info(f"EMAIL_HOST: {EMAIL_HOST}")
logger.info(f"EMAIL_PORT: {EMAIL_PORT}")
logger.info(f"EMAIL_HOST_USER: {EMAIL_HOST_USER}")

# AWS S3 Static Files Storage
STATICFILES_STORAGE = "storages.backends.s3boto3.S3Boto3Storage"
AWS_S3_SECURE_URLS = True  # Forces django-storages to use https:// across the board

AWS_ACCESS_KEY_ID = config("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = config("AWS_SECRET_ACCESS_KEY")
AWS_STORAGE_BUCKET_NAME = config("AWS_STORAGE_BUCKET_NAME")
AWS_S3_REGION_NAME = config("AWS_S3_REGION_NAME")
AWS_DEFAULT_ACL = "public-read"
AWS_S3_CUSTOM_DOMAIN = f"{AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com"
AWS_S3_OBJECT_PARAMETERS = {"CacheControl": "max-age=86400"}

STORAGES = {
    # Default backend for media files uploaded by users (FileField, ImageField)
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            # Files remain private by default unless default_acl is specified
            "location": "media",
        },
    },
    # Backend for static assets (CSS, JS, Images) collected via collectstatic
    "staticfiles": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "location": "static",
        },
    },
}


STATIC_URL = f"https://{AWS_S3_CUSTOM_DOMAIN}/static/"
MEDIA_URL = f"https://{AWS_S3_CUSTOM_DOMAIN}/media/"

# Tighter logging in production
logging_dict: dict[str, Any] = settings.LOGGING
logging_dict["root"]["level"] = "WARNING"
logging_dict["handlers"]["console"]["level"] = "WARNING"
