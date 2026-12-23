// node --test tests/entrada-visitante.test.mjs
// Porta curta do visitante (spec §7): P&B, sem cursos nem landing antiga.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'

const ler = (p) => readFileSync(new URL(`../${p}`, import.meta.url), 'utf8')
const PAGINA = 'app/orgs/[orgslug]/(withmenu)/page.tsx'
const ENTRADA = 'components/Discipulei/Entrada/EntradaVisitante.tsx'

test('sem sessão a home não renderiza HomeClient', () => {
  const fonte = ler(PAGINA)
  const inicio = fonte.indexOf('if (session) return')
  assert.ok(inicio > 0, 'ramo com sessão não encontrado')
  const semSessao = fonte.slice(fonte.indexOf('\n', inicio))
  assert.ok(semSessao.includes('<EntradaVisitante'))
  assert.ok(!semSessao.includes('HomeClient '))
  assert.ok(!semSessao.includes('<HomeClient'))
})

test('a entrada é P&B e não repete o convite no fim', () => {
  const fonte = ler(ENTRADA)
  for (const proibido of ['amber', 'yellow', '#ddb46a', 'gradient', 'entrada-convite']) {
    assert.ok(!fonte.includes(proibido), `não pode conter ${proibido}`)
  }
  assert.ok(fonte.includes('grayscale'))
  assert.ok(fonte.includes('/discipulei/entrada'))
  assert.ok(!/cor=\{area\.cor\}/.test(fonte), 'área sem foto usa capa neutra')
})

test('as fotos existem e o proxy não as reescreve', () => {
  assert.ok(existsSync(new URL('../public/discipulei/entrada.jpg', import.meta.url)))
  assert.ok(existsSync(new URL('../public/discipulei/entrada-celular.jpg', import.meta.url)))
  // Subpasta de /public: sem a exclusão no matcher, vira /orgs/<slug>/… (404).
  assert.ok(ler('proxy.ts').includes('|discipulei/|'))
})

test('textos nos quatro idiomas, sem o convite antigo', () => {
  for (const l of ['pt', 'en', 'es', 'ar']) {
    const { entrada } = JSON.parse(ler(`locales/${l}.json`))
    for (const chave of [
      'rotulo', 'titulo', 'titulo_destaque', 'descricao', 'entrar', 'criar_conta',
      'areas_titulo', 'areas_descricao', 'trilha_titulo', 'trilha_texto', 'trilha_link',
    ]) {
      assert.ok(entrada?.[chave], `${l}: falta entrada.${chave}`)
    }
    assert.ok(entrada.titulo.includes('{{destaque}}'), `${l}: título sem {{destaque}}`)
    assert.equal(entrada.convite_fim, undefined, `${l}: chave morta`)
  }
})
