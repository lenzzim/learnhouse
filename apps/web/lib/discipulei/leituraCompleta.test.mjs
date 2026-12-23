// node --test lib/discipulei/leituraCompleta.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mensagemDoErro, mencoesComoTexto, lerConteudoCompartilhado, modoDoPost, opcaoLeitura } from './leituraCompleta.ts'

test('mensagemDoErro: os dois códigos da API dão chaves de texto distintas', () => {
  const a = mensagemDoErro('AUTOR_NAO_ADULTO')
  const b = mensagemDoErro('POST_NAO_COMPARTILHAVEL')
  assert.notEqual(a, b)
  assert.match(a, /^compartilhar\./)
  assert.match(b, /^compartilhar\./)
})

test('mensagemDoErro: aceita o corpo {detail} e cai numa chave genérica', () => {
  assert.equal(mensagemDoErro({ detail: 'AUTOR_NAO_ADULTO' }), mensagemDoErro('AUTOR_NAO_ADULTO'))
  const generica = mensagemDoErro('OUTRA_COISA')
  assert.notEqual(generica, mensagemDoErro('AUTOR_NAO_ADULTO'))
  assert.equal(mensagemDoErro(undefined), generica)
  assert.equal(mensagemDoErro(null), generica)
})

test('mencoesComoTexto: menção vira o nome visível, sem link', () => {
  const doc = {
    type: 'doc',
    content: [
      {
        type: 'paragraph',
        content: [
          { type: 'text', text: 'Oi ' },
          { type: 'mention', attrs: { id: 'maria', label: 'Maria Silva' } },
          { type: 'text', text: ' e ' },
          { type: 'mention', attrs: { id: 'joao' } },
        ],
      },
    ],
  }
  const saida = mencoesComoTexto(doc)
  const p = saida.content[0].content
  assert.deepEqual(p[1], { type: 'text', text: 'Maria Silva' })
  assert.deepEqual(p[3], { type: 'text', text: '@joao' })
  assert.ok(!JSON.stringify(saida).includes('"link"'))
  assert.ok(!JSON.stringify(saida).includes('mention'))
})

test('mencoesComoTexto: não muda o original e deixa o resto intacto', () => {
  const doc = { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'mention', attrs: { id: '@ana' } }] }] }
  const copia = JSON.parse(JSON.stringify(doc))
  const saida = mencoesComoTexto(doc)
  assert.deepEqual(doc, copia)
  assert.deepEqual(saida.content[0].content[0], { type: 'text', text: '@ana' })
  const simples = { type: 'doc', content: [{ type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'T' }] }] }
  assert.deepEqual(mencoesComoTexto(simples), simples)
})

test('mencoesComoTexto: menção sem nome nenhum some em vez de quebrar', () => {
  const doc = { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'mention', attrs: {} }] }] }
  assert.deepEqual(mencoesComoTexto(doc).content[0].content, [])
})

test('lerConteudoCompartilhado: JSON salvo vira documento sem menções; texto antigo fica texto', () => {
  const json = JSON.stringify({ type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'mention', attrs: { id: 'ana' } }] }] })
  const doc = lerConteudoCompartilhado(json)
  assert.equal(doc.type, 'doc')
  assert.deepEqual(doc.content[0].content[0], { type: 'text', text: '@ana' })
  assert.equal(lerConteudoCompartilhado('texto antigo'), 'texto antigo')
  assert.equal(lerConteudoCompartilhado(''), null)
  assert.equal(lerConteudoCompartilhado(null), null)
  assert.equal(lerConteudoCompartilhado(undefined), null)
})

test('modoDoPost: decide por leitura_completa e content, nunca por truncated', () => {
  assert.equal(modoDoPost({ leitura_completa: true, content: '{}', truncated: true }), 'completo')
  assert.equal(modoDoPost({ leitura_completa: true, content: null, truncated: false }), 'previa')
  assert.equal(modoDoPost({ leitura_completa: false, content: '{}', truncated: false }), 'previa')
  assert.equal(modoDoPost({ truncated: false }), 'previa')
})

test('opcaoLeitura: autor menor não vê a opção, vê o motivo (§10.5)', () => {
  assert.deepEqual(opcaoLeitura({ leitura_completa: false, leitura_completa_bloqueio: null }), {
    mostrarOpcao: true,
    motivo: null,
  })
  assert.deepEqual(opcaoLeitura({ leitura_completa: false }), { mostrarOpcao: true, motivo: null })
  assert.deepEqual(opcaoLeitura({ leitura_completa: false, leitura_completa_bloqueio: 'AUTOR_NAO_ADULTO' }), {
    mostrarOpcao: false,
    motivo: mensagemDoErro('AUTOR_NAO_ADULTO'),
  })
})

test('opcaoLeitura: ligada e bloqueada continua desligável (desligar sempre funciona)', () => {
  assert.deepEqual(opcaoLeitura({ leitura_completa: true, leitura_completa_bloqueio: 'AUTOR_NAO_ADULTO' }), {
    mostrarOpcao: true,
    motivo: mensagemDoErro('AUTOR_NAO_ADULTO'),
  })
})
