"""Dia de nascimento: endpoint do próprio usuário e não-vazamento (PR 2, Task 6)."""

from datetime import date, datetime
from unittest.mock import patch

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from src.core.events.database import get_db_session
from src.db.communities.social import ConsentAccept
from src.db.legal import BirthDayUpdate, TermsAccept
from src.db.users import PublicUser, User, UserCreate, UserRead, UserReadAuthor, UserReadPublic
from src.routers.legal import router as legal_router
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.admin.admin import scrub_user_fields
from src.services.communities.consentimento import parse_birth_date
from src.services.legal import versoes
from src.services.legal.aceite import accept_terms, get_legal_status, set_birth_day, validate_signup_legal
from src.tests.services.mcp_apoio import (  # noqa: F401  (fixtures)
    adulto,
    aplicacao,
    cliente_mcp,
    conectar,
    fabrica,
    texto,
)

TODAY = date(2026, 12, 23)


async def _set(db, user_id, month, day=None):
    user = await db.get(User, user_id)
    user.birth_month = month
    user.birth_day = day
    db.add(user)
    await db.commit()
    return user


async def _expect_422(db, user_id, day):
    with pytest.raises(HTTPException) as e:
        await set_birth_day(db, user_id, day, today=TODAY)
    assert e.value.status_code == 422
    assert e.value.detail["code"] == "BIRTH_MONTH_REQUIRED"
    return e.value.detail["message"]


async def test_invalid_day_for_month_is_422_and_not_written(db, regular_user):
    await _set(db, regular_user.id, "2000-02")
    assert await _expect_422(db, regular_user.id, 30) == "Data de nascimento inválida."
    assert (await db.get(User, regular_user.id)).birth_day is None


async def test_leap_day_only_in_leap_year(db, regular_user):
    await _set(db, regular_user.id, "2001-02")
    await _expect_422(db, regular_user.id, 29)


async def test_without_birth_month_is_422(db, regular_user):
    await _set(db, regular_user.id, None)
    assert await _expect_422(db, regular_user.id, 10) == "Informe o dia, o mês e o ano de nascimento."
    assert (await db.get(User, regular_user.id)).birth_day is None


async def test_legacy_garbage_month_is_422_and_nothing_written(db, regular_user):
    await _set(db, regular_user.id, "abc")
    await _expect_422(db, regular_user.id, 10)
    user = await db.get(User, regular_user.id)
    assert (user.birth_month, user.birth_day) == ("abc", None)


async def test_future_date_is_422(db, regular_user):
    await _set(db, regular_user.id, "2026-12")
    await _expect_422(db, regular_user.id, 24)


async def test_sets_day_and_can_be_corrected_without_touching_month(db, regular_user):
    await _set(db, regular_user.id, "2000-02")
    s = await set_birth_day(db, regular_user.id, 29, today=TODAY)
    assert (s.birth_day_known, s.birthday) == (True, "02-29")
    user = await db.get(User, regular_user.id)
    assert (user.birth_month, user.birth_day) == ("2000-02", 29)

    s = await set_birth_day(db, regular_user.id, 28, today=TODAY)
    assert (s.birth_day_known, s.birthday) == (True, "02-28")
    again = await get_legal_status(db, regular_user.id, today=TODAY)
    assert (again.birth_day_known, again.birthday) == (True, "02-28")
    assert (await db.get(User, regular_user.id)).birth_month == "2000-02"


async def test_status_without_day_is_unknown(db, regular_user):
    await _set(db, regular_user.id, "2000-02")
    s = await get_legal_status(db, regular_user.id, today=TODAY)
    assert (s.birth_day_known, s.birthday) == (False, None)


async def test_status_with_invalid_stored_day_is_unknown(db, regular_user):
    await _set(db, regular_user.id, "2001-02", 29)
    s = await get_legal_status(db, regular_user.id, today=TODAY)
    assert (s.birth_day_known, s.birthday) == (False, None)


async def test_callers_pass_the_day_to_the_age_rule(db, regular_user):
    # 16º aniversário hoje: liberado; um dia depois: bloqueado.
    await _set(db, regular_user.id, "2010-12", 23)
    assert (await get_legal_status(db, regular_user.id, today=TODAY)).state == "pending"
    await _set(db, regular_user.id, "2010-12", 24)
    assert (await get_legal_status(db, regular_user.id, today=TODAY)).state == "blocked_age"


@pytest.mark.parametrize(
    "month, days",
    [("2000-04", 30), ("2000-02", 29), ("2001-02", 28), ("2000-05", 31), (None, None), ("abc", None)],
)
async def test_status_reports_days_of_own_birth_month(db, regular_user, month, days):
    await _set(db, regular_user.id, month)
    s = await get_legal_status(db, regular_user.id, today=TODAY)
    assert s.birth_month_days == days
    assert "birth_month" not in s.model_dump()


# -- rota ---------------------------------------------------------------------


async def test_route_puts_day_for_current_user(db, regular_user):
    await _set(db, regular_user.id, "2000-05")
    app = FastAPI()
    app.include_router(legal_router, prefix="/api/v1/legal")
    app.dependency_overrides[get_db_session] = lambda: db
    app.dependency_overrides[get_authenticated_non_api_token_user] = lambda: regular_user
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.put("/api/v1/legal/me/birth-day", json={"birth_day": 10})
        assert r.status_code == 200, r.text
        assert r.json()["birthday"] == "05-10" and r.json()["birth_day_known"] is True
        bad = await c.put("/api/v1/legal/me/birth-day", json={"birth_day": 32})
        assert bad.status_code == 422
        s = await c.get("/api/v1/legal/status")
        assert s.json()["birthday"] == "05-10"
        assert s.json()["birth_month_days"] == 31 and "birth_month" not in s.json()
    app.dependency_overrides.clear()


# -- dia fora do intervalo ou de tipo errado -----------------------------------

VERSOES = {"terms_version": versoes.TERMS_VERSION, "privacy_version": versoes.PRIVACY_VERSION}


@pytest.mark.parametrize("day", [10**20, -(10**20), 2**40])
def test_parse_birth_date_with_huge_day_is_invalid(day):
    with pytest.raises(ValueError, match="dia inválido"):
        parse_birth_date("2000-05", day, TODAY)


@pytest.mark.parametrize("day", [10**20, True])
async def test_route_huge_or_boolean_day_is_422_and_not_written(db, regular_user, day):
    await _set(db, regular_user.id, "2000-05")
    app = FastAPI()
    app.include_router(legal_router, prefix="/api/v1/legal")
    app.dependency_overrides[get_db_session] = lambda: db
    app.dependency_overrides[get_authenticated_non_api_token_user] = lambda: regular_user
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.put("/api/v1/legal/me/birth-day", json={"birth_day": day})
    app.dependency_overrides.clear()
    assert r.status_code == 422, r.text
    assert (await db.get(User, regular_user.id)).birth_day is None


@pytest.mark.parametrize(
    "modelo, resto",
    [
        (BirthDayUpdate, {}),
        (TermsAccept, {**VERSOES, "faith_consent": True}),
        (ConsentAccept, {}),
        (UserCreate, {"username": "dia", "email": "dia@test.com", "password": "x"}),
    ],
)
def test_models_reject_boolean_day(modelo, resto):
    with pytest.raises(ValidationError):
        modelo.model_validate({**resto, "birth_day": True})
    assert modelo.model_validate({**resto, "birth_day": 10}).birth_day == 10


@pytest.mark.parametrize("day", [0, 32, 10**20])
async def test_accept_and_signup_reject_day_out_of_range(db, regular_user, day):
    await _set(db, regular_user.id, None)
    dados = {**VERSOES, "faith_consent": True, "birth_month": "2000-05", "birth_day": day}
    cadastro = UserCreate(username="dia", email="dia@test.com", password="x", **dados)
    with pytest.raises(HTTPException) as no_cadastro:
        validate_signup_legal(cadastro, today=TODAY)
    with pytest.raises(HTTPException) as no_aceite:
        await accept_terms(db, regular_user.id, TermsAccept(**dados), today=TODAY)
    for e in (no_cadastro, no_aceite):
        assert (e.value.status_code, e.value.detail["code"]) == (422, "BIRTH_MONTH_REQUIRED")
    assert (await db.get(User, regular_user.id)).birth_day is None


# -- não-vazamento ------------------------------------------------------------


def _com_dia() -> User:
    return User(
        id=77, username="dia", first_name="Dia", last_name="Teste", email="dia@test.com",
        password="x", user_uuid="user_dia", creation_date=str(datetime.now()),
        update_date=str(datetime.now()), birth_month="2000-05", birth_day=10,
    )


@pytest.mark.parametrize("modelo", [UserRead, UserReadPublic, UserReadAuthor, PublicUser])
def test_schemas_de_usuario_nao_expoem_o_dia(modelo):
    dump = modelo.model_validate(_com_dia()).model_dump()
    assert "birth_day" not in dump and "birthday" not in dump
    assert "05-10" not in str(dump)
    assert "birth_day" not in modelo.model_json_schema().get("properties", {})


async def test_lista_de_usuarios_do_admin_nao_expoe_o_dia(db, org, admin_user, regular_user, mock_request):
    from src.services.orgs.users import get_organization_users

    await _set(db, regular_user.id, "2000-05", 10)
    with patch("src.services.orgs.users.is_org_member", return_value=True), patch(
        "src.security.superadmin.is_user_superadmin", return_value=False
    ), patch("src.security.org_auth.is_org_admin", return_value=True):
        result = await get_organization_users(mock_request, org.id, db, admin_user, limit=100)
    assert result["items"]
    texto = str([i.model_dump() for i in result["items"]])
    assert "birth_day" not in texto and "birthday" not in texto and "05-10" not in texto


async def test_mcp_quem_sou_nao_expoe_o_dia(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    await _set(db, regular_user.id, "1990-01", 10)
    token = await conectar(aplicacao, org, ["caderno.ler"])
    async with cliente_mcp(aplicacao, token) as sessao:
        resultado = await sessao.call_tool("quem_sou", {})
    assert not resultado.is_error
    saida = f"{resultado.structured_content} {texto(resultado)}"
    assert "birth_day" not in saida and "birthday" not in saida and "01-10" not in saida


def test_contexto_mcp_usa_public_user_sem_o_dia():
    dump = PublicUser(**_com_dia().model_dump()).model_dump()
    assert "birth_day" not in dump and "birthday" not in dump


def test_anonimizacao_zera_o_dia():
    user = _com_dia()
    scrub_user_fields(user, "agora")
    assert (user.birth_month, user.birth_day) == (None, None)
