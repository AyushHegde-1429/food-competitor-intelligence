from urllib.parse import urlsplit


_PLATFORM_HOSTS = {
    "talabat": {"talabat.com", "www.talabat.com"},
    "noon food": {"food.noon.com"},
}


def validated_handoff_url(url: str | None, platform: str) -> str | None:
    if not url or any(character.isspace() for character in url) or "#" in url:
        return None

    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
        has_credentials = parsed.username is not None or parsed.password is not None
    except ValueError:
        return None

    allowed_hosts = _PLATFORM_HOSTS.get(platform.casefold(), set())
    if (
        parsed.scheme.casefold() != "https"
        or hostname is None
        or hostname.casefold() not in allowed_hosts
        or port not in (None, 443)
        or has_credentials
        or parsed.fragment
    ):
        return None
    return url
