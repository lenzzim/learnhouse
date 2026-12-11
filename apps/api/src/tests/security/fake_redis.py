"""In-memory stand-in for the revocation Redis client (no fakeredis dependency).

Import the ``fake_redis`` fixture into a test module to route
``src.security.auth._get_revocation_redis_client`` to a fresh instance.
"""

import pytest


class FakeRedis:
    def __init__(self):
        self.store: dict[str, str] = {}

    def get(self, key):
        return self.store.get(key)

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.store:
            return None
        self.store[key] = str(value)
        return True

    def setex(self, key, ttl, value):
        self.store[key] = str(value)
        return True

    def delete(self, key):
        return 1 if self.store.pop(key, None) is not None else 0

    def expire_grace(self):
        """Drop every refresh grace entry, as if the 5-minute window had passed."""
        for key in [k for k in self.store if k.startswith("refresh_grace:")]:
            del self.store[key]


@pytest.fixture
def fake_redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr("src.security.auth._get_revocation_redis_client", lambda: fake)
    return fake
