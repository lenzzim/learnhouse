import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  AREAS,
  areasVisiveis,
  podeEnviar,
  enderecoMcp,
  urlLoginComRetorno,
  rotuloDoEstado,
  destinoSeguro,
  estaLigado,
} from '../lib/discipulei/assistentes.ts'

const TODOS = ['caderno.ler', 'posts.meus', 'posts.publicar', 'avisos.publicar']

test('as quatro áreas, na ordem e com as chaves do plano', () => {
  assert.deepEqual(
    AREAS.map((a) => [a.escopo, a.chave]),
    [
      ['caderno.ler', 'assistentes.area.caderno'],
      ['posts.meus', 'assistentes.area.meus_posts'],
      ['posts.publicar', 'assistentes.area.publicar'],
      ['avisos.publicar', 'assistentes.area.avisos'],
    ]
  )
})

test('sem avisos.publicar entre os oferecidos, a área de avisos some', () => {
  const visiveis = areasVisiveis(['caderno.ler', 'posts.meus', 'posts.publicar'])
  assert.equal(visiveis.some((a) => a.escopo === 'avisos.publicar'), false)
  assert.equal(visiveis.length, 3)
})

test('líder vê as quatro áreas', () => {
  assert.equal(areasVisiveis(TODOS).length, 4)
})

test('escopo desconhecido que o servidor mandar não vira área', () => {
  assert.deepEqual(areasVisiveis(['posts.meus', 'admin.tudo']).map((a) => a.escopo), ['posts.meus'])
})

test('lista vazia não mostra nada', () => {
  assert.deepEqual(areasVisiveis([]), [])
})

test('podeEnviar exige ao menos uma área marcada', () => {
  assert.equal(podeEnviar([]), false)
  assert.equal(podeEnviar(['posts.meus']), true)
  assert.equal(podeEnviar(['posts.meus', 'caderno.ler']), true)
})

test('endereço da MCP é a origem sem barra final + /api/v1/mcp', () => {
  assert.equal(enderecoMcp('https://app.exemplo.test'), 'https://app.exemplo.test/api/v1/mcp')
  assert.equal(enderecoMcp('https://app.exemplo.test/'), 'https://app.exemplo.test/api/v1/mcp')
})

test('login com retorno volta para a mesma URL do pedido', () => {
  const url = urlLoginComRetorno('/assistentes/conectar', '?pedido=abc_123')
  assert.equal(url, '/login?redirect=' + encodeURIComponent('/assistentes/conectar?pedido=abc_123'))
  const volta = new URL(url, 'https://x.exemplo.test').searchParams.get('redirect')
  assert.equal(volta, '/assistentes/conectar?pedido=abc_123')
})

test('estado da conexão: ativa ou desconectada', () => {
  assert.equal(rotuloDoEstado(true), 'assistentes.estado.ativa')
  assert.equal(rotuloDoEstado(false), 'assistentes.estado.desconectada')
})

// Chaves de i18n: pt é a fonte; en e es têm exatamente as mesmas.
function achatar(obj, prefixo = '') {
  const saida = []
  for (const [k, v] of Object.entries(obj)) {
    const caminho = prefixo ? `${prefixo}.${k}` : k
    if (v && typeof v === 'object') saida.push(...achatar(v, caminho))
    else saida.push([caminho, v])
  }
  return saida
}

function carregar(lang) {
  return JSON.parse(readFileSync(new URL(`../locales/${lang}.json`, import.meta.url), 'utf8'))
}

const pt = Object.fromEntries(achatar(carregar('pt').assistentes ?? {}, 'assistentes'))

test('pt tem o bloco assistentes', () => {
  assert.ok(Object.keys(pt).length > 10)
})

for (const lang of ['pt', 'en', 'es']) {
  test(`todas as chaves assistentes.* existem em ${lang}`, () => {
    const json = Object.fromEntries(achatar(carregar(lang).assistentes ?? {}, 'assistentes'))
    for (const chave of Object.keys(pt)) {
      assert.equal(typeof json[chave], 'string', `${lang}: falta ${chave}`)
      assert.ok(json[chave].length > 0, `${lang}: vazio ${chave}`)
    }
    assert.deepEqual(Object.keys(json).sort(), Object.keys(pt).sort(), `${lang}: chaves diferentes de pt`)
  })
}

test('toda chave assistentes.* usada no código existe em pt', () => {
  const arquivos = [
    '../components/Discipulei/Assistentes/Conectar.tsx',
    '../components/Discipulei/Assistentes/Conectados.tsx',
    '../lib/discipulei/assistentes.ts',
    '../components/Discipulei/Navegacao/MenuAvatar.tsx',
  ]
  const usadas = new Set()
  for (const a of arquivos) {
    const src = readFileSync(new URL(a, import.meta.url), 'utf8')
    for (const m of src.matchAll(/['"`](assistentes\.[a-z_.]+)['"`]/g)) usadas.add(m[1])
  }
  assert.ok(usadas.size > 10)
  for (const chave of usadas) assert.ok(chave in pt, `chave usada e ausente em pt: ${chave}`)
})

test('nome do assistente nunca é renderizado como HTML', () => {
  for (const a of ['Conectar', 'Conectados']) {
    const src = readFileSync(new URL(`../components/Discipulei/Assistentes/${a}.tsx`, import.meta.url), 'utf8')
    assert.equal(/dangerouslySetInnerHTML/.test(src), false, `${a} usa dangerouslySetInnerHTML`)
  }
})

test('destinoSeguro: https só no host mostrado ao usuário', () => {
  assert.equal(destinoSeguro('https://cliente.exemplo.test/cb?code=1', 'cliente.exemplo.test'), 'https://cliente.exemplo.test/cb?code=1')
  assert.equal(destinoSeguro('https://outro.exemplo.test/cb', 'cliente.exemplo.test'), null)
  assert.equal(destinoSeguro('http://cliente.exemplo.test/cb', 'cliente.exemplo.test'), null)
  assert.equal(destinoSeguro('http://localhost:8080/cb?code=1', 'localhost'), 'http://localhost:8080/cb?code=1')
})

test('destinoSeguro: esquema privado de domínio invertido', () => {
  assert.equal(destinoSeguro('com.claude.app:/callback?code=1', 'com.claude.app'), 'com.claude.app:/callback?code=1')
  assert.equal(destinoSeguro('meuapp:/cb', ''), null)
  assert.equal(destinoSeguro('http://[::1]:9000/cb', '::1'), 'http://[::1]:9000/cb')
})

test('destinoSeguro: nunca javascript:, data: e afins, com truques', () => {
  const ruins = [
    'javascript:alert(1)//?error=access_denied',
    ' javascript:alert(1)',
    'java\tscript:alert(1)',
    'java\nscript:alert(1)',
    'JAVASCRIPT:alert(1)',
    '\u0000javascript:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'DaTa:text/html,x',
    'vbscript:msgbox(1)',
    'file:///etc/passwd',
    'blob:https://cliente.exemplo.test/abc',
    'about:blank',
    '',
    'not a url',
    '//cliente.exemplo.test/cb',
    '/relativo',
  ]
  for (const u of ruins) {
    assert.equal(destinoSeguro(u, 'cliente.exemplo.test'), null, JSON.stringify(u))
    assert.equal(destinoSeguro(u, ''), null, JSON.stringify(u))
  }
})

test('Conectar só navega por destinoSeguro', () => {
  const src = readFileSync(new URL('../components/Discipulei/Assistentes/Conectar.tsx', import.meta.url), 'utf8')
  assert.ok(src.includes('destinoSeguro(r.redirect_url'))
  assert.equal(/location\.(assign|replace|href)[^\n]*redirect_url/.test(src), false)
  assert.equal(/location\s*=\s*r\./.test(src), false)
})

test('estaLigado: só {ligado: true} liga a função', () => {
  assert.equal(estaLigado({ ligado: true }), true)
  for (const v of [undefined, null, {}, { ligado: false }, { ligado: 'true' }, { ligado: 1 }, 'ligado', true]) {
    assert.equal(estaLigado(v), false, JSON.stringify(v))
  }
})

test('desligado: menu esconde a entrada e as telas dizem indisponível', () => {
  assert.equal(typeof pt['assistentes.indisponivel'], 'string')
  const menu = readFileSync(new URL('../components/Discipulei/Navegacao/MenuAvatar.tsx', import.meta.url), 'utf8')
  assert.ok(menu.includes('useAssistentesLigados()'), 'MenuAvatar não consulta o estado')
  assert.ok(/assistentesLigados\s*&&\s*\(\s*<DropdownMenuItem[^]*?ROTA_ASSISTENTES/.test(menu), 'entrada não depende do estado')
  for (const a of ['Conectar', 'Conectados']) {
    const src = readFileSync(new URL(`../components/Discipulei/Assistentes/${a}.tsx`, import.meta.url), 'utf8')
    assert.ok(src.includes('useAssistentesLigados()'), `${a} não consulta o estado`)
    assert.ok(src.includes("t('assistentes.indisponivel')"), `${a} não mostra indisponível`)
  }
})
