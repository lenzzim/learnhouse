"""N59: campos de área (seção, ordem, frase, ícone, cor) e validação."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from src.db.communities.communities import Community, CommunityUpdate
from src.services.communities.areas import (
    CORES,
    FRASE_MAX,
    ORDEM_MAX,
    ICONES,
    SECOES,
    validar_campos_area,
)
from src.services.communities.communities import update_community


def test_listas_fixas():
    assert ORDEM_MAX == 1_000_000
    assert SECOES == ("comunidade", "discipulos", "homens_mulheres", "desafios")
    assert FRASE_MAX == 90
    assert len(ICONES) >= 15 and len(CORES) >= 6


def test_valida_secao_icone_cor_e_frase():
    ok = validar_campos_area(
        {"secao": "discipulos", "ordem": 2, "frase": "  Uma frase  ",
         "icone": ICONES[0], "cor": CORES[0]}
    )
    assert ok["frase"] == "Uma frase"
    assert ok["secao"] == "discipulos"
    assert validar_campos_area({"frase": ""})["frase"] is None
    for ruim in (
        {"secao": "x"},
        {"icone": "x"},
        {"cor": "#fff"},
        {"frase": "a" * 91},
        {"frase": "oi <b>x</b>"},
    ):
        with pytest.raises(HTTPException) as exc:
            validar_campos_area(ruim)
        assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_update_community_grava_campos_novos(db, org, admin_user, mock_request):
    community = Community(
        org_id=org.id, name="Área A", community_uuid="community_n59",
        creation_date="2024-01-01", update_date="2024-01-01",
    )
    db.add(community)
    await db.commit()
    with patch(
        "src.services.communities.communities.check_resource_access",
        new_callable=AsyncMock,
    ):
        lido = await update_community(
            mock_request, "community_n59",
            CommunityUpdate(secao="desafios", ordem=3, frase="Frase da Área A",
                            icone=ICONES[1], cor=CORES[1]),
            admin_user, db,
        )
        assert (lido.secao, lido.ordem, lido.frase, lido.icone, lido.cor) == (
            "desafios", 3, "Frase da Área A", ICONES[1], CORES[1])
        with pytest.raises(HTTPException) as exc:
            await update_community(
                mock_request, "community_n59", CommunityUpdate(icone="nada"),
                admin_user, db,
            )
        assert exc.value.status_code == 400


def test_ordem_fica_entre_zero_e_um_milhao():
    assert validar_campos_area({"ordem": 0})["ordem"] == 0
    assert validar_campos_area({"ordem": ORDEM_MAX})["ordem"] == ORDEM_MAX
    assert validar_campos_area({"ordem": None})["ordem"] is None
    for ruim in (-1, ORDEM_MAX + 1, 2**63, True, "3"):
        with pytest.raises(HTTPException) as exc:
            validar_campos_area({"ordem": ruim})
        assert exc.value.status_code == 400, ruim
