"""Campos de apresentação da área da comunidade (N59): seção, ordem, frase,
ícone e cor. As listas são literais de propósito: um teste do web as lê por
regex para garantir paridade com a interface."""

from typing import Optional

from fastapi import HTTPException
from sqlalchemy import case
from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.services.communities.publicacao import community_group_restricted_clause, pinned_first_order

SECOES = ("comunidade", "discipulos", "homens_mulheres", "desafios")
ICONES = ("book-open", "heart-handshake", "message-circle-question", "sun", "users", "calendar", "pen-line", "church", "flame", "sprout", "compass", "library", "scroll-text", "mountain", "star", "trophy", "flag", "hand-heart", "lightbulb", "megaphone")
CORES = ("areia", "oliva", "ceu", "terra", "vinho", "mel", "pedra", "musgo")
FRASE_MAX = 90
# Teto da ordem: o painel usa 0..9999; a API dá folga, mas nada que estoure o
# inteiro do banco (Integer de 32 bits).
ORDEM_MAX = 1_000_000

_CHAVES = ("secao", "ordem", "frase", "icone", "cor")


def _erro(msg: str) -> HTTPException:
    return HTTPException(status_code=400, detail=msg)


def validar_campos_area(dados: dict) -> dict:
    """Valida e normaliza só as chaves de área presentes em ``dados``.

    Texto é aparado e ``""`` vira ``None``. Valor fora da regra: 400.
    """
    saida: dict = {}
    for chave in _CHAVES:
        if chave not in dados:
            continue
        valor = dados[chave]
        if chave == "ordem":
            if valor is not None and (isinstance(valor, bool) or not isinstance(valor, int)):
                raise _erro("Ordem inválida.")
            if valor is not None and not 0 <= valor <= ORDEM_MAX:
                raise _erro(f"A ordem vai de 0 a {ORDEM_MAX}.")
            saida[chave] = valor
            continue
        if valor is not None:
            if not isinstance(valor, str):
                raise _erro("Valor inválido.")
            valor = valor.strip() or None
        if valor is not None:
            if chave == "secao" and valor not in SECOES:
                raise _erro("Seção inválida.")
            if chave == "icone" and valor not in ICONES:
                raise _erro("Ícone inválido.")
            if chave == "cor" and valor not in CORES:
                raise _erro("Cor inválida.")
            if chave == "frase":
                if len(valor) > FRASE_MAX:
                    raise _erro(f"A frase pode ter no máximo {FRASE_MAX} caracteres.")
                if "<" in valor or ">" in valor:
                    raise _erro("A frase não pode conter HTML.")
        saida[chave] = valor
    return saida


class AreaVitrine(SQLModel):
    """Só metadados da área, para a página de entrada. Nunca conteúdo."""

    community_uuid: str
    name: str
    secao: Optional[str] = None
    ordem: Optional[int] = None
    frase: Optional[str] = None
    icone: Optional[str] = None
    cor: Optional[str] = None
    thumbnail_image: str = ""


async def listar_vitrine(db: AsyncSession, org_id: int) -> list[AreaVitrine]:
    """Áreas abertas a todo membro: públicas, sem curso e sem grupo de usuários.

    Caminho público de propósito (não passa por ``check_resource_access``).
    Ordem: fixadas, depois ``ordem`` (nulos no fim), depois ``creation_date``.
    """
    linhas = (await db.execute(
        select(Community)
        .where(
            Community.org_id == org_id,
            Community.public.is_(True),  # type: ignore[attr-defined]
            Community.course_id.is_(None),  # type: ignore[union-attr]
            ~community_group_restricted_clause(),
        )
        .order_by(
            *pinned_first_order(),
            case((Community.ordem.is_(None), 1), else_=0),  # type: ignore[union-attr]
            Community.ordem.asc(),  # type: ignore[union-attr]
            Community.creation_date.asc(),
        )
    )).scalars().all()
    return [
        AreaVitrine(
            community_uuid=c.community_uuid, name=c.name, secao=c.secao, ordem=c.ordem,
            frase=c.frase, icone=c.icone, cor=c.cor, thumbnail_image=c.thumbnail_image or "",
        )
        for c in linhas
    ]
