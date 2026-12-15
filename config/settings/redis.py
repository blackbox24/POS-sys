from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def cache_redis_url(redis_url: str) -> str:
    parts = urlsplit(redis_url)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != "protocol"]
    query.append(("protocol", "2"))
    return urlunsplit((parts.scheme, parts.netloc, "/1", urlencode(query), ""))
