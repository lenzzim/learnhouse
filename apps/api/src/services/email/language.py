"""Which language an outgoing email is written in.

Emails tied to an organization use that organization's default language.
Emails sent without one (platform password reset, org-less signup and
verification) use the community's language when the install hosts a single
organization; a multi-organization install has no single answer, so those stay
in English.
"""

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from config.config import get_learnhouse_config
from src.db.organization_config import OrganizationConfig
from src.services.orgs.orgs import get_org_default_language


async def get_email_language(
    db_session: AsyncSession, org_id: int | None = None
) -> str:
    if org_id is not None:
        statement = select(OrganizationConfig).where(
            OrganizationConfig.org_id == org_id
        )
    elif get_learnhouse_config().hosting_config.tenancy == "single":
        statement = select(OrganizationConfig).order_by(OrganizationConfig.org_id)
    else:
        return "en"
    org_config = (await db_session.execute(statement)).scalars().first()
    return get_org_default_language(org_config)
