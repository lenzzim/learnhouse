"""Imagem por link (``imagem_url``): download com proteção contra SSRF (relatório de 23/12/2026).

Nada aqui usa a rede: o resolvedor de nomes e o transporte HTTP são trocados em
todos os testes (por padrão, falham), e cada teste diz o que o "DNS" responde e
o que o "servidor" devolve, com ``httpx.MockTransport``.
"""

import asyncio
import io
import ipaddress

import httpx
import pytest

from src.services.mcp import imagem_por_link as link
from src.services.mcp.config import IMAGEM_MAX_BYTES

PUBLICO = "93.184.216.34"


def _png() -> bytes:
    from PIL import Image

    saida = io.BytesIO()
    Image.new("RGB", (4, 4), (10, 120, 200)).save(saida, format="PNG")
    return saida.getvalue()


def _gif() -> bytes:
    from PIL import Image

    saida = io.BytesIO()
    Image.new("RGB", (4, 4)).save(saida, format="GIF")
    return saida.getvalue()


@pytest.fixture(autouse=True)
def sem_rede(monkeypatch):
    """Por padrão, qualquer tentativa de resolver nome ou abrir conexão falha o teste."""

    async def resolver_proibido(host):
        raise AssertionError(f"resolveu {host} sem o teste pedir")

    def transporte_proibido():
        raise AssertionError("abriu conexão sem o teste pedir")

    monkeypatch.setattr(link, "_resolver", resolver_proibido)
    monkeypatch.setattr(link, "_transporte", transporte_proibido)


class Rede:
    """DNS e servidor falsos: ``dns`` nome -> [ips]; ``rotas`` (ip, caminho) -> resposta."""

    def __init__(self, monkeypatch, dns, rotas):
        self.dns = dns
        self.rotas = rotas
        self.pedidos: list[httpx.Request] = []
        self.resolvidos: list[str] = []

        async def resolver(host):
            self.resolvidos.append(host)
            resposta = self.dns[host]
            return resposta() if callable(resposta) else resposta

        async def tratar(pedido: httpx.Request):
            self.pedidos.append(pedido)
            resposta = self.rotas[(pedido.url.host, pedido.url.raw_path.decode())](pedido)
            return await resposta if asyncio.iscoroutine(resposta) else resposta

        monkeypatch.setattr(link, "_resolver", resolver)
        monkeypatch.setattr(link, "_transporte", lambda: httpx.MockTransport(tratar))


def _imagem(dados=None, **cabecalhos):
    return lambda _pedido: httpx.Response(200, content=_png() if dados is None else dados, headers=cabecalhos)


def _vai_para(destino):
    return lambda _pedido: httpx.Response(302, headers={"location": destino})


async def _recusa(url, mensagem, tipo=None):
    with pytest.raises(link.LinkRecusado) as erro:
        await link.baixar_imagem(url, tipo)
    assert str(erro.value) == mensagem


# -- endereço público ---------------------------------------------------------


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "127.8.8.8", "10.0.0.1", "172.16.5.4", "192.168.1.1", "169.254.169.254", "0.0.0.0",
    "0.1.2.3", "100.64.0.1", "192.0.0.8", "192.0.2.1", "198.18.0.1", "198.51.100.1", "203.0.113.9",
    "224.0.0.1", "239.255.255.250", "240.0.0.1", "255.255.255.255",
    "::", "::1", "fe80::1", "fc00::1", "fd12:3456::1", "fec0::1", "ff02::1", "2001:db8::1",
    "::ffff:127.0.0.1", "::ffff:10.0.0.1", "::ffff:169.254.169.254", "::127.0.0.1",
    "64:ff9b::a00:1", "2002:7f00:1::1", "2001:0:4136:e378:8000:63bf:3fff:fdd2",
])
def test_enderecos_que_nao_sao_publicos(ip):
    assert not link.endereco_publico(ipaddress.ip_address(ip))


@pytest.mark.parametrize("ip", [PUBLICO, "8.8.8.8", "1.1.1.1", "2606:4700:4700::1111", "::ffff:8.8.8.8"])
def test_enderecos_publicos(ip):
    assert link.endereco_publico(ipaddress.ip_address(ip))


# -- endereço do link ---------------------------------------------------------


@pytest.mark.parametrize("url", [
    "http://imagens.exemplo.test/a.png",
    "ftp://imagens.exemplo.test/a.png",
    "javascript:alert(1)",
    "file:///etc/passwd",
    "https://usuario:senha@imagens.exemplo.test/a.png",
    "https://imagens.exemplo.test:8443/a.png",
    "https://imagens.exemplo.test:80/a.png",
    "https:///a.png",
    "https://imagens.exemplo.test/a b.png",
    "",
    "https://exemplo.test/" + "a" * 2000,
])
async def test_link_que_nao_e_https_publico_e_recusado_sem_rede(url):
    await _recusa(url, link.MSG_LINK)


@pytest.mark.parametrize("url", [
    "https://127.0.0.1/a.png",
    "https://169.254.169.254/latest/meta-data",
    "https://[::1]/a.png",
    "https://[::ffff:10.0.0.1]/a.png",
    "https://0.0.0.0/a.png",
])
async def test_ip_interno_no_link_e_recusado_sem_resolver_nem_conectar(url):
    await _recusa(url, link.MSG_LINK_INTERNO)


@pytest.mark.parametrize("resposta", [["10.0.0.5"], [PUBLICO, "192.168.0.1"], ["::1"], ["fe80::1%eth0"]])
async def test_nome_que_resolve_para_ip_interno_e_recusado_antes_de_conectar(monkeypatch, resposta):
    rede = Rede(monkeypatch, {"interno.exemplo.test": resposta}, {})
    await _recusa("https://interno.exemplo.test/a.png", link.MSG_LINK_INTERNO)
    assert rede.pedidos == []


# -- download -----------------------------------------------------------------


async def test_baixa_pelo_ip_conferido_com_nome_no_host_e_no_sni(monkeypatch):
    rede = Rede(monkeypatch, {"imagens.exemplo.test": [PUBLICO]}, {(PUBLICO, "/capa.png?v=2"): _imagem()})
    dados, tipo = await link.baixar_imagem("https://imagens.exemplo.test/capa.png?v=2")
    assert (dados, tipo) == (_png(), "png")
    pedido = rede.pedidos[0]
    assert pedido.url.scheme == "https" and pedido.url.host == PUBLICO
    assert pedido.headers["host"] == "imagens.exemplo.test"
    assert pedido.extensions["sni_hostname"] == "imagens.exemplo.test"
    assert pedido.headers["accept-encoding"] == "identity"
    assert "cookie" not in pedido.headers and "authorization" not in pedido.headers


async def test_ipv6_publico_vai_entre_colchetes(monkeypatch):
    ip = "2606:4700:4700::1111"
    rede = Rede(monkeypatch, {"v6.exemplo.test": [ip]}, {(ip, "/a.png"): _imagem()})
    assert (await link.baixar_imagem("https://v6.exemplo.test/a.png"))[1] == "png"
    assert rede.pedidos[0].url.host == ip


async def test_dns_rebinding_nao_muda_o_destino(monkeypatch):
    """O nome é resolvido uma vez por salto e a conexão vai para esse IP, mesmo que o DNS mude depois."""
    respostas = iter([[PUBLICO], ["127.0.0.1"]])
    rede = Rede(monkeypatch, {"vira.exemplo.test": lambda: next(respostas)}, {(PUBLICO, "/a.png"): _imagem()})
    await link.baixar_imagem("https://vira.exemplo.test/a.png")
    assert rede.resolvidos == ["vira.exemplo.test"]
    assert [p.url.host for p in rede.pedidos] == [PUBLICO]


async def test_redirecionamento_e_conferido_de_novo(monkeypatch):
    rede = Rede(
        monkeypatch,
        {"curto.exemplo.test": [PUBLICO], "cdn.exemplo.test": ["8.8.4.4"], "interno.exemplo.test": ["10.1.2.3"]},
        {
            (PUBLICO, "/ok"): _vai_para("https://cdn.exemplo.test/img.png"),
            ("8.8.4.4", "/img.png"): _imagem(),
            (PUBLICO, "/interno"): _vai_para("https://interno.exemplo.test/admin"),
            (PUBLICO, "/metadados"): _vai_para("https://169.254.169.254/latest/meta-data"),
            (PUBLICO, "/http"): _vai_para("http://cdn.exemplo.test/img.png"),
            (PUBLICO, "/relativo"): _vai_para("/ok"),
        },
    )
    assert (await link.baixar_imagem("https://curto.exemplo.test/ok"))[1] == "png"
    assert rede.pedidos[-1].headers["host"] == "cdn.exemplo.test"
    assert rede.pedidos[-1].extensions["sni_hostname"] == "cdn.exemplo.test"
    await _recusa("https://curto.exemplo.test/interno", link.MSG_LINK_INTERNO)
    await _recusa("https://curto.exemplo.test/metadados", link.MSG_LINK_INTERNO)
    await _recusa("https://curto.exemplo.test/http", link.MSG_LINK)
    assert (await link.baixar_imagem("https://curto.exemplo.test/relativo"))[1] == "png"
    assert all(p.url.host in (PUBLICO, "8.8.4.4") for p in rede.pedidos)


async def test_redirecionamentos_demais(monkeypatch):
    rotas = {(PUBLICO, f"/{i}"): _vai_para(f"/{i + 1}") for i in range(10)}
    rede = Rede(monkeypatch, {"loop.exemplo.test": [PUBLICO]}, rotas)
    await _recusa("https://loop.exemplo.test/0", link.MSG_LINK_REDIRECIONA)
    assert len(rede.pedidos) == link.MAX_REDIRECIONAMENTOS + 1


async def test_limite_de_5_mb_vale_durante_a_leitura(monkeypatch):
    grande = _png() + b"\0" * IMAGEM_MAX_BYTES

    async def em_pedacos():
        for i in range(0, len(grande), 65536):
            yield grande[i:i + 65536]

    Rede(monkeypatch, {"x.exemplo.test": [PUBLICO]}, {
        # Sem Content-Length (resposta em pedaços), com um Content-Length mentiroso e com um grande demais.
        (PUBLICO, "/sem"): lambda _p: httpx.Response(200, content=em_pedacos()),
        (PUBLICO, "/mente"): lambda _p: httpx.Response(200, content=em_pedacos(), headers={"content-length": "10"}),
        (PUBLICO, "/declara"): lambda _p: httpx.Response(
            200, content=b"x", headers={"content-length": str(IMAGEM_MAX_BYTES + 1)}
        ),
    })
    for caminho in ("/sem", "/mente", "/declara"):
        await _recusa(f"https://x.exemplo.test{caminho}", "Imagem grande demais: o máximo é 5 MB.")


async def test_tempo_total(monkeypatch):
    monkeypatch.setattr(link, "TEMPO_TOTAL", 0.05)

    async def devagar(_pedido):
        await asyncio.sleep(5)
        return httpx.Response(200, content=_png())

    Rede(monkeypatch, {"lento.exemplo.test": [PUBLICO]}, {(PUBLICO, "/a.png"): devagar})
    await _recusa("https://lento.exemplo.test/a.png", link.MSG_LINK_DEMORA)


async def test_tipo_real_pela_assinatura(monkeypatch):
    Rede(monkeypatch, {"x.exemplo.test": [PUBLICO]}, {
        (PUBLICO, "/pagina"): _imagem(b"<html>oi</html>", **{"content-type": "image/png"}),
        (PUBLICO, "/gif"): _imagem(_gif()),
        (PUBLICO, "/vazio"): _imagem(b""),
        (PUBLICO, "/png"): _imagem(),
    })
    await _recusa("https://x.exemplo.test/pagina", link.MSG_LINK_TIPO)
    await _recusa("https://x.exemplo.test/gif", link.MSG_LINK_TIPO)
    await _recusa("https://x.exemplo.test/vazio", link.MSG_LINK_TIPO)
    await _recusa("https://x.exemplo.test/png", "A imagem não é do tipo informado.", tipo="jpeg")
    assert (await link.baixar_imagem("https://x.exemplo.test/png", "image/png"))[1] == "png"


async def test_erro_do_servidor_ou_da_conexao(monkeypatch):
    def cai(_pedido):
        raise httpx.ConnectError("recusada")

    Rede(monkeypatch, {"x.exemplo.test": [PUBLICO]}, {
        (PUBLICO, "/404"): lambda _p: httpx.Response(404),
        (PUBLICO, "/cai"): cai,
        (PUBLICO, "/sem-destino"): lambda _p: httpx.Response(302),
    })
    for caminho in ("/404", "/cai", "/sem-destino"):
        await _recusa(f"https://x.exemplo.test{caminho}", link.MSG_LINK_FALHOU)


async def test_nome_que_nao_resolve(monkeypatch):
    async def nao_existe(_host):
        raise OSError("nome desconhecido")

    monkeypatch.setattr(link, "_resolver", nao_existe)
    await _recusa("https://nao-existe.exemplo.test/a.png", link.MSG_LINK_FALHOU)
