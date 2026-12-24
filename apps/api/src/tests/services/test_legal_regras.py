from datetime import date
from pathlib import Path
import re
import pytest
from src.services.communities.consentimento import (
    MIN_SIGNUP_AGE,
    is_adult,
    meets_min_age,
    parse_birth_date,
)
from src.services.legal import versoes

WEB = Path(__file__).resolve().parents[5] / "apps" / "web" / "content" / "legal"

def _cabecalho(nome):
    if not WEB.exists():
        pytest.skip("apps/web não está ao lado da API")
    texto = (WEB / f"{nome}.md").read_text(encoding="utf-8")
    versao = int(re.search(r"^versao:\s*(\d+)\s*$", texto, re.M).group(1))
    return versao, texto

def test_min_age_constant():
    assert MIN_SIGNUP_AGE == 16

def test_meets_min_age_month_after_16th_birthday():
    assert meets_min_age("2010-12", date(2026, 12, 22)) is False
    assert meets_min_age("2010-12", date(2027, 1, 1)) is True
    assert meets_min_age("2010-11", date(2026, 12, 22)) is True
    assert meets_min_age(None, date(2026, 12, 22)) is False
    assert meets_min_age("abc", date(2026, 12, 22)) is False

def test_versions_match_web_texts():
    assert _cabecalho("termos")[0] == versoes.TERMS_VERSION
    assert _cabecalho("privacidade")[0] == versoes.PRIVACY_VERSION

def test_texts_are_marked_as_proposal():
    for nome in ("termos", "privacidade"):
        texto = _cabecalho(nome)[1]
        assert "PROPOSTA — o dono revisa e decide" in texto
        assert "[DONO:" in texto

TOPICOS_PRIVACIDADE = ["## Quem trata os seus dados", "## Quais dados", "## Para que usamos",
    "## Base legal", "## Com quem compartilhamos", "## Seus direitos", "## Idade mínima",
    "## Por quanto tempo guardamos", "## Cookies", "## Mudanças nesta política"]
TOPICOS_TERMOS = ["## Quem pode usar", "## Sua conta", "## O que você publica",
    "## Regras de convivência", "## Exclusão da conta", "## Mudanças nestes termos", "## Foro"]

def test_texts_cover_required_topics():
    for t in TOPICOS_PRIVACIDADE:
        assert t in _cabecalho("privacidade")[1]
    for t in TOPICOS_TERMOS:
        assert t in _cabecalho("termos")[1]


def test_parse_birth_date_valida_data_real():
    hoje = date(2026, 12, 23)
    assert parse_birth_date("2004-02", 29, hoje) == date(2004, 2, 29)
    with pytest.raises(ValueError):
        parse_birth_date("2007-02", 29, hoje)
    with pytest.raises(ValueError):
        parse_birth_date("2010-04", 31, hoje)
    with pytest.raises(ValueError):
        parse_birth_date("2026-12", 24, hoje)


def test_meets_min_age_exata_com_dia():
    hoje = date(2026, 12, 23)
    assert meets_min_age("2010-12", hoje, 23) is True
    assert meets_min_age("2010-12", hoje, 24) is False
    assert meets_min_age("2010-12", hoje) is False


def test_is_adult_exata_com_dia():
    hoje = date(2026, 12, 23)
    assert is_adult("2008-12", hoje, 23) is True
    assert is_adult("2008-12", hoje, None) is False


def test_is_adult_nascido_em_29_de_fevereiro():
    assert is_adult("2008-02", date(2026, 2, 28), 29) is False
    assert is_adult("2008-02", date(2026, 3, 1), 29) is True


def test_dia_invalido_cai_na_regra_do_mes():
    hoje = date(2026, 12, 23)
    assert meets_min_age("2010-12", hoje, 40) is False
    assert meets_min_age("2010-11", hoje, 40) is True
