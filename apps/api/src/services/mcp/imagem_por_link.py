"""Imagem por link (``imagem_url``) para as ferramentas MCP de escrita.

O servidor baixa a imagem que a pessoa indicou, com proteção contra SSRF (o
link nunca pode fazer a API falar com a rede interna):

- só ``https://``, sem usuário/senha no endereço e só na porta 443;
- o nome é resolvido aqui e **todos** os endereços precisam ser públicos (fora
  de privado, loopback, link-local, reservado, multicast, não especificado,
  CGNAT, documentação etc., inclusive IPv6 com IPv4 embutido);
- a conexão vai para o IP conferido (``Host`` e SNI com o nome, o certificado é
  verificado contra o nome): um DNS que mude de resposta depois da conferência
  (DNS rebinding) não muda o destino;
- redirecionamentos são seguidos à mão (no máximo :data:`MAX_REDIRECIONAMENTOS`),
  e cada destino passa pelas mesmas conferências; um cliente novo por salto
  (nenhuma conexão TLS de um nome é reaproveitada para outro);
- o limite de :data:`~src.services.mcp.config.IMAGEM_MAX_BYTES` vale durante a
  leitura (não confia em ``Content-Length``) e há um tempo total
  (:data:`TEMPO_TOTAL`);
- o tipo real vem da assinatura dos bytes (png, jpeg ou webp); o Pillow regrava
  a imagem depois (``imagens._limpar``), como na imagem em base64.

Sem proxy do ambiente (``trust_env=False``) e sem cookies. Nada do conteúdo vai
para o log. Os testes trocam :func:`_resolver` e :func:`_transporte`.
"""

import asyncio
import ipaddress
import socket
from typing import Optional, Tuple
from urllib.parse import urljoin, urlsplit

import httpx

from src.services.mcp.config import IMAGEM_MAX_BYTES
from src.services.mcp.imagens import MSG_ASSINATURA, MSG_GRANDE, _normalizar_tipo
from src.services.notes import attachments as anexos

MAX_REDIRECIONAMENTOS = 3
TEMPO_TOTAL = 15.0
_TEMPO_POR_ETAPA = 10.0
_MAX_URL = 2000

MSG_LINK = "Link de imagem inválido: use um endereço https:// público (porta 443, sem usuário e senha)."
MSG_LINK_INTERNO = "Esse link não aponta para um endereço público da internet; a imagem não foi baixada."
MSG_LINK_FALHOU = "Não foi possível baixar a imagem desse link."
MSG_LINK_REDIRECIONA = "O link redireciona vezes demais."
MSG_LINK_DEMORA = "O link demorou demais para responder."
MSG_LINK_TIPO = "O link não é de uma imagem png, jpeg ou webp."

_FORMATO_TIPO = {"PNG": "png", "JPEG": "jpeg", "WEBP": "webp"}
_REDIRECIONAMENTOS = {301, 302, 303, 307, 308}

# Redes que nunca são destino, além do que ``is_global`` já exclui.
_REDES_PROIBIDAS = tuple(
    ipaddress.ip_network(r)
    for r in (
        "0.0.0.0/8", "100.64.0.0/10", "192.0.0.0/24", "198.18.0.0/15",
        "64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32", "fec0::/10", "::/96",
    )
)


class LinkRecusado(ValueError):
    """Recusa com mensagem em português (vira ``RecusaMcp`` na ferramenta)."""


def endereco_publico(ip: "ipaddress.IPv4Address | ipaddress.IPv6Address") -> bool:
    """Se ``ip`` é um destino público da internet (IPv4 embutido em IPv6 conferido como IPv4)."""
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return endereco_publico(ip.ipv4_mapped)
        if ip.sixtofour is not None or ip.teredo is not None or ip.is_site_local:
            return False
    if any(ip in rede for rede in _REDES_PROIBIDAS if rede.version == ip.version):
        return False
    return bool(
        ip.is_global
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_unspecified
    )


async def _resolver(host: str) -> list[str]:
    """Endereços de ``host`` (substituível nos testes)."""
    infos = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return [info[4][0] for info in infos]


def _transporte() -> httpx.AsyncBaseTransport:
    """Transporte HTTP (substituível nos testes por ``httpx.MockTransport``)."""
    return httpx.AsyncHTTPTransport(retries=0)


def _conferir_url(url: str) -> Tuple[str, str]:
    """``url`` aceitável -> (nome em ASCII/IDNA, caminho com a consulta)."""
    if not isinstance(url, str) or not url or len(url) > _MAX_URL or any(c.isspace() or ord(c) < 32 for c in url):
        raise LinkRecusado(MSG_LINK)
    try:
        partes = urlsplit(url)
        porta = partes.port
        host = partes.hostname
    except ValueError:
        raise LinkRecusado(MSG_LINK) from None
    if partes.scheme.lower() != "https" or not host or partes.username or partes.password:
        raise LinkRecusado(MSG_LINK)
    if porta not in (None, 443):
        raise LinkRecusado(MSG_LINK)
    try:
        ipaddress.ip_address(host)
    except ValueError:
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            raise LinkRecusado(MSG_LINK) from None
    caminho = partes.path or "/"
    if partes.query:
        caminho += "?" + partes.query
    return host, caminho


async def _ip_conferido(host: str) -> str:
    """O IP público para onde a conexão vai; recusa se algum endereço do nome não for público."""
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        enderecos = [literal]
    else:
        try:
            brutos = await _resolver(host)
        except OSError:
            raise LinkRecusado(MSG_LINK_FALHOU) from None
        try:
            # "fe80::1%eth0": a zona some antes da conferência.
            enderecos = [ipaddress.ip_address(str(b).split("%", 1)[0]) for b in brutos]
        except ValueError:
            raise LinkRecusado(MSG_LINK_INTERNO) from None
    if not enderecos:
        raise LinkRecusado(MSG_LINK_FALHOU)
    if not all(endereco_publico(ip) for ip in enderecos):
        raise LinkRecusado(MSG_LINK_INTERNO)
    return str(enderecos[0])


async def _um_salto(url: str) -> Tuple[Optional[str], Optional[bytes]]:
    """Uma requisição: (próximo endereço, None) num redirecionamento, ou (None, bytes)."""
    host, caminho = _conferir_url(url)
    ip = await _ip_conferido(host)
    alvo = f"[{ip}]" if ":" in ip else ip
    async with httpx.AsyncClient(
        transport=_transporte(), follow_redirects=False, trust_env=False, timeout=_TEMPO_POR_ETAPA
    ) as cliente:
        pedido = cliente.build_request(
            "GET",
            f"https://{alvo}{caminho}",
            headers={
                "Host": host,
                "Accept": "image/png, image/jpeg, image/webp",
                # Sem compressão: o limite vale sobre os bytes que chegam, e não há bomba de gzip.
                "Accept-Encoding": "identity",
                "User-Agent": "Discipulei",
            },
            extensions={"sni_hostname": host},
        )
        resposta = await cliente.send(pedido, stream=True)
        try:
            if resposta.status_code in _REDIRECIONAMENTOS:
                destino = resposta.headers.get("location")
                if not destino:
                    raise LinkRecusado(MSG_LINK_FALHOU)
                return urljoin(url, destino), None
            if resposta.status_code != 200:
                raise LinkRecusado(MSG_LINK_FALHOU)
            tamanho = resposta.headers.get("content-length")
            if tamanho and tamanho.isdigit() and int(tamanho) > IMAGEM_MAX_BYTES:
                raise LinkRecusado(MSG_GRANDE)
            dados = bytearray()
            async for pedaco in resposta.aiter_bytes():
                dados += pedaco
                if len(dados) > IMAGEM_MAX_BYTES:
                    raise LinkRecusado(MSG_GRANDE)
            return None, bytes(dados)
        finally:
            await resposta.aclose()


async def baixar_imagem(url: str, tipo: Optional[str] = None) -> Tuple[bytes, str]:
    """Baixa a imagem de ``url`` com as proteções do módulo -> (bytes, "png"|"jpeg"|"webp").

    ``tipo`` (opcional) precisa bater com a assinatura dos bytes. Recusa com
    :class:`LinkRecusado` (mensagem em português).
    """
    esperado = _normalizar_tipo(tipo) if tipo else None
    atual = (url or "").strip()
    try:
        async with asyncio.timeout(TEMPO_TOTAL):
            for _ in range(MAX_REDIRECIONAMENTOS + 1):
                proximo, dados = await _um_salto(atual)
                if proximo is None:
                    break
                atual = proximo
            else:
                raise LinkRecusado(MSG_LINK_REDIRECIONA)
    except TimeoutError:
        raise LinkRecusado(MSG_LINK_DEMORA) from None
    except httpx.HTTPError:
        raise LinkRecusado(MSG_LINK_FALHOU) from None
    except OSError:
        raise LinkRecusado(MSG_LINK_FALHOU) from None
    if not dados:
        raise LinkRecusado(MSG_LINK_TIPO)
    formato = anexos._sniff(dados)
    if formato not in _FORMATO_TIPO:
        raise LinkRecusado(MSG_LINK_TIPO)
    if esperado is not None and esperado != formato:
        raise LinkRecusado(MSG_ASSINATURA)
    return dados, _FORMATO_TIPO[formato]
