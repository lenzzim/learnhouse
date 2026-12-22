"""Campos de apresentação da área da comunidade (N59): seção, ordem, frase,
ícone e cor. As listas são literais de propósito: um teste do web as lê por
regex para garantir paridade com a interface."""

from fastapi import HTTPException

SECOES = ("comunidade", "discipulos", "homens_mulheres", "desafios")
ICONES = ("book-open", "heart-handshake", "message-circle-question", "sun", "users", "calendar", "pen-line", "church", "flame", "sprout", "compass", "library", "scroll-text", "mountain", "star", "trophy", "flag", "hand-heart", "lightbulb", "megaphone")
CORES = ("areia", "oliva", "ceu", "terra", "vinho", "mel", "pedra", "musgo")
FRASE_MAX = 90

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
