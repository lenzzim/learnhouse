from datetime import date
from pathlib import Path
import re
import pytest
from src.services.communities.consentimento import MIN_SIGNUP_AGE, meets_min_age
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
