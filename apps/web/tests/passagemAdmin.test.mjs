import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')
const PAINEL = 'components/Dashboard/Pages/Community/ComunidadeConfigOrg.tsx'

test('painel: escolhe o espaço, assina e remove a assinatura', () => {
  const fonte = ler(PAINEL)
  assert.match(fonte, /<select id="cfg-passagem-espaco"/)
  assert.match(fonte, /passagem_community_uuid: passagem/)
  assert.match(fonte, /enviar\(\{ passagem_author_self: true \}\)/)
  assert.match(fonte, /enviar\(\{ passagem_author_self: false \}\)/)
  assert.match(ler('app/orgs/[orgslug]/dash/communities/client.tsx'), /<ComunidadeConfigOrg orgId=\{org_id\} espacos=\{communities\}/)
})

test('chaves da passagem nos quatro idiomas, com árabe em árabe', () => {
  const chaves = ['titulo', 'espaco', 'nenhum', 'autor', 'assinar', 'remover', 'sem_autor', 'ajuda']
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const { admin_comunidade } = JSON.parse(ler(`locales/${idioma}.json`))
    for (const chave of chaves) {
      const texto = admin_comunidade[`passagem_${chave}`]
      assert.ok(texto, `${idioma}.passagem_${chave}`)
      if (idioma === 'ar') assert.match(texto, /[\u0600-\u06FF]/, chave)
    }
  }
})
