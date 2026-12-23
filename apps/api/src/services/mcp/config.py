"""Configuração do MCP do Discipulei (N58, parte 2).

Desligado por padrão: só monta com ``DISCIPULEI_MCP=1`` **e**
``DISCIPULEI_PUBLIC_URL`` definido (sem valor padrão no código).
"""

import hashlib
import os
import re
from urllib.parse import urlparse
from typing import Optional

ESCOPO_CADERNO = "caderno.ler"
ESCOPO_POSTS_MEUS = "posts.meus"
ESCOPO_PUBLICAR = "posts.publicar"
ESCOPO_AVISOS = "avisos.publicar"
ESCOPOS = (ESCOPO_CADERNO, ESCOPO_POSTS_MEUS, ESCOPO_PUBLICAR, ESCOPO_AVISOS)

ACESSO_TTL = 3600
RENOVACAO_TTL = 30 * 86400
CODIGO_TTL = 300
PEDIDO_TTL = 600

LIMITE_PUBLICACOES_DIA = 20
LIMITE_IMAGENS_DIA = 10
# Em memória: produção roda um container só.
LIMITE_CHAMADAS_MINUTO = 60
IMAGEM_MAX_BYTES = 5 * 1024 * 1024
# Corpo de uma chamada MCP: 5 MB de imagem em base64 (~6,7 MB) cabem com folga; o padrão do SDK é 4 MiB.
CORPO_MAX_BYTES = 8 * 1024 * 1024

# Texto da tela de conectar é rascunho até revisão jurídica
# (molde de ``CONSENT_TEXT_IS_DRAFT``).
TEXTO_CONECTAR_E_RASCUNHO = True


def url_publica() -> Optional[str]:
    """URL pública do Discipulei, sem barra final; ``None`` se não definida."""
    valor = (os.environ.get("DISCIPULEI_PUBLIC_URL") or "").strip().rstrip("/")
    return valor or None


def url_recurso_mcp() -> Optional[str]:
    """URL do recurso MCP (``resource`` dos tokens e ``resource_server_url``)."""
    base = url_publica()
    return f"{base}/api/v1/mcp" if base else None


def mcp_ligado() -> bool:
    return os.environ.get("DISCIPULEI_MCP") == "1" and url_publica() is not None


def hash_token(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


_LOOPBACK = {"localhost", "127.0.0.1", "::1"}
_ESQUEMA_PRIVADO = re.compile(r"^[a-z][a-z0-9+\-]*(\.[a-z0-9+\-]+)+$")
_PROIBIDOS = {"javascript", "data", "vbscript", "file", "about", "blob"}
_CONTROLE_OU_ESPACO = re.compile(r"[\x00-\x20\x7f-\x9f]")


def redirect_uri_permitido(uri: str) -> bool:
    """Destino de retorno seguro (RFC 8252): https, http só em loopback, ou
    esquema privado de domínio invertido (``com.exemplo.app:/cb``).

    Nunca ``javascript:``, ``data:`` etc.: o site navega para este endereço.
    """
    if not isinstance(uri, str) or not uri or _CONTROLE_OU_ESPACO.search(uri):
        return False
    try:
        partes = urlparse(uri)
        host = partes.hostname
    except ValueError:
        return False
    esquema = partes.scheme.lower()
    if esquema == "https":
        return bool(host)
    if esquema == "http":
        return host in _LOOPBACK
    if esquema in _PROIBIDOS:
        return False
    return bool(_ESQUEMA_PRIVADO.match(esquema))
