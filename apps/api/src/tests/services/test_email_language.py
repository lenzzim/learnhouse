"""Tests for src/services/email/language.py: which language org-less emails use."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src.db.organization_config import OrganizationConfig
from src.db.users import AnonymousUser
from src.services.email.language import get_email_language
from src.services.users.password_reset import send_reset_password_code_platform


async def _set_lang(db, org_id, lang):
    db.add(
        OrganizationConfig(
            org_id=org_id,
            config={"customization": {"general": {"default_language": lang}}},
        )
    )
    await db.commit()


def _tenancy(monkeypatch, value):
    config = SimpleNamespace(hosting_config=SimpleNamespace(tenancy=value))
    monkeypatch.setattr(
        "src.services.email.language.get_learnhouse_config", lambda: config
    )


async def test_org_language_is_used_when_org_given(db, org):
    await _set_lang(db, org.id, "pt")
    assert await get_email_language(db, org.id) == "pt"


async def test_single_tenancy_without_org_uses_the_community_language(db, org, monkeypatch):
    _tenancy(monkeypatch, "single")
    await _set_lang(db, org.id, "pt")
    assert await get_email_language(db) == "pt"


async def test_single_tenancy_without_config_falls_back_to_english(db, monkeypatch):
    _tenancy(monkeypatch, "single")
    assert await get_email_language(db) == "en"


async def test_multi_tenancy_without_org_stays_english(db, org, monkeypatch):
    _tenancy(monkeypatch, "multi")
    await _set_lang(db, org.id, "pt")
    assert await get_email_language(db) == "en"


async def test_platform_password_reset_is_sent_in_the_community_language(
    db, org, admin_user, monkeypatch
):
    _tenancy(monkeypatch, "single")
    await _set_lang(db, org.id, "pt")
    with patch(
        "src.services.users.password_reset._get_redis_connection",
        return_value=MagicMock(),
    ), patch(
        "src.services.users.password_reset.get_base_url_from_request",
        return_value="https://x.test",
    ), patch(
        "src.services.users.password_reset.send_password_reset_email_platform",
        return_value=True,
    ) as send:
        await send_reset_password_code_platform(
            MagicMock(), db, AnonymousUser(), admin_user.email
        )
    assert send.call_args.kwargs["lang"] == "pt"


async def test_account_deleted_email_is_sent_in_the_community_language(
    db, org, admin_user, mock_request, monkeypatch
):
    from datetime import datetime
    from unittest.mock import AsyncMock

    from src.db.users import User
    from src.services.users.users import delete_user_by_id

    _tenancy(monkeypatch, "single")
    await _set_lang(db, org.id, "pt")
    db.add(
        User(
            id=10,
            username="deleteme",
            first_name="Delete",
            last_name="Me",
            email="deleteme@test.com",
            password="hashed",
            user_uuid="user_deleteme",
            creation_date=str(datetime.now()),
            update_date=str(datetime.now()),
        )
    )
    await db.commit()
    with patch(
        "src.services.users.users.authorization_verify_if_user_is_anon",
        new_callable=AsyncMock,
    ), patch(
        "src.services.users.users.authorization_verify_based_on_roles_and_authorship",
        new_callable=AsyncMock,
    ), patch(
        "src.services.users.emails.send_account_deleted_email", return_value=True
    ) as send:
        await delete_user_by_id(mock_request, db, admin_user, 10)
    assert send.call_args.kwargs["lang"] == "pt"
