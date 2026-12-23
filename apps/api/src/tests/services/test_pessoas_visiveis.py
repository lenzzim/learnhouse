"""Regras puras do aceite de "Pessoas visíveis" (N55, etapa 1)."""

from datetime import date, datetime

import pytest
from fastapi import HTTPException
from sqlmodel import select

from src.db.communities.social import CommunityProfile, CommunityProfileConsent, ConsentAccept
from src.db.user_organizations import UserOrganization
from src.db.users import User
from src.services.communities import consentimento

from src.services.communities.consentimento import (
    ADULT_AGE,
    CONSENT_VERSION,
    accept_consent,
    consented_user_ids,
    get_consent_status,
    is_adult,
    parse_birth_month,
    revoke_consent,
)


def _months_ago(years: int, extra_months: int = 0) -> str:
    t = date.today()
    idx = t.year * 12 + (t.month - 1) - years * 12 - extra_months
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


ADULT = _months_ago(30)
MINOR = _months_ago(10)


async def _consent_rows(db, user_id):
    return (await db.execute(
        select(CommunityProfileConsent).where(CommunityProfileConsent.user_id == user_id)
    )).scalars().all()


async def _profile(db, user_id, org_id):
    return (await db.execute(
        select(CommunityProfile).where(CommunityProfile.user_id == user_id, CommunityProfile.org_id == org_id)
    )).scalars().first()


def test_constants():
    assert CONSENT_VERSION == 1
    assert ADULT_AGE == 18


def test_is_adult_requires_month_after_18th_birthday():
    assert is_adult("2008-12", date(2026, 12, 14)) is False
    assert is_adult("2008-12", date(2027, 1, 1)) is True
    assert is_adult("2008-11", date(2026, 12, 14)) is True


def test_is_adult_false_when_missing_or_invalid():
    assert is_adult(None, date(2026, 12, 14)) is False
    assert is_adult("", date(2026, 12, 14)) is False
    assert is_adult("abc", date(2026, 12, 14)) is False


def test_parse_birth_month_ok():
    assert parse_birth_month("2008-05") == (2008, 5)


@pytest.mark.parametrize(
    "value", ["2026-13", "2999-01", "19-05", "2026/05", "2026-00", "1899-12", "2008-12\n", "٢٠٠٨-١٢", None, 2008]
)
def test_parse_birth_month_rejects_invalid(value):
    with pytest.raises(ValueError):
        parse_birth_month(value)


def test_parse_birth_month_boundaries_with_today():
    today = date(2026, 12, 1)
    assert parse_birth_month("2026-12", today) == (2026, 12)
    with pytest.raises(ValueError):
        parse_birth_month("2027-01", today)


def test_is_adult_boundary_exactly_on_first_of_month_and_future():
    assert is_adult("2008-12", date(2026, 12, 1)) is False
    assert is_adult("2008-12", date(2027, 1, 1)) is True
    assert is_adult("2999-01", date(2026, 12, 14)) is False
    assert is_adult("2027-01", date(2026, 12, 14)) is False


# ---------------------------------------------------------------------------
# Serviço do aceite
# ---------------------------------------------------------------------------


async def test_accept_adult_creates_consent_and_profile_row(db, org, regular_user):
    r = await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    assert r.state == "accepted" and r.version == CONSENT_VERSION and r.birth_month == ADULT
    p = await _profile(db, regular_user.id, org.id)
    assert p is not None and p.visible is True and p.bio == ""
    assert len(await _consent_rows(db, regular_user.id)) == 1


async def test_accept_minor_stores_age_but_not_consent(db, org, regular_user):
    r = await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=MINOR, birth_day=15))
    assert r.state == "underage"
    assert await _consent_rows(db, regular_user.id) == []
    user = (await db.execute(select(User).where(User.id == regular_user.id))).scalars().first()
    assert user.birth_month == MINOR


async def test_accept_without_age_returns_needs_age(db, org, regular_user):
    r = await accept_consent(db, regular_user, org.id, ConsentAccept())
    assert r.state == "needs_age" and r.birth_month is None
    assert await _consent_rows(db, regular_user.id) == []
    assert (await get_consent_status(db, regular_user, org.id)).state == "needs_age"


async def test_accept_uses_stored_birth_month(db, org, regular_user):
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=MINOR, birth_day=15))
    user = (await db.execute(select(User).where(User.id == regular_user.id))).scalars().first()
    user.birth_month = ADULT
    db.add(user)
    await db.commit()
    assert (await accept_consent(db, regular_user, org.id, ConsentAccept())).state == "accepted"


@pytest.mark.parametrize("bad", ["2026-13", "abc", "2999-01", "2008-12\n"])
async def test_accept_invalid_month_is_422(db, org, regular_user, bad):
    with pytest.raises(HTTPException) as exc:
        await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=bad, birth_day=15))
    assert exc.value.status_code == 422
    assert await _consent_rows(db, regular_user.id) == []
    user = (await db.execute(select(User).where(User.id == regular_user.id))).scalars().first()
    assert user.birth_month is None


async def test_revoke_sets_revoked_at_and_hides(db, org, regular_user):
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    r = await revoke_consent(db, regular_user, org.id)
    assert r.state == "revoked"
    row = (await _consent_rows(db, regular_user.id))[0]
    assert row.revoked_at
    assert (await _profile(db, regular_user.id, org.id)).visible is False
    assert await consented_user_ids(db, org.id) == set()


async def test_accept_again_after_revoke_clears_revoked_at(db, org, regular_user):
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    await revoke_consent(db, regular_user, org.id)
    r = await accept_consent(db, regular_user, org.id, ConsentAccept())
    assert r.state == "accepted"
    rows = await _consent_rows(db, regular_user.id)
    assert len(rows) == 1 and rows[0].revoked_at is None
    assert (await _profile(db, regular_user.id, org.id)).visible is True
    assert await consented_user_ids(db, org.id) == {regular_user.id}


async def test_first_accept_sets_first_accepted_at_equal_to_accepted_at(db, org, regular_user):
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    row = (await _consent_rows(db, regular_user.id))[0]
    assert row.first_accepted_at and row.first_accepted_at == row.accepted_at


async def test_accept_again_after_revoke_keeps_first_accepted_at(db, org, regular_user):
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    first = (await _consent_rows(db, regular_user.id))[0].first_accepted_at
    assert first
    await revoke_consent(db, regular_user, org.id)
    await accept_consent(db, regular_user, org.id, ConsentAccept())
    rows = await _consent_rows(db, regular_user.id)
    assert len(rows) == 1 and rows[0].first_accepted_at == first


async def test_reaccept_after_version_bump_keeps_first_accepted_at(db, org, regular_user):
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    row = (await _consent_rows(db, regular_user.id))[0]
    first = row.first_accepted_at
    assert first
    row.version = 0
    db.add(row)
    await db.commit()
    await accept_consent(db, regular_user, org.id, ConsentAccept())
    rows = await _consent_rows(db, regular_user.id)
    assert len(rows) == 1 and rows[0].first_accepted_at == first
    assert rows[0].version == CONSENT_VERSION


async def test_minor_never_gets_first_accepted_at(db, org, regular_user):
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=MINOR, birth_day=15))
    assert await _consent_rows(db, regular_user.id) == []


async def test_consent_in_org_a_not_valid_in_org_b(db, org, other_org, regular_user, user_role):
    db.add(UserOrganization(user_id=regular_user.id, org_id=other_org.id, role_id=user_role.id,
                            creation_date=str(datetime.now()), update_date=str(datetime.now())))
    await db.commit()
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    assert (await get_consent_status(db, regular_user, other_org.id)).state == "pending"
    assert await consented_user_ids(db, other_org.id) == set()
    assert await consented_user_ids(db, org.id) == {regular_user.id}


async def test_version_bump_makes_state_pending(db, org, regular_user, monkeypatch):
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    monkeypatch.setattr(consentimento, "CONSENT_VERSION", 2)
    r = await get_consent_status(db, regular_user, org.id)
    assert r.state == "pending" and r.version == 2
    assert await consented_user_ids(db, org.id) == set()


async def test_correcting_age_changes_state_immediately(db, org, regular_user):
    assert (await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=MINOR, birth_day=15))).state == "underage"
    assert (await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))).state == "accepted"
    assert await consented_user_ids(db, org.id) == {regular_user.id}
    r = await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=MINOR, birth_day=15))
    assert r.state == "underage"
    assert await consented_user_ids(db, org.id) == set()
    assert (await get_consent_status(db, regular_user, org.id)).state == "underage"
    assert (await _profile(db, regular_user.id, org.id)).visible is False


async def test_consented_user_ids_requires_membership_and_filters_ids(db, org, regular_user, admin_user):
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    await accept_consent(db, admin_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    assert await consented_user_ids(db, org.id, [regular_user.id]) == {regular_user.id}
    row = (await db.execute(select(UserOrganization).where(
        UserOrganization.user_id == regular_user.id, UserOrganization.org_id == org.id))).scalars().first()
    await db.delete(row)
    await db.commit()
    assert await consented_user_ids(db, org.id) == {admin_user.id}


async def test_revoke_without_consent_row_creates_nothing_and_reports_state(db, org, regular_user):
    r = await revoke_consent(db, regular_user, org.id)
    assert r.state == "needs_age"
    assert await _consent_rows(db, regular_user.id) == []
    assert await _profile(db, regular_user.id, org.id) is None
    user = (await db.execute(select(User).where(User.id == regular_user.id))).scalars().first()
    user.birth_month = ADULT
    db.add(user)
    await db.commit()
    r = await revoke_consent(db, regular_user, org.id)
    assert r.state == "pending"
    assert await _consent_rows(db, regular_user.id) == []


async def test_revoke_then_version_bump_reads_pending(db, org, regular_user, monkeypatch):
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    assert (await revoke_consent(db, regular_user, org.id)).state == "revoked"
    monkeypatch.setattr(consentimento, "CONSENT_VERSION", 2)
    assert (await get_consent_status(db, regular_user, org.id)).state == "pending"


# ---------------------------------------------------------------------------
# O portão de visibilidade é o aceite (Task 3)
# ---------------------------------------------------------------------------

from src.db.communities.social import ProfileUpdate, UserFollow  # noqa: E402
from src.services.communities import social  # noqa: E402
from src.tests.services.test_comunidade_social import (  # noqa: E402,F401
    C_GERAL,
    _req,
    _user,
    mundo,
    sem_efeitos_externos,
)


async def _forcar_aceite(db, user, org, birth_month):
    """Linha de aceite + coluna visible gravadas à força, sem passar por accept_consent."""
    row = (await db.execute(select(User).where(User.id == user.id))).scalars().first()
    row.birth_month = birth_month
    db.add(row)
    db.add(CommunityProfileConsent(user_id=user.id, org_id=org.id, version=CONSENT_VERSION,
                                   accepted_at=str(datetime.now())))
    p = await _profile(db, user.id, org.id)
    if p is None:
        p = CommunityProfile(user_id=user.id, org_id=org.id, visible=True, bio="", creation_date=str(datetime.now()))
    p.visible = True
    db.add(p)
    await db.commit()


async def test_unconsented_people_not_listed_or_found_by_link(db, mundo):
    m, org = mundo, mundo["org"]
    # Perfil com bio mas sem aceite: nem lista nem link.
    await social.update_my_profile(db, m["inscrito"], org.id, ProfileUpdate(bio="Servo"))
    assert await social.list_people(db, m["membro"], org.id) == []
    with pytest.raises(HTTPException) as exc:
        await social.get_person(db, m["membro"], org.id, "user_inscrito")
    assert exc.value.status_code == 404
    # O dono ainda se vê.
    assert (await social.get_person(db, m["inscrito"], org.id, "user_inscrito")).bio == "Servo"


async def test_minor_never_listed_searched_followed_feed_or_mentionable(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    await _forcar_aceite(db, m["inscrito"], org, MINOR)
    db.add(UserFollow(follower_id=m["membro"].id, followed_id=m["inscrito"].id, org_id=org.id,
                      creation_date=str(datetime.now())))
    await db.commit()
    assert await social.list_people(db, m["membro"], org.id) == []
    assert await social.list_people(db, m["membro"], org.id, q="inscrito") == []
    assert await social.list_people(db, m["membro"], org.id, only_following=True) == []
    assert await social.get_following_feed(_req(), db, m["membro"], org.id) == []
    assert await social.mention_candidates(_req(), db, m["membro"], C_GERAL, "") == []
    with pytest.raises(HTTPException) as exc:
        await social.get_person(db, m["membro"], org.id, "user_inscrito")
    assert exc.value.status_code == 404
    # Sem idade, também.
    await _forcar_aceite(db, m["maria"], org, None)
    assert await social.list_people(db, m["membro"], org.id) == []
    assert await social.mention_candidates(_req(), db, m["membro"], C_GERAL, "") == []


async def test_revoked_person_leaves_list_feed_and_mention_candidates_but_follow_stays(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    await accept_consent(db, m["inscrito"], org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    await social.follow_person(db, m["membro"], org.id, "user_inscrito")
    assert [p.username for p in await social.list_people(db, m["membro"], org.id)] == ["inscrito"]
    assert len(await social.get_following_feed(_req(), db, m["membro"], org.id)) == 1
    assert [c.username for c in await social.mention_candidates(_req(), db, m["membro"], C_GERAL, "")] == ["inscrito"]

    await revoke_consent(db, m["inscrito"], org.id)
    assert await social.list_people(db, m["membro"], org.id) == []
    assert await social.get_following_feed(_req(), db, m["membro"], org.id) == []
    assert await social.mention_candidates(_req(), db, m["membro"], C_GERAL, "") == []
    follows = (await db.execute(select(UserFollow).where(
        UserFollow.follower_id == m["membro"].id, UserFollow.followed_id == m["inscrito"].id))).scalars().all()
    assert len(follows) == 1

    await accept_consent(db, m["inscrito"], org.id, ConsentAccept())
    assert len(await social.get_following_feed(_req(), db, m["membro"], org.id)) == 1


async def test_old_client_put_visible_true_does_not_expose(db, mundo):
    m, org = mundo, mundo["org"]
    mine = await social.update_my_profile(db, m["inscrito"], org.id, ProfileUpdate(visible=True, bio="Oi"))
    assert mine.visible is False and mine.bio == "Oi"
    assert (await _profile(db, m["inscrito"].id, org.id)).visible is False
    assert await _consent_rows(db, m["inscrito"].id) == []
    assert await social.list_people(db, m["membro"], org.id) == []
    with pytest.raises(HTTPException) as exc:
        await social.get_person(db, m["membro"], org.id, "user_inscrito")
    assert exc.value.status_code == 404


async def test_my_profile_visible_reflects_consent(db, mundo):
    m, org = mundo, mundo["org"]
    assert (await social.get_my_profile(db, m["inscrito"], org.id)).visible is False
    await accept_consent(db, m["inscrito"], org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    assert (await social.get_my_profile(db, m["inscrito"], org.id)).visible is True
    await revoke_consent(db, m["inscrito"], org.id)
    assert (await social.get_my_profile(db, m["inscrito"], org.id)).visible is False
    # Coluna divergente do aceite: vale o aceite.
    p = await _profile(db, m["inscrito"].id, org.id)
    p.visible = True
    db.add(p)
    await db.commit()
    assert (await social.get_my_profile(db, m["inscrito"], org.id)).visible is False


# ---------------------------------------------------------------------------
# Participantes da conversa também passam pelo portão (mention_candidates)
# ---------------------------------------------------------------------------

from src.db.communities.discussion_comments import DiscussionComment  # noqa: E402


async def _comentar(db, discussion, author_id, uuid, moderation_state=None):
    db.add(DiscussionComment(discussion_id=discussion.id, author_id=author_id, content="oi",
                             comment_uuid=uuid, moderation_state=moderation_state,
                             creation_date=str(datetime.now()), update_date=str(datetime.now())))
    await db.commit()


async def _candidatos(db, m, discussion):
    cands = await social.mention_candidates(_req(), db, m["membro"], C_GERAL, "", discussion.discussion_uuid)
    return sorted(c.username for c in cands)


async def test_thread_participants_minor_is_not_a_mention_candidate(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    d = m["d_geral"]  # autor: inscrito
    await _forcar_aceite(db, m["inscrito"], org, MINOR)
    await _forcar_aceite(db, m["maria"], org, None)
    await _comentar(db, d, m["maria"].id, "comment_maria")
    assert await _candidatos(db, m, d) == []


async def test_thread_participants_revoked_is_not_a_mention_candidate(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    d = m["d_geral"]
    await accept_consent(db, m["inscrito"], org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    await accept_consent(db, m["admin"], org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    await _comentar(db, d, m["admin"].id, "comment_admin")
    assert await _candidatos(db, m, d) == ["admin", "inscrito"]
    await revoke_consent(db, m["admin"], org.id)
    assert await _candidatos(db, m, d) == ["inscrito"]


async def test_thread_participants_unconsented_adult_is_not_a_candidate(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    d = m["d_geral"]
    await _comentar(db, d, m["ana"].id, "comment_ana")
    assert await _candidatos(db, m, d) == []


async def test_thread_participants_with_hidden_profile_are_not_candidates(db, mundo, user_role, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    m["carla"] = await _user(db, org, id=30, username="carla", role_id=user_role.id)
    for u in ("inscrito", "admin", "carla"):
        await accept_consent(db, m[u], org.id, ConsentAccept(birth_month=ADULT, birth_day=15))
    d = m["d_geral"]
    await _comentar(db, d, m["admin"].id, "comment_admin", moderation_state="hidden")
    await _comentar(db, d, m["carla"].id, "comment_carla")
    p = await _profile(db, m["carla"].id, org.id)
    p.moderation_state = "hidden"
    db.add(p)
    await db.commit()
    assert "carla" not in await _candidatos(db, m, d)
    assert await _candidatos(db, m, d) == ["admin", "inscrito"]
    # Discussão oculta: ninguém entra por ser participante; quem é candidato é só por perfil.
    d.moderation_state = "hidden"
    db.add(d)
    await db.commit()
    assert "carla" not in await _candidatos(db, m, d)


# ---------------------------------------------------------------------------
# Seguidores públicos (N55 etapa 1): só o número, nunca a lista
# ---------------------------------------------------------------------------

from src.db.communities.moderacao import UserBlock  # noqa: E402
from src.tests.services.test_comunidade_social import _ligar  # noqa: E402


def _seguir(db, follower, followed, org):
    db.add(UserFollow(follower_id=follower.id, followed_id=followed.id, org_id=org.id,
                      creation_date=str(datetime.now())))


async def test_follower_count_public_to_logged_members(db, mundo):
    m, org = mundo, mundo["org"]
    await _ligar(db, m["inscrito"], org)
    _seguir(db, m["maria"], m["inscrito"], org)
    _seguir(db, m["ana"], m["inscrito"], org)
    await db.commit()
    # Quem vê outra pessoa também recebe o número.
    assert (await social.get_person(db, m["membro"], org.id, "user_inscrito")).follower_count == 2
    assert (await social.get_person(db, m["inscrito"], org.id, "user_inscrito")).follower_count == 2
    listed = await social.list_people(db, m["membro"], org.id)
    assert [(p.username, p.follower_count) for p in listed] == [("inscrito", 2)]
    # Sem seguidores: 0, não None.
    await _ligar(db, m["maria"], org)
    pessoa = await social.get_person(db, m["ana"], org.id, "user_maria")
    assert pessoa.follower_count == 0


async def test_follower_count_excludes_blocked_relation_with_viewer(db, mundo):
    m, org = mundo, mundo["org"]
    await _ligar(db, m["inscrito"], org)
    for f in (m["maria"], m["ana"], m["joao"]):
        _seguir(db, f, m["inscrito"], org)
    # membro bloqueou maria; ana bloqueou membro (os dois sentidos valem).
    db.add(UserBlock(blocker_id=m["membro"].id, blocked_id=m["maria"].id, org_id=org.id,
                     creation_date=str(datetime.now())))
    db.add(UserBlock(blocker_id=m["ana"].id, blocked_id=m["membro"].id, org_id=org.id,
                     creation_date=str(datetime.now())))
    await db.commit()
    assert (await social.get_person(db, m["membro"], org.id, "user_inscrito")).follower_count == 1
    # Quem não tem bloqueio com o leitor vê os três.
    assert (await social.get_person(db, m["inscrito"], org.id, "user_inscrito")).follower_count == 3
    counts = await social._follower_counts(db, org.id, m["membro"].id, [m["inscrito"].id, m["maria"].id])
    assert counts.get(m["inscrito"].id, 0) == 1 and counts.get(m["maria"].id, 0) == 0


async def test_follower_count_excludes_moderation_hidden_followers(db, mundo):
    m, org = mundo, mundo["org"]
    await _ligar(db, m["inscrito"], org)
    await _ligar(db, m["maria"], org)
    _seguir(db, m["maria"], m["inscrito"], org)
    _seguir(db, m["ana"], m["inscrito"], org)  # sem perfil algum: conta
    await db.commit()
    assert (await social.get_person(db, m["membro"], org.id, "user_inscrito")).follower_count == 2
    p = await _profile(db, m["maria"].id, org.id)
    p.moderation_state = "hidden"
    db.add(p)
    await db.commit()
    assert (await social.get_person(db, m["membro"], org.id, "user_inscrito")).follower_count == 1


async def test_reaction_counts_still_author_only(db, mundo):
    m = mundo
    await social.toggle_discussion_faith_reaction(_req(), db, m["membro"], "discussion_geral_inscrito", "amem")
    await social.toggle_discussion_faith_reaction(_req(), db, m["maria"], "discussion_geral_inscrito", "orando")
    visto = await social.get_faith_reactions(_req(), db, m["membro"], "discussion_geral_inscrito")
    assert visto.discussion["amem"].count is None
    assert visto.discussion["orando"].count is None
    autor = await social.get_faith_reactions(_req(), db, m["inscrito"], "discussion_geral_inscrito")
    assert autor.discussion["amem"].count == 1 and autor.discussion["orando"].count == 1


# -- data completa no aceite do perfil (PR 2, Task 6 correção) ----------------


async def _user_row(db, user_id):
    return (await db.execute(select(User).where(User.id == user_id))).scalars().first()


async def test_consent_month_only_without_stored_data_is_422(db, org, regular_user):
    with pytest.raises(HTTPException) as exc:
        await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT))
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "BIRTH_MONTH_REQUIRED"
    assert exc.value.detail["message"] == "Informe o dia, o mês e o ano de nascimento."
    assert (await _user_row(db, regular_user.id)).birth_month is None
    assert await _consent_rows(db, regular_user.id) == []


async def test_consent_day_only_without_stored_data_is_422(db, org, regular_user):
    with pytest.raises(HTTPException) as exc:
        await accept_consent(db, regular_user, org.id, ConsentAccept(birth_day=10))
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "BIRTH_MONTH_REQUIRED"


async def test_consent_full_date_stores_both(db, org, regular_user):
    r = await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT, birth_day=10))
    assert r.state == "accepted"
    user = await _user_row(db, regular_user.id)
    assert (user.birth_month, user.birth_day) == (ADULT, 10)


async def test_consent_invalid_full_date_uses_shared_message(db, org, regular_user):
    with pytest.raises(HTTPException) as exc:
        await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month="2000-02", birth_day=30))
    assert exc.value.status_code == 422
    assert exc.value.detail == {"code": "BIRTH_MONTH_REQUIRED", "message": "Data de nascimento inválida."}
    assert (await _user_row(db, regular_user.id)).birth_month is None


async def test_consent_stored_month_accepts_without_day(db, org, regular_user):
    user = await _user_row(db, regular_user.id)
    user.birth_month = ADULT
    db.add(user)
    await db.commit()
    r = await accept_consent(db, regular_user, org.id, ConsentAccept())
    assert r.state == "accepted"
    r = await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=ADULT))
    assert r.state == "accepted"
    assert (await _user_row(db, regular_user.id)).birth_day is None


async def test_consent_day_only_falls_back_to_stored_month(db, org, regular_user):
    user = await _user_row(db, regular_user.id)
    user.birth_month = ADULT
    db.add(user)
    await db.commit()
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_day=12))
    user = await _user_row(db, regular_user.id)
    assert (user.birth_month, user.birth_day) == (ADULT, 12)


async def test_consent_day_only_invalid_for_stored_month_is_422(db, org, regular_user):
    user = await _user_row(db, regular_user.id)
    user.birth_month = "2000-02"
    db.add(user)
    await db.commit()
    with pytest.raises(HTTPException) as exc:
        await accept_consent(db, regular_user, org.id, ConsentAccept(birth_day=30))
    assert exc.value.detail["message"] == "Data de nascimento inválida."
    assert (await _user_row(db, regular_user.id)).birth_day is None


async def test_consent_changing_month_clears_old_day(db, org, regular_user):
    user = await _user_row(db, regular_user.id)
    user.birth_month, user.birth_day = ADULT, 10
    db.add(user)
    await db.commit()
    other = _months_ago(31)
    await accept_consent(db, regular_user, org.id, ConsentAccept(birth_month=other))
    user = await _user_row(db, regular_user.id)
    assert (user.birth_month, user.birth_day) == (other, None)
