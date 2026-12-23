"""Situação legal e aceite de termos (N60, tarefa 3)."""

from datetime import date

import pytest
from fastapi import HTTPException
from sqlmodel import select

from src.db.legal import TermsAccept, TermsAcceptance
from src.db.users import User
from src.services.legal import aceite, versoes
from src.services.legal.aceite import accept_terms, get_legal_status, is_legacy


def _months_ago(years: int, extra_months: int = 0) -> str:
    t = date.today()
    idx = t.year * 12 + (t.month - 1) - years * 12 - extra_months
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


ADULT = _months_ago(30)
MINOR15 = _months_ago(15, 3)


def _body(**kw):
    base = dict(terms_version=versoes.TERMS_VERSION, privacy_version=versoes.PRIVACY_VERSION, faith_consent=True, birth_month=ADULT, birth_day=15)
    base.update(kw)
    return TermsAccept(**base)


async def _rows(db, user_id):
    return (await db.execute(
        select(TermsAcceptance).where(TermsAcceptance.user_id == user_id).order_by(TermsAcceptance.id)
    )).scalars().all()


async def _set_birth(db, user_id, value):
    user = await db.get(User, user_id)
    user.birth_month = value
    db.add(user)
    await db.commit()


async def test_new_user_is_pending_and_needs_age(db, regular_user):
    s = await get_legal_status(db, regular_user.id)
    assert (s.state, s.needs_age, s.legacy) == ("pending", True, False)


async def test_accept_records_row_and_birth_month(db, regular_user):
    s = await accept_terms(db, regular_user.id, _body())
    assert s.state == "ok"
    assert (await db.get(User, regular_user.id)).birth_month == ADULT
    assert len(await _rows(db, regular_user.id)) == 1


async def test_accept_without_birth_month_when_already_known(db, regular_user):
    await _set_birth(db, regular_user.id, ADULT)
    s = await accept_terms(db, regular_user.id, _body(birth_month=None))
    assert s.state == "ok"
    assert s.needs_age is False


async def test_accept_requires_birth_month_when_unknown(db, regular_user):
    with pytest.raises(HTTPException) as exc:
        await accept_terms(db, regular_user.id, _body(birth_month=None))
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "BIRTH_MONTH_REQUIRED"


async def test_faith_consent_is_required(db, regular_user):
    with pytest.raises(HTTPException) as exc:
        await accept_terms(db, regular_user.id, _body(faith_consent=False))
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "FAITH_CONSENT_REQUIRED"
    assert await _rows(db, regular_user.id) == []


async def test_under_16_is_blocked_and_no_acceptance_row(db, regular_user):
    s = await accept_terms(db, regular_user.id, _body(birth_month=MINOR15))
    assert s.state == "blocked_age"
    assert (await db.get(User, regular_user.id)).birth_month == MINOR15
    assert await _rows(db, regular_user.id) == []


async def test_block_lifts_after_16th_birthday(db, regular_user):
    await _set_birth(db, regular_user.id, "2010-12")
    db.add(TermsAcceptance(user_id=regular_user.id, terms_version=versoes.TERMS_VERSION, privacy_version=versoes.PRIVACY_VERSION,
                           faith_consent=True, accepted_at="2026-01-01T00:00:00+00:00"))
    await db.commit()
    assert (await get_legal_status(db, regular_user.id, today=date(2026, 12, 22))).state == "blocked_age"
    assert (await get_legal_status(db, regular_user.id, today=date(2027, 1, 1))).state == "ok"


async def test_version_bump_requires_new_acceptance(db, regular_user, monkeypatch):
    assert (await accept_terms(db, regular_user.id, _body())).state == "ok"
    anterior = versoes.TERMS_VERSION
    monkeypatch.setattr(versoes, "TERMS_VERSION", anterior + 1)
    s = await get_legal_status(db, regular_user.id)
    assert s.state == "pending"
    assert s.terms_version == anterior + 1
    with pytest.raises(HTTPException) as exc:
        await accept_terms(db, regular_user.id, _body(terms_version=anterior))
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "TERMS_VERSION_OUTDATED"
    assert (await accept_terms(db, regular_user.id, _body(terms_version=anterior + 1))).state == "ok"
    assert len(await _rows(db, regular_user.id)) == 2


async def test_acceptance_is_append_only(db, regular_user):
    await accept_terms(db, regular_user.id, _body())
    first = (await _rows(db, regular_user.id))[0]
    snapshot = (first.id, first.accepted_at)
    await accept_terms(db, regular_user.id, _body())
    rows = await _rows(db, regular_user.id)
    assert len(rows) == 2
    assert (rows[0].id, rows[0].accepted_at) == snapshot


async def test_legacy_flag_is_reported(db, regular_user):
    user = await db.get(User, regular_user.id)
    user.terms_legacy = True
    db.add(user)
    await db.commit()
    s = await get_legal_status(db, regular_user.id)
    assert s.legacy is True
    assert is_legacy(user) is True


async def test_invalid_stored_birth_month_counts_as_unknown(db, regular_user):
    await _set_birth(db, regular_user.id, "2026-13")
    s = await get_legal_status(db, regular_user.id)
    assert (s.state, s.needs_age) == ("pending", True)

    with pytest.raises(HTTPException) as e:
        await accept_terms(db, regular_user.id, _body(birth_month=None))
    assert e.value.detail["code"] == "BIRTH_MONTH_REQUIRED"

    s = await accept_terms(db, regular_user.id, _body())
    assert s.state == "ok"
    assert (await db.get(User, regular_user.id)).birth_month == ADULT


async def test_accept_without_day_when_no_birth_data_is_422(db, regular_user):
    with pytest.raises(HTTPException) as e:
        await accept_terms(db, regular_user.id, _body(birth_day=None))
    assert e.value.status_code == 422
    assert e.value.detail["code"] == "BIRTH_MONTH_REQUIRED"
    assert e.value.detail["message"] == "Informe o dia, o mês e o ano de nascimento."
    assert await _rows(db, regular_user.id) == []


async def test_accept_with_full_date_stores_day(db, regular_user):
    s = await accept_terms(db, regular_user.id, _body(birth_month="2000-05", birth_day=10))
    assert s.state == "ok"
    user = await db.get(User, regular_user.id)
    assert (user.birth_month, user.birth_day) == ("2000-05", 10)
    assert (s.birth_day_known, s.birthday) == (True, "05-10")


async def test_accept_with_invalid_full_date_is_422(db, regular_user):
    with pytest.raises(HTTPException) as e:
        await accept_terms(db, regular_user.id, _body(birth_month="2000-02", birth_day=30))
    assert e.value.status_code == 422
    assert e.value.detail["message"] == "Data de nascimento inválida."
    assert (await db.get(User, regular_user.id)).birth_month is None


async def test_accept_with_month_already_known_does_not_ask_for_day(db, regular_user):
    await _set_birth(db, regular_user.id, ADULT)
    s = await accept_terms(db, regular_user.id, _body(birth_month=None, birth_day=None))
    assert s.state == "ok"
    assert (s.birth_day_known, s.birthday) == (False, None)
    assert (await db.get(User, regular_user.id)).birth_day is None


async def test_exact_age_blocks_day_before_16th_birthday(db, regular_user):
    today = date(2026, 12, 23)
    await accept_terms(db, regular_user.id, _body(birth_month="2010-12", birth_day=23), today=today)
    assert (await get_legal_status(db, regular_user.id, today=today)).state == "ok"


async def test_exact_age_blocks_one_day_short(db, regular_user):
    today = date(2026, 12, 23)
    s = await accept_terms(db, regular_user.id, _body(birth_month="2010-12", birth_day=24), today=today)
    assert s.state == "blocked_age"
    assert await _rows(db, regular_user.id) == []
