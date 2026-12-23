"""Apoio dos testes de rota: dá à pessoa de teste um aceite atual (N60)."""

from datetime import date

from src.db.legal import TermsAccept
from src.services.legal import versoes
from src.services.legal.aceite import accept_terms


def _adult_birth_month(today: date) -> str:
    return f"{today.year - 30:04d}-{today.month:02d}"


async def aceitar(db, user_id: int) -> None:
    """Registra o aceite vigente pelo serviço (sem atalho na trava)."""
    await accept_terms(
        db,
        user_id,
        TermsAccept(
            terms_version=versoes.TERMS_VERSION,
            privacy_version=versoes.PRIVACY_VERSION,
            faith_consent=True,
            birth_month=_adult_birth_month(date.today()),
            birth_day=15,
        ),
    )
