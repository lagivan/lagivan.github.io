"""Guarded HTTP GET: https only, host allowlist re-checked on every redirect."""

import http.client
import urllib.error
import urllib.request
from collections.abc import Callable
from urllib.parse import urlsplit

USER_AGENT = "Mozilla/5.0 (compatible; site-intake-bot/1.0)"
_BLOCKED_PATHS = ("/authwall", "/login")

Fetcher = Callable[[str], tuple[bytes, str]]  # url -> (body, final URL)


class FetchError(Exception):
    pass


class TooLarge(FetchError):
    pass


def _check(url: str, allowed_hosts: Callable[[str], bool]) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise FetchError(f"non-https URL: {url}")
    if not allowed_hosts((parts.hostname or "").lower()):
        raise FetchError(f"host not allowed: {parts.hostname}")
    if parts.path.startswith(_BLOCKED_PATHS):
        raise FetchError(f"redirected to login wall: {parts.path}")


class _GuardedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts: Callable[[str], bool]):
        self._allowed_hosts = allowed_hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check(newurl, self._allowed_hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def http_get(
    url: str,
    *,
    allowed_hosts: Callable[[str], bool],
    max_bytes: int,
    timeout: float = 15.0,
) -> tuple[bytes, str]:
    _check(url, allowed_hosts)
    opener = urllib.request.build_opener(_GuardedRedirect(allowed_hosts))
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(request, timeout=timeout) as resp:
            if resp.status != 200:
                raise FetchError(f"HTTP {resp.status}")
            final_url = resp.geturl()
            _check(final_url, allowed_hosts)
            body = resp.read(max_bytes + 1)
    except FetchError:
        raise
    except urllib.error.HTTPError as e:
        raise FetchError(f"HTTP {e.code}") from e
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
        raise FetchError(str(e)) from e
    if len(body) > max_bytes:
        raise TooLarge("response too large")
    return body, final_url
