from django.test import SimpleTestCase

from config.settings.redis import cache_redis_url


class CacheRedisUrlTests(SimpleTestCase):
    def test_adds_cache_database_to_url_with_trailing_slash(self):
        self.assertEqual(
            cache_redis_url("redis://cache.internal:6379/"),
            "redis://cache.internal:6379/1?protocol=2",
        )

    def test_preserves_query_options_and_replaces_existing_protocol(self):
        self.assertEqual(
            cache_redis_url("rediss://user:pass@cache.internal:6380/0?ssl_cert_reqs=required&protocol=3"),
            "rediss://user:pass@cache.internal:6380/1?ssl_cert_reqs=required&protocol=2",
        )
