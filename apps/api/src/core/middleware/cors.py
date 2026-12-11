"""Tenancy-aware CORS configuration."""

import re
from urllib.parse import urlparse

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config.config import get_learnhouse_config


_SINGLE_TENANCY_LOCALHOST_REGEX = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"

# Origins of the native app's local screens (Capacitor): Android serves them
# from https://localhost, iOS from capacitor://localhost. They talk to the API
# with a Bearer token only — never with cookies — so they get CORS without
# credentials, handled by AppOriginCORSMiddleware.
APP_ORIGINS = frozenset({"https://localhost", "capacitor://localhost"})
_APP_ALLOW_METHODS = b"GET, POST, PUT, PATCH, DELETE, OPTIONS"
_APP_ALLOW_HEADERS = b"Authorization, Content-Type, Accept"
_APP_MAX_AGE = b"600"


def _host_from(value: str) -> str:
    """Extract a bare hostname from a config value that may be a host or URL."""
    value = (value or "").strip().rstrip("/")
    if not value:
        return ""
    # Without a scheme ("localhost:3000", "app.example.com:8443") parse it as a
    # network location so the port is dropped: otherwise "localhost:3000"
    # passes the loopback exclusion below and lets localhost into the
    # credentialed regex (the config's default frontend_domain is exactly that).
    host = urlparse(value if "://" in value else f"//{value}").hostname
    return (host or "").removeprefix("www.").lower()


def _single_tenancy_origin_regex(config) -> str:
    """Build a CORS origin regex pinned to the configured host(s).

    Reflecting any origin back with ``allow_credentials=True`` lets a malicious
    site make authenticated cross-origin requests (S25). In single mode we
    therefore only allow the operator's configured frontend/domain host(s)
    (with or without a ``www.`` prefix, any scheme/port). Localhost is added
    only in development mode: in production a page on the visitor's own
    machine (any local dev server, or the native app's local screens) must
    not be able to make credentialed requests with the community cookies.
    """
    hosts = set()
    for cfg_value in (
        config.hosting_config.frontend_domain,
        config.hosting_config.domain,
    ):
        host = _host_from(cfg_value)
        # Exclude only the loopback hosts themselves (added separately below).
        # Use an exact match, not a substring check, so a legitimate operator
        # domain that merely contains "localhost" (e.g. "my-localhost-app.com")
        # is not silently dropped — which would break CORS for their frontend.
        if host and host not in ("localhost", "127.0.0.1"):
            hosts.add(host)

    if not hosts:
        return _SINGLE_TENANCY_LOCALHOST_REGEX

    alternatives = [rf"(?:www\.)?{re.escape(h)}" for h in sorted(hosts)]
    if getattr(config.general_config, "development_mode", False):
        alternatives += ["localhost", r"127\.0\.0\.1"]
    return rf"^https?://(?:{'|'.join(alternatives)})(:\d+)?$"


def get_cors_origin_regex() -> str:
    """
    Compute the regex for ``CORSMiddleware``'s ``allow_origin_regex`` based on
    the active tenancy mode.

    - ``single`` → pin to the configured frontend/domain host(s) only (S25),
      since credentials are allowed and reflecting any origin would be unsafe.
    - ``multi``  → use the configured ``LEARNHOUSE_ALLOWED_REGEXP`` (matches
      the configured domain and its subdomains). Verified per-org custom
      domains are a known gap; they require backend restart or per-request
      DB resolution.
    """
    config = get_learnhouse_config()
    if config.hosting_config.tenancy == "single":
        return _single_tenancy_origin_regex(config)
    # Multi-tenancy: use the configured regexp. If the operator left it empty
    # (it is not required for multi mode, only the base domain is), fall back to
    # a domain-and-subdomain regex derived from the configured domain. Returning
    # an empty/None value here makes CORSMiddleware reject every cross-origin
    # request with credentials, taking the whole SaaS frontend offline.
    allowed_regexp = config.hosting_config.allowed_regexp
    if allowed_regexp:
        return allowed_regexp
    domain = _host_from(config.hosting_config.domain)
    if domain:
        return rf"^https?://(?:[a-z0-9-]+\.)*{re.escape(domain)}(:\d+)?$"
    return _SINGLE_TENANCY_LOCALHOST_REGEX


class AppOriginCORSMiddleware:
    """CORS for the native app's local origins (:data:`APP_ORIGINS`), Bearer only.

    Registered outside ``CORSMiddleware``. For a request from an app origin it
    answers the preflight itself, drops the ``Cookie`` header before the API
    sees the request (the app's local screens authenticate only with a Bearer
    token, so a cookie there can only be ambient browser state), and makes sure
    the response allows that origin without ever allowing credentials. Every
    other origin passes through untouched.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = scope.get("headers") or []
        origin = None
        is_preflight_request = False
        for key, value in headers:
            if key == b"origin":
                origin = value.decode("latin-1")
            elif key == b"access-control-request-method":
                is_preflight_request = True
        if origin not in APP_ORIGINS:
            await self.app(scope, receive, send)
            return

        origin_bytes = origin.encode("latin-1")
        if scope.get("method") == "OPTIONS" and is_preflight_request:
            await send({
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    (b"access-control-allow-origin", origin_bytes),
                    (b"access-control-allow-methods", _APP_ALLOW_METHODS),
                    (b"access-control-allow-headers", _APP_ALLOW_HEADERS),
                    (b"access-control-max-age", _APP_MAX_AGE),
                    (b"vary", b"Origin"),
                    (b"content-length", b"0"),
                ],
            })
            await send({"type": "http.response.body", "body": b""})
            return

        scope = dict(scope)
        scope["headers"] = [(k, v) for k, v in headers if k != b"cookie"]

        async def send_without_credentials(message):
            if message["type"] == "http.response.start":
                kept = []
                vary_has_origin = False
                for key, value in message.get("headers", []):
                    lower = key.lower()
                    if lower in (
                        b"access-control-allow-origin",
                        b"access-control-allow-credentials",
                    ):
                        continue
                    if lower == b"vary" and b"origin" in value.lower():
                        vary_has_origin = True
                    kept.append((key, value))
                kept.append((b"access-control-allow-origin", origin_bytes))
                if not vary_has_origin:
                    kept.append((b"vary", b"Origin"))
                message = {**message, "headers": kept}
            await send(message)

        await self.app(scope, receive, send_without_credentials)


def configure_cors(app: FastAPI) -> None:
    """Register CORS middleware on ``app`` with tenancy-aware origin policy.

    The app-origin middleware is added last, so it wraps ``CORSMiddleware``.
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=get_cors_origin_regex(),
        allow_methods=["*"],
        allow_credentials=True,
        allow_headers=["*"],
    )
    app.add_middleware(AppOriginCORSMiddleware)
