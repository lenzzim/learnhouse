"""Cadastro por e-mail exige idade, aceite e ciência da fé (N60, tarefa 4)."""

from datetime import date
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from src.core.events.database import get_db_session
from src.db.organization_config import OrganizationConfig
from src.db.legal import TermsAcceptance
from src.db.users import AnonymousUser, User, UserCreate
from src.routers.users import router as users_router
from src.security.auth import get_current_user
from src.services.legal import versoes
from src.services.legal.aceite import get_legal_status, validate_signup_legal


def _months_ago(years: int, extra_months: int = 0) -> str:
    t = date.today()
    idx = t.year * 12 + (t.month - 1) - years * 12 - extra_months
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


ADULT = _months_ago(30)
MINOR15 = _months_ago(15, 3)


def _signup(**kw) -> UserCreate:
    base = dict(
        username="novo",
        first_name="No",
        last_name="Vo",
        email="novo@example.com",
        password="Password123!",
        birth_month=ADULT,
        birth_day=15,
        terms_version=versoes.TERMS_VERSION,
        privacy_version=versoes.PRIVACY_VERSION,
        faith_consent=True,
    )
    base.update(kw)
    return UserCreate(**base)


def _expect(exc_info, status, code):
    assert exc_info.value.status_code == status
    assert exc_info.value.detail["code"] == code


def test_validate_rejects_missing_birth_month():
    with pytest.raises(HTTPException) as e:
        validate_signup_legal(_signup(birth_month=None))
    _expect(e, 422, "BIRTH_MONTH_REQUIRED")


def test_validate_rejects_bad_birth_month():
    with pytest.raises(HTTPException) as e:
        validate_signup_legal(_signup(birth_month="2026-13"))
    _expect(e, 422, "BIRTH_MONTH_REQUIRED")


def test_validate_rejects_under_16():
    with pytest.raises(HTTPException) as e:
        validate_signup_legal(_signup(birth_month=MINOR15))
    _expect(e, 422, "UNDER_MIN_AGE")


@pytest.mark.parametrize("field", ["terms_version", "privacy_version"])
def test_validate_rejects_old_version(field):
    with pytest.raises(HTTPException) as e:
        validate_signup_legal(_signup(**{field: 0}))
    _expect(e, 409, "TERMS_VERSION_OUTDATED")


def test_validate_rejects_missing_version():
    with pytest.raises(HTTPException) as e:
        validate_signup_legal(_signup(terms_version=None))
    _expect(e, 409, "TERMS_VERSION_OUTDATED")


def test_validate_rejects_missing_faith_consent():
    with pytest.raises(HTTPException) as e:
        validate_signup_legal(_signup(faith_consent=False))
    _expect(e, 422, "FAITH_CONSENT_REQUIRED")


def test_validate_accepts_complete_adult():
    validate_signup_legal(_signup())


def test_user_model_validate_ignores_legal_fields():
    user = User.model_validate(_signup())
    assert user.birth_month == ADULT
    assert not hasattr(user, "faith_consent")
    assert not hasattr(user, "terms_version")


@pytest.fixture
async def client(db, org):
    db.add(OrganizationConfig(
        org_id=org.id,
        config={"config_version": "2.0", "plan": "pro", "active": True},
        creation_date="2026-01-01",
        update_date="2026-01-01",
    ))
    await db.commit()
    app = FastAPI()
    app.include_router(users_router, prefix="/api/v1/users")
    app.dependency_overrides[get_db_session] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: AnonymousUser()
    with (
        patch("src.routers.users.get_org_join_mechanism", new_callable=AsyncMock, return_value="open"),
        patch("src.routers.users._enforce_password_signup_allowed", new_callable=AsyncMock),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield c
    app.dependency_overrides.clear()


def _json(**kw):
    return _signup(**kw).model_dump(exclude_none=True)


async def _users(db, email):
    return (await db.execute(select(User).where(User.email == email))).scalars().all()


async def test_signup_route_under_16_creates_no_user(
    client, db, org, bypass_rbac, bypass_webhooks, bypass_analytics
):
    r = await client.post(f"/api/v1/users/{org.id}", json=_json(birth_month=MINOR15))
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "UNDER_MIN_AGE"
    assert await _users(db, "novo@example.com") == []


async def test_signup_route_records_acceptance(
    client, db, org, bypass_rbac, bypass_webhooks, bypass_analytics
):
    r = await client.post(f"/api/v1/users/{org.id}", json=_json())
    assert r.status_code == 200, r.text
    created = (await _users(db, "novo@example.com"))[0]
    assert (await get_legal_status(db, created.id)).state == "ok"
    rows = (await db.execute(
        select(TermsAcceptance).where(TermsAcceptance.user_id == created.id)
    )).scalars().all()
    assert len(rows) == 1


def test_validate_requires_birth_day_for_new_signup():
    with pytest.raises(HTTPException) as e:
        validate_signup_legal(_signup(birth_day=None))
    _expect(e, 422, "BIRTH_MONTH_REQUIRED")
    assert e.value.detail["message"] == "Informe o dia, o mês e o ano de nascimento."


def test_validate_rejects_invalid_full_date():
    with pytest.raises(HTTPException) as e:
        validate_signup_legal(_signup(birth_month="2000-02", birth_day=30))
    _expect(e, 422, "BIRTH_MONTH_REQUIRED")
    assert e.value.detail["message"] == "Data de nascimento inválida."


def test_validate_uses_exact_age_with_day():
    today = date(2026, 12, 23)
    ok = _signup(birth_month="2010-12", birth_day=23)
    validate_signup_legal(ok, today=today)
    with pytest.raises(HTTPException) as e:
        validate_signup_legal(_signup(birth_month="2010-12", birth_day=24), today=today)
    _expect(e, 422, "UNDER_MIN_AGE")


async def test_signup_route_without_day_is_422(
    client, db, org, bypass_rbac, bypass_webhooks, bypass_analytics
):
    r = await client.post(
        f"/api/v1/users/{org.id}", json=_signup(birth_day=None).model_dump(exclude_none=True)
    )
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "BIRTH_MONTH_REQUIRED"
    assert await _users(db, "novo@example.com") == []


async def test_signup_route_with_full_date_stores_day(
    client, db, org, bypass_rbac, bypass_webhooks, bypass_analytics
):
    r = await client.post(
        f"/api/v1/users/{org.id}", json=_json(birth_month="2000-05", birth_day=10)
    )
    assert r.status_code == 200, r.text
    created = (await _users(db, "novo@example.com"))[0]
    assert (created.birth_month, created.birth_day) == ("2000-05", 10)
    assert "birth_day" not in r.json() and "birthday" not in r.json()
