"""Ferramentas MCP de leitura: Caderno, meus posts e programados (N58, parte 2, Task 5).

Cada teste conecta um assistente de verdade (token emitido pelo provedor, fluxo OAuth
completo) e chama a ferramenta registrada pelo cliente MCP do SDK. A configuração
compartilhada fica em ``mcp_apoio``.
"""

from datetime import datetime

from sqlmodel import select

from src.db.communities.communities import Community
from src.db.communities.discussions import Discussion
from src.db.communities.programados import ScheduledPost
from src.db.notes import Note
from src.db.users import User
from src.tests.services.mcp_apoio import (  # noqa: F401  (fixtures)
    adulto,
    aplicacao,
    chamar,
    cliente_mcp,
    conectar,
    fabrica,
    texto,
)

AMBAS = ["caderno.ler", "posts.meus"]


def _agora() -> str:
    return str(datetime.now())


def _doc(texto: str) -> str:
    return (
        '{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"%s"}]}]}' % texto
    )


async def _nota(db, user_id, org_id, uuid, titulo, texto, *, kind="note", tcd=None, dia="2026-12-21", apagada=None):
    nota = Note(
        note_uuid=uuid, user_id=user_id, org_id=org_id, title=titulo, content_json=_doc(texto),
        content_text=texto, kind=kind, tcd_date=tcd, created_at="2026-12-21T10:00:00Z",
        updated_at="2026-12-21T10:00:00Z", created_day=dia, day=dia, deleted_at=apagada,
    )
    db.add(nota)
    await db.commit()
    return nota


async def _espaco(db, org_id, uuid, nome):
    c = Community(
        org_id=org_id, name=nome, description="", public=True, thumbnail_image="",
        community_uuid=uuid, moderation_words=[], creation_date="2026-11-01", update_date="2026-11-01",
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def _post(db, espaco, autor_id, uuid, titulo, texto, *, edits=0, fixado=False, criado="2026-12-20 09:00:00"):
    d = Discussion(
        community_id=espaco.id, org_id=espaco.org_id, author_id=autor_id, discussion_uuid=uuid,
        title=titulo, content=_doc(texto), label="general", edit_count=edits, is_pinned=fixado,
        creation_date=criado, update_date=criado,
    )
    db.add(d)
    await db.commit()
    return d


async def _outra_pessoa(db):
    u = User(
        id=50, username="outra", first_name="Outra", last_name="Pessoa", email="outra@exemplo.test",
        password="x", user_uuid="user_outra", creation_date=_agora(), update_date=_agora(),
    )
    db.add(u)
    await db.commit()
    return u


def _lista(resultado):
    assert not resultado.is_error, texto(resultado)
    return resultado.structured_content["result"]


# -- Caderno ------------------------------------------------------------------


async def test_ferramentas_de_leitura_estao_registradas(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    token = await conectar(aplicacao, org, AMBAS)
    async with cliente_mcp(aplicacao, token) as sessao:
        nomes = {f.name for f in (await sessao.list_tools()).tools}
    assert {
        "caderno_tempo_com_deus", "caderno_notas_do_dia", "caderno_buscar", "caderno_ler_nota",
        "meus_posts", "ler_post", "meus_programados",
    } <= nomes


async def test_tempo_com_deus_do_dia_em_markdown(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_tcd1", "TCD — 21/12/2026", "Salmo 23 me acalmou",
                kind="tcd", tcd="2026-12-21")
    r = await chamar(aplicacao, org, AMBAS, "caderno_tempo_com_deus", {"data": "2026-12-21"})
    assert not r.is_error, texto(r)
    assert r.structured_content == {
        "encontrado": True, "nota": "note_tcd1", "titulo": "TCD — 21/12/2026",
        "texto": "Salmo 23 me acalmou\n", "data": "2026-12-21",
    }


async def test_tcd_inexistente_nao_e_criado(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    r = await chamar(aplicacao, org, AMBAS, "caderno_tempo_com_deus", {"data": "2026-12-19"})
    assert not r.is_error, texto(r)
    assert r.structured_content == {"encontrado": False}
    assert (await db.exec(select(Note))).all() == []


async def test_tcd_na_lixeira_conta_como_inexistente_e_continua_na_lixeira(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_tcd_lix", "TCD", "x", kind="tcd", tcd="2026-12-18",
                apagada="2026-12-19T00:00:00Z")
    r = await chamar(aplicacao, org, AMBAS, "caderno_tempo_com_deus", {"data": "2026-12-18"})
    assert r.structured_content == {"encontrado": False}
    nota = (await db.exec(select(Note))).one()
    await db.refresh(nota)
    assert nota.deleted_at == "2026-12-19T00:00:00Z"


async def test_data_invalida_da_mensagem_em_portugues(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    r = await chamar(aplicacao, org, AMBAS, "caderno_notas_do_dia", {"data": "ontem"})
    assert r.is_error
    assert texto(r) == "Data inválida: use o formato AAAA-MM-DD, por exemplo 2026-12-21."


async def test_notas_do_dia(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_a", "Culto", "pregação", kind="note")
    await _nota(db, regular_user.id, org.id, "note_tcd", "TCD", "oi", kind="tcd", tcd="2026-12-21")
    await _nota(db, regular_user.id, org.id, "note_outro_dia", "Outro dia", "x", dia="2026-12-20")
    await _nota(db, regular_user.id, org.id, "note_lixo", "Lixo", "x", apagada="2026-12-21T11:00:00Z")
    itens = _lista(await chamar(aplicacao, org, AMBAS, "caderno_notas_do_dia", {"data": "2026-12-21"}))
    assert itens == [
        {"nota": "note_tcd", "titulo": "TCD", "tipo": "tcd"},
        {"nota": "note_a", "titulo": "Culto", "tipo": "note"},
    ]


async def test_buscar_sem_lixeira_e_com_limite(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    for i in range(12):
        await _nota(db, regular_user.id, org.id, f"note_f{i}", f"Fé {i}", "texto sobre graça")
    await _nota(db, regular_user.id, org.id, "note_lixo", "Fé na lixeira", "graça", apagada="2026-12-21T11:00:00Z")
    token = await conectar(aplicacao, org, AMBAS)
    async with cliente_mcp(aplicacao, token) as sessao:
        padrao = _lista(await sessao.call_tool("caderno_buscar", {"texto": "graça"}))
        tres = _lista(await sessao.call_tool("caderno_buscar", {"texto": "graça", "limite": 3}))
        enorme = _lista(await sessao.call_tool("caderno_buscar", {"texto": "graça", "limite": 9999}))
        vazio = await sessao.call_tool("caderno_buscar", {"texto": "   "})
    assert len(padrao) == 10 and len(tres) == 3 and len(enorme) == 12
    assert all(i["nota"] != "note_lixo" for i in enorme)
    assert set(padrao[0]) == {"nota", "titulo", "trecho"} and "graça" in padrao[0]["trecho"]
    assert vazio.is_error and texto(vazio) == "Informe o que buscar no Caderno."


async def test_buscar_so_acha_notas_da_propria_pessoa(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    outra = await _outra_pessoa(db)
    await _nota(db, outra.id, org.id, "note_alheia", "Segredo", "palavra-rara")
    assert _lista(await chamar(aplicacao, org, AMBAS, "caderno_buscar", {"texto": "palavra-rara"})) == []


async def test_ler_nota(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_x", "Estudo", "João 3:16", dia="2026-12-20")
    r = await chamar(aplicacao, org, AMBAS, "caderno_ler_nota", {"nota": "note_x"})
    assert not r.is_error, texto(r)
    assert r.structured_content == {"nota": "note_x", "titulo": "Estudo", "texto": "João 3:16\n", "data": "2026-12-20"}


async def test_nota_e_post_de_outra_pessoa_dao_nao_encontrado(aplicacao, db, org, other_org, regular_user):
    await adulto(db, regular_user, org)
    outra = await _outra_pessoa(db)
    await _nota(db, outra.id, org.id, "note_alheia", "Alheia", "x")
    await _nota(db, regular_user.id, other_org.id, "note_outra_org", "Outra org", "x")
    await _nota(db, regular_user.id, org.id, "note_lixeira", "Lixeira", "x", apagada="2026-12-21T11:00:00Z")
    espaco = await _espaco(db, org.id, "community_a", "Geral")
    espaco_b = await _espaco(db, other_org.id, "community_b", "Outro")
    await _post(db, espaco, outra.id, "discussion_alheio", "Alheio", "x")
    await _post(db, espaco_b, regular_user.id, "discussion_outra_org", "Outra org", "x")

    token = await conectar(aplicacao, org, AMBAS)
    async with cliente_mcp(aplicacao, token) as sessao:
        notas = [await sessao.call_tool("caderno_ler_nota", {"nota": u})
                 for u in ("note_alheia", "note_outra_org", "note_lixeira", "note_nao_existe")]
        posts = [await sessao.call_tool("ler_post", {"post": u})
                 for u in ("discussion_alheio", "discussion_outra_org", "discussion_nao_existe")]
    for r in notas:
        assert r.is_error and texto(r) == "Nota não encontrada"
    for r in posts:
        assert r.is_error and texto(r) == "Post não encontrado"


# -- Posts --------------------------------------------------------------------


async def test_meus_posts_lista_so_os_meus_com_edicoes_restantes(aplicacao, db, org, other_org, regular_user):
    await adulto(db, regular_user, org)
    outra = await _outra_pessoa(db)
    a = await _espaco(db, org.id, "community_a", "Geral")
    b = await _espaco(db, org.id, "community_b", "Oração")
    c = await _espaco(db, other_org.id, "community_c", "De fora")
    await _post(db, a, regular_user.id, "discussion_1", "Primeiro", "um", edits=0, criado="2026-12-19 08:00:00")
    await _post(db, b, regular_user.id, "discussion_2", "Segundo", "dois", edits=2, criado="2026-12-20 08:00:00")
    await _post(db, a, outra.id, "discussion_3", "Alheio", "x")
    await _post(db, c, regular_user.id, "discussion_4", "Outra org", "x")

    token = await conectar(aplicacao, org, AMBAS)
    async with cliente_mcp(aplicacao, token) as sessao:
        todos = _lista(await sessao.call_tool("meus_posts", {}))
        so_b = _lista(await sessao.call_tool("meus_posts", {"espaco": "community_b"}))
        um = _lista(await sessao.call_tool("meus_posts", {"limite": 1}))
    # Data de criação (gravada em UTC, sem fuso) sai no horário de Brasília, com o fuso.
    assert todos == [
        {"post": "discussion_2", "titulo": "Segundo", "espaco": "Oração",
         "criado_em": "2026-12-20T05:00:00-03:00", "edicoes_restantes": 0,
         "url": "https://exemplo.test/community/b/discussion/2"},
        {"post": "discussion_1", "titulo": "Primeiro", "espaco": "Geral",
         "criado_em": "2026-12-19T05:00:00-03:00", "edicoes_restantes": 2,
         "url": "https://exemplo.test/community/a/discussion/1"},
    ]
    assert [p["post"] for p in so_b] == ["discussion_2"]
    assert [p["post"] for p in um] == ["discussion_2"]


async def test_meus_posts_limite_maximo_50(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    a = await _espaco(db, org.id, "community_a", "Geral")
    for i in range(55):
        await _post(db, a, regular_user.id, f"discussion_{i}", f"P{i}", "x", criado=f"2026-12-01 10:{i:02d}:00")
    token = await conectar(aplicacao, org, AMBAS)
    async with cliente_mcp(aplicacao, token) as sessao:
        padrao = _lista(await sessao.call_tool("meus_posts", {}))
        enorme = _lista(await sessao.call_tool("meus_posts", {"limite": 500}))
    assert len(padrao) == 20 and len(enorme) == 50


async def test_ler_post(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    a = await _espaco(db, org.id, "community_a", "Geral")
    await _post(db, a, regular_user.id, "discussion_1", "Meu post", "Texto do post", edits=1, fixado=True)
    r = await chamar(aplicacao, org, AMBAS, "ler_post", {"post": "discussion_1"})
    assert not r.is_error, texto(r)
    assert r.structured_content == {
        "post": "discussion_1", "titulo": "Meu post", "texto": "Texto do post\n", "espaco": "Geral",
        "edicoes_restantes": 1, "fixado": True, "url": "https://exemplo.test/community/a/discussion/1",
    }


async def test_meus_programados_so_metadados(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    outra = await _outra_pessoa(db)
    a = await _espaco(db, org.id, "community_a", "Geral")
    for uuid, autor, status, aviso in (
        ("scheduled_1", regular_user.id, "pendente", False),
        ("scheduled_2", regular_user.id, "publicado", False),
        ("scheduled_3", outra.id, "pendente", False),
        # Aviso só aparece para conexão com a área Avisos (a única que pode geri-lo).
        ("scheduled_4", regular_user.id, "pendente", True),
    ):
        db.add(ScheduledPost(
            scheduled_uuid=uuid, org_id=org.id, author_id=autor, community_id=a.id,
            publish_at="2099-12-22T12:00:00Z", title=f"Título {uuid}", content=_doc("segredo do rascunho"),
            label="Estudo", status=status, is_aviso=aviso, created_at=_agora(), updated_at=_agora(),
        ))
    await db.commit()
    r = await chamar(aplicacao, org, ["posts.meus"], "meus_programados")
    itens = _lista(r)
    assert itens == [{
        "programado": "scheduled_1", "titulo": "Título scheduled_1", "espaco": "Geral",
        "quando_local": "2099-12-22T09:00", "status": "pendente", "aviso": False, "origem": "texto",
    }]
    assert "segredo" not in texto(r)


async def test_area_errada_nao_devolve_dado(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_x", "Estudo", "conteudo-secreto")
    r = await chamar(aplicacao, org, ["posts.meus"], "caderno_buscar", {"texto": "conteudo-secreto"})
    assert r.is_error and "Ler o Caderno" in texto(r) and "conteudo-secreto" not in texto(r)
    r = await chamar(aplicacao, org, ["caderno.ler"], "meus_posts")
    assert r.is_error and "Ler e editar meus posts" in texto(r)


async def test_post_privado_e_caderno_fica_fora_de_posts_meus(aplicacao, db, org, regular_user):
    """Post privado é o Caderno (N30): ``posts.meus`` só vê os posts publicados."""
    await adulto(db, regular_user, org)
    a = await _espaco(db, org.id, "community_a", "Geral")
    privado = await _post(db, a, regular_user.id, "discussion_priv", "Privado", "segredo-do-caderno", edits=0)
    privado.visibility = "private"
    # Editado duas vezes quando era público, depois despublicado: também é Caderno.
    esgotado = await _post(db, a, regular_user.id, "discussion_desp", "Despublicado", "segredo-do-caderno", edits=2)
    esgotado.visibility = "private"
    publico = await _post(db, a, regular_user.id, "discussion_pub", "Público", "x", edits=1)
    db.add_all([privado, esgotado])
    await db.commit()

    token = await conectar(aplicacao, org, AMBAS)
    async with cliente_mcp(aplicacao, token) as sessao:
        lista = {p["post"]: p["edicoes_restantes"] for p in _lista(await sessao.call_tool("meus_posts", {}))}
        do_espaco = _lista(await sessao.call_tool("meus_posts", {"espaco": "community_a"}))
        lidos = [await sessao.call_tool("ler_post", {"post": u}) for u in ("discussion_priv", "discussion_desp")]
    assert lista == {publico.discussion_uuid: 1}
    assert [p["post"] for p in do_espaco] == [publico.discussion_uuid]
    for r in lidos:
        assert r.is_error and texto(r) == "Post não encontrado"
        assert "segredo-do-caderno" not in texto(r)


# -- relatório do conector (23/12/2026) ---------------------------------------

import json


def _par(texto, *marcas):
    no = {"type": "text", "text": texto}
    if marcas:
        no["marks"] = list(marcas)
    return {"type": "paragraph", "content": [no]}


_CONTEUDO_RELATORIO = json.dumps({"type": "doc", "content": [
    {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Leitura"}]},
    {"type": "blockquote", "content": [
        {"type": "blockquote", "content": [_par("— João 1:1 (NVI)")]},
        {"type": "paragraph"}, {"type": "paragraph"}, _par("— Isaías 43:9-13 (NVI)"),
    ]},
    {"type": "blockquote", "content": [_par("No princípio era o Verbo"), _par("— João 1:1 (BLIVRE)")]},
    {"type": "paragraph"}, {"type": "paragraph"}, {"type": "paragraph"},
    {"type": "heading", "attrs": {"level": 3}},
    {"type": "paragraph", "content": [
        {"type": "text", "text": "Desejem o "},
        {"type": "text", "text": "leite espiritual puro ", "marks": [{"type": "italic"}]},
        {"type": "text", "text": "e a "},
        {"type": "text", "text": "graça", "marks": [{"type": "highlight", "attrs": {"cor": "verde"}}]},
        {"type": "text", "text": " e a "},
        {"type": "text", "text": "fé", "marks": [{"type": "highlight", "attrs": {"cor": "azul"}}]},
    ]},
]}, ensure_ascii=False)

_MARKDOWN_RELATORIO = (
    "## Leitura\n\n"
    "> — João 1:1 (NVI)\n\n"
    "> — Isaías 43:9-13 (NVI)\n\n"
    "> No princípio era o Verbo\n>\n> — João 1:1 (BLIVRE)\n\n"
    'Desejem o *leite espiritual puro* e a <mark data-cor="verde">graça</mark> e a '
    '<mark data-cor="azul">fé</mark>\n'
)


async def test_ler_nota_e_tcd_com_markdown_limpo_e_citacoes_ao_vivo(aplicacao, db, org, regular_user):
    """Versão licenciada (NVI) guarda só a referência: o texto não existe no conteúdo salvo.
    A resposta diz quais citações o app mostra ao vivo, em vez de parecer que o texto sumiu."""
    await adulto(db, regular_user, org)
    for uuid, kind, tcd in (("note_rel", "note", None), ("note_rel_tcd", "tcd", "2026-12-21")):
        db.add(Note(
            note_uuid=uuid, user_id=regular_user.id, org_id=org.id, title="Estudo", content_json=_CONTEUDO_RELATORIO,
            content_text="x", kind=kind, tcd_date=tcd, created_at="2026-12-21T10:00:00Z",
            updated_at="2026-12-21T10:00:00Z", created_day="2026-12-21", day="2026-12-21",
        ))
    await db.commit()
    token = await conectar(aplicacao, org, AMBAS)
    async with cliente_mcp(aplicacao, token) as sessao:
        nota = await sessao.call_tool("caderno_ler_nota", {"nota": "note_rel"})
        tcd = await sessao.call_tool("caderno_tempo_com_deus", {"data": "2026-12-21"})
    for r in (nota, tcd):
        assert not r.is_error, texto(r)
        assert r.structured_content["texto"] == _MARKDOWN_RELATORIO
        assert r.structured_content["citacoes_ao_vivo"] == ["João 1:1 (NVI)", "Isaías 43:9-13 (NVI)"]


async def test_ler_post_com_citacao_ao_vivo(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    a = await _espaco(db, org.id, "community_a", "Geral")
    post = await _post(db, a, regular_user.id, "discussion_1", "Meu post", "x")
    post.content = json.dumps({"type": "doc", "content": [
        {"type": "blockquote", "content": [_par("— Mateus 5:3 (NVI)")]},
    ]}, ensure_ascii=False)
    db.add(post)
    await db.commit()
    r = await chamar(aplicacao, org, AMBAS, "ler_post", {"post": "discussion_1"})
    assert r.structured_content["texto"] == "> — Mateus 5:3 (NVI)\n"
    assert r.structured_content["citacoes_ao_vivo"] == ["Mateus 5:3 (NVI)"]


async def test_nota_sem_titulo_ganha_titulo_provisorio(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_vazia", "", "Leitura do dia", dia="2026-12-22")
    token = await conectar(aplicacao, org, AMBAS)
    async with cliente_mcp(aplicacao, token) as sessao:
        lida = await sessao.call_tool("caderno_ler_nota", {"nota": "note_vazia"})
        do_dia = _lista(await sessao.call_tool("caderno_notas_do_dia", {"data": "2026-12-22"}))
        achadas = _lista(await sessao.call_tool("caderno_buscar", {"texto": "Leitura"}))
    assert lida.structured_content["titulo"] == "Sem título (22/12/2026)"
    assert lida.structured_content["sem_titulo"] is True
    assert do_dia == [{"nota": "note_vazia", "titulo": "Sem título (22/12/2026)", "tipo": "note", "sem_titulo": True}]
    assert achadas[0]["titulo"] == "Sem título (22/12/2026)" and achadas[0]["sem_titulo"] is True


async def test_criado_em_com_microssegundos_vira_iso_de_brasilia(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    a = await _espaco(db, org.id, "community_a", "Geral")
    await _post(db, a, regular_user.id, "discussion_1", "P", "x", criado="2026-12-23 09:02:51.881607")
    itens = _lista(await chamar(aplicacao, org, AMBAS, "meus_posts"))
    assert itens[0]["criado_em"] == "2026-12-23T06:02:51-03:00"


async def test_tcd_e_notas_do_dia_de_outra_pessoa_nao_aparecem(aplicacao, db, org, regular_user):
    """Ler dados de outra pessoa pelo MCP é recusado (complementa
    ``test_nota_e_post_de_outra_pessoa_dao_nao_encontrado`` e ``test_buscar_so_acha_notas_da_propria_pessoa``)."""
    await adulto(db, regular_user, org)
    outra = await _outra_pessoa(db)
    await _nota(db, outra.id, org.id, "note_tcd_alheio", "TCD alheio", "segredo-alheio", kind="tcd", tcd="2026-12-21")
    await _nota(db, outra.id, org.id, "note_alheia", "Alheia", "segredo-alheio")
    a = await _espaco(db, org.id, "community_a", "Geral")
    await _post(db, a, outra.id, "discussion_alheio", "Alheio", "segredo-alheio")
    token = await conectar(aplicacao, org, AMBAS)
    async with cliente_mcp(aplicacao, token) as sessao:
        tcd = await sessao.call_tool("caderno_tempo_com_deus", {"data": "2026-12-21"})
        do_dia = await sessao.call_tool("caderno_notas_do_dia", {"data": "2026-12-21"})
        lida = await sessao.call_tool("caderno_ler_nota", {"nota": "note_tcd_alheio"})
        posts = await sessao.call_tool("meus_posts", {})
    assert tcd.structured_content == {"encontrado": False}
    assert _lista(do_dia) == []
    assert lida.is_error and texto(lida) == "Nota não encontrada"
    assert _lista(posts) == []
    for r in (tcd, do_dia, lida, posts):
        assert "segredo-alheio" not in texto(r)
