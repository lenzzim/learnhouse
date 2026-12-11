"""Tests for src/core/middleware/cors.py."""

import re
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from httpx import ASGITransport, AsyncClient

from src.core.middleware.cors import (
    _SINGLE_TENANCY_LOCALHOST_REGEX,
    configure_cors,
    get_cors_origin_regex,
)


def _config(
    tenancy: str,
    allowed_regexp: str = r"^https?://acme\.test$",
    frontend_domain: str = "app.example.com",
    domain: str = "example.com",
    development_mode: bool = False,
):
    return SimpleNamespace(
        hosting_config=SimpleNamespace(
            tenancy=tenancy,
            allowed_regexp=allowed_regexp,
            frontend_domain=frontend_domain,
            domain=domain,
        ),
        general_config=SimpleNamespace(development_mode=development_mode),
    )


class TestGetCorsOriginRegex:
    def test_single_tenancy_pins_to_configured_hosts(self):
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("single"),
        ):
            regex = get_cors_origin_regex()
            assert re.fullmatch(regex, "https://app.example.com")
            assert re.fullmatch(regex, "https://example.com")
            assert re.fullmatch(regex, "https://www.app.example.com")
            assert not re.fullmatch(regex, "http://localhost:3000")
            assert not re.fullmatch(regex, "https://evil.example.org")

    def test_single_tenancy_accepts_localhost_only_in_development(self):
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("single", development_mode=True),
        ):
            regex = get_cors_origin_regex()
            assert re.fullmatch(regex, "http://localhost:3000")
            assert re.fullmatch(regex, "http://127.0.0.1:8000")
            assert re.fullmatch(regex, "https://app.example.com")

    def test_default_frontend_domain_with_port_does_not_let_localhost_in(self):
        # LEARNHOUSE_FRONTEND_DOMAIN unset falls back to "localhost:3000" (no
        # scheme): its port must not turn it into an "operator host".
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("single", frontend_domain="localhost:3000", domain="comunidade.example.com"),
        ):
            regex = get_cors_origin_regex()
        assert not re.fullmatch(regex, "http://localhost:3000")
        assert re.fullmatch(regex, "https://comunidade.example.com")

    def test_host_with_port_and_no_scheme_keeps_its_host(self):
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("single", frontend_domain="app.example.com:8443", domain=""),
        ):
            regex = get_cors_origin_regex()
        assert re.fullmatch(regex, "https://app.example.com:8443")
        assert re.fullmatch(regex, "https://app.example.com")

    def test_app_origins_are_never_in_the_credentialed_regex(self):
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("single"),
        ):
            regex = get_cors_origin_regex()
        assert not re.fullmatch(regex, "https://localhost")
        assert not re.fullmatch(regex, "capacitor://localhost")

    def test_single_tenancy_falls_back_to_localhost_when_unconfigured(self):
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("single", frontend_domain="", domain=""),
        ):
            regex = get_cors_origin_regex()
            assert regex == _SINGLE_TENANCY_LOCALHOST_REGEX
            assert re.fullmatch(regex, "http://localhost:3000")
            assert not re.fullmatch(regex, "https://evil.example.org")

    def test_multi_tenancy_returns_configured_regex(self):
        configured = r"^https?://(.*\.)?learnhouse\.io$"
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("multi", allowed_regexp=configured),
        ):
            assert get_cors_origin_regex() == configured

    def test_multi_tenancy_falls_back_to_domain_when_regexp_empty(self):
        # cors.py:80-82 - with no allowed_regexp configured, multi mode must
        # derive a domain-and-subdomain regex from the base domain rather than
        # returning an empty value (which would take the SaaS frontend offline).
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("multi", allowed_regexp="", domain="learnhouse.io"),
        ):
            regex = get_cors_origin_regex()
            assert re.fullmatch(regex, "https://learnhouse.io")
            assert re.fullmatch(regex, "https://acme.learnhouse.io")
            assert re.fullmatch(regex, "https://deep.sub.learnhouse.io:8443")
            assert not re.fullmatch(regex, "https://evil.example.org")

    def test_multi_tenancy_falls_back_to_localhost_when_regexp_and_domain_empty(self):
        # cors.py:83 - with neither allowed_regexp nor domain configured, multi
        # mode falls back to the localhost regex.
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("multi", allowed_regexp="", domain=""),
        ):
            regex = get_cors_origin_regex()
            assert regex == _SINGLE_TENANCY_LOCALHOST_REGEX
            assert re.fullmatch(regex, "http://localhost:3000")


class TestSingleTenancyRegex:
    """The single-mode regex must accept the configured operator origin(s)
    and reject everything else while credentials are allowed."""

    @staticmethod
    def _regex() -> str:
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("single"),
        ):
            return get_cors_origin_regex()

    def _matches(self, origin: str) -> bool:
        return re.fullmatch(self._regex(), origin) is not None

    def test_accepts_configured_https_domain(self):
        assert self._matches("https://app.example.com")

    def test_rejects_localhost_outside_development(self):
        assert not self._matches("http://localhost:3000")
        assert not self._matches("http://127.0.0.1:3000")

    def test_accepts_configured_host_with_port(self):
        assert self._matches("https://app.example.com:8443")

    def test_rejects_unconfigured_domain(self):
        assert not self._matches("https://learn.example.org")

    def test_rejects_origin_with_path(self):
        # CORS Origin header should never include a path; reject if present.
        assert not self._matches("https://app.example.com/login")

    def test_rejects_origin_with_whitespace(self):
        assert not self._matches("https://app.example.com foo")

    def test_rejects_non_http_scheme(self):
        assert not self._matches("javascript:alert(1)")
        assert not self._matches("file:///etc/passwd")
        assert not self._matches("ftp://example.com")

    def test_rejects_empty(self):
        assert not self._matches("")


class TestConfigureCors:
    def test_registers_cors_middleware_on_app(self):
        app = FastAPI()
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("single"),
        ):
            configure_cors(app)

        # Starlette stores middleware as a list of Middleware specs; CORSMiddleware
        # should be among them after configure_cors runs.
        cls_list = [m.cls for m in app.user_middleware]
        assert CORSMiddleware in cls_list

    def test_propagates_tenancy_into_middleware_options(self):
        app = FastAPI()
        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("multi", allowed_regexp=r"^https?://acme\.test$"),
        ):
            configure_cors(app)

        cors_spec = next(m for m in app.user_middleware if m.cls is CORSMiddleware)
        # Starlette renamed `options` → `kwargs` across versions; accept both.
        opts = getattr(cors_spec, "kwargs", None) or getattr(cors_spec, "options", {})
        assert opts["allow_origin_regex"] == r"^https?://acme\.test$"
        assert opts["allow_credentials"] is True
        assert opts["allow_methods"] == ["*"]
        assert opts["allow_headers"] == ["*"]



class TestAppOrigins:
    """The native app's local origins get CORS with Bearer only: no
    credentials, and any cookie they carry is dropped before the API sees it.
    Development mode is on here to show that even then the app origin never
    gets credentials (the dev regex would otherwise match https://localhost)."""

    @pytest.fixture
    async def client(self):
        app = FastAPI()

        @app.get("/eco")
        async def eco(request: Request):
            return {"cookie": request.headers.get("cookie")}

        @app.post("/eco")
        async def eco_post(request: Request):
            return {"cookie": request.headers.get("cookie")}

        with patch(
            "src.core.middleware.cors.get_learnhouse_config",
            return_value=_config("single", development_mode=True),
        ):
            configure_cors(app)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield c

    @pytest.mark.asyncio
    async def test_preflight_from_android_app_without_credentials(self, client):
        r = await client.options(
            "/eco",
            headers={
                "Origin": "https://localhost",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert r.status_code == 200
        assert r.headers["access-control-allow-origin"] == "https://localhost"
        assert "access-control-allow-credentials" not in r.headers
        assert "authorization" in r.headers["access-control-allow-headers"].lower()
        assert "PUT" in r.headers["access-control-allow-methods"]
        assert r.headers["access-control-max-age"] == "600"
        assert "origin" in r.headers["vary"].lower()

    @pytest.mark.asyncio
    async def test_ios_app_request_has_cookie_removed(self, client):
        r = await client.get("/eco", headers={"Origin": "capacitor://localhost", "Cookie": "LH_access=abc"})
        assert r.json() == {"cookie": None}
        assert r.headers["access-control-allow-origin"] == "capacitor://localhost"
        assert "access-control-allow-credentials" not in r.headers
        assert "origin" in r.headers["vary"].lower()

    @pytest.mark.asyncio
    async def test_android_app_post_has_cookie_removed(self, client):
        r = await client.post("/eco", headers={"Origin": "https://localhost", "Cookie": "LH_access=abc"})
        assert r.json() == {"cookie": None}
        assert r.headers["access-control-allow-origin"] == "https://localhost"
        assert "access-control-allow-credentials" not in r.headers

    @pytest.mark.asyncio
    async def test_lookalike_origin_is_not_an_app_origin(self, client):
        r = await client.get("/eco", headers={"Origin": "https://localhost:8443", "Cookie": "LH_access=abc"})
        # dev mode: the credentialed regex handles it; the cookie is untouched
        assert r.json() == {"cookie": "LH_access=abc"}

    @pytest.mark.asyncio
    async def test_site_origin_still_gets_credentials(self, client):
        r = await client.get("/eco", headers={"Origin": "https://app.example.com", "Cookie": "LH_access=abc"})
        assert r.json() == {"cookie": "LH_access=abc"}
        assert r.headers["access-control-allow-origin"] == "https://app.example.com"
        assert r.headers["access-control-allow-credentials"] == "true"
