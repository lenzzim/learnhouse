// Testes do redesenho depois da composição do teclado (Android).
// Rodar (a partir de apps/web):  node --test lib/editor/redesenhoAposComposicao.test.mjs
//
// É .mjs (e não .ts) de propósito, como os demais testes de apps/web: o import
// com extensão ".ts" (exigido pelo Node) é erro de tipo no `next build`.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { Schema } from '@tiptap/pm/model'
import { EditorState } from '@tiptap/pm/state'
import {
  chaveRedesenho,
  pluginRedesenhoAposComposicao,
  redesenharSePronto,
} from './redesenhoAposComposicao.ts'

const schema = new Schema({
  nodes: {
    doc: { content: 'block+' },
    paragraph: { group: 'block', content: 'text*' },
    bulletList: { group: 'block', content: 'listItem+' },
    listItem: { content: 'paragraph+' },
    text: {},
  },
})

const p = (t) => schema.node('paragraph', null, t ? [schema.text(t)] : [])

function estado(blocos) {
  return EditorState.create({
    schema,
    doc: schema.node('doc', null, blocos),
    plugins: [pluginRedesenhoAposComposicao()],
  })
}

/** decorações do plugin como [de, ate, geração] */
function decos(st) {
  return chaveRedesenho
    .getState(st)
    .decos.find()
    .map((d) => [d.from, d.to, d.spec.geracao])
}

/** posição logo depois do texto `t` no documento */
function depoisDe(st, t) {
  let achou = -1
  st.doc.descendants((n, pos) => {
    if (achou < 0 && n.isText && n.text.includes(t)) achou = pos + n.text.indexOf(t) + t.length
  })
  assert.ok(achou >= 0, `texto ${t} não encontrado`)
  return achou
}

function pedirRedesenho(st) {
  return st.apply(st.tr.setMeta(chaveRedesenho, { redesenhar: true }))
}

test('sem pedido de redesenho não há decoração', () => {
  let st = estado([p('Marcos 6:'), p('outro')])
  st = st.apply(st.tr.insertText('10', depoisDe(st, 'Marcos 6:')))
  assert.deepEqual(decos(st), [])
})

test('redesenha o parágrafo da última edição, não o do cursor', () => {
  let st = estado([p('abc'), p('Marcos 6:'), p('fim')])
  st = st.apply(st.tr.insertText('10', depoisDe(st, 'Marcos 6:')))
  // o cursor vai para outro parágrafo antes de a composição terminar
  st = st.apply(st.tr.setSelection(st.selection.constructor.near(st.doc.resolve(2))))
  st = pedirRedesenho(st)
  // decoração INLINE sobre todo o texto do 2º parágrafo: muda o desenho do
  // próprio texto (uma decoração de nó deixava o ProseMirror reaproveitar o
  // texto, e o link desfeito pelo Chrome no Android não voltava)
  const segundo = st.doc.child(0).nodeSize // início do 2º parágrafo
  const fim = segundo + st.doc.child(1).nodeSize
  assert.deepEqual(decos(st), [[segundo + 1, fim - 1, 1]])
  assert.equal(chaveRedesenho.getState(st).decos.find()[0].inline, true)
})

test('cada pedido gera decoração diferente (força o desenho de novo)', () => {
  let st = estado([p('Marcos 6:')])
  st = st.apply(st.tr.insertText('1', depoisDe(st, 'Marcos 6:')))
  st = pedirRedesenho(st)
  const primeira = chaveRedesenho.getState(st).decos.find()[0]
  st = st.apply(st.tr.insertText('0', depoisDe(st, 'Marcos 6:1')))
  st = pedirRedesenho(st)
  const segunda = chaveRedesenho.getState(st).decos.find()[0]
  assert.equal(segunda.spec.geracao, 2)
  assert.equal(primeira.eq(segunda), false)
})

test('a decoração acompanha edições em outros parágrafos', () => {
  let st = estado([p('abc'), p('Jo 3:')])
  st = st.apply(st.tr.insertText('16', depoisDe(st, 'Jo 3:')))
  st = pedirRedesenho(st)
  st = st.apply(st.tr.insertText('xyz', 1)) // antes, no 1º parágrafo
  const inicio = st.doc.child(0).nodeSize
  assert.deepEqual(decos(st), [[inicio + 1, inicio + st.doc.child(1).nodeSize - 1, 1]])
})

test('dentro de lista decora o parágrafo do item', () => {
  let st = estado([schema.node('bulletList', null, [schema.node('listItem', null, [p('Sl 23:')])])])
  st = st.apply(st.tr.insertText('1', depoisDe(st, 'Sl 23:')))
  st = pedirRedesenho(st)
  // doc > bulletList(0) > listItem(1) > paragraph(2): o texto começa em 3
  const [[de, ate]] = decos(st)
  assert.equal(st.doc.nodeAt(2).type.name, 'paragraph')
  assert.equal(de, 3)
  assert.equal(ate, 2 + st.doc.nodeAt(2).nodeSize - 1)
})

test('parágrafo vazio não ganha decoração', () => {
  let st = estado([p('x')])
  st = st.apply(st.tr.delete(1, 2))
  st = pedirRedesenho(st)
  assert.deepEqual(decos(st), [])
})

test('sem edição anterior o pedido não decora nada', () => {
  let st = estado([p('Marcos 6:10')])
  st = pedirRedesenho(st)
  assert.deepEqual(decos(st), [])
})

test('não redesenha enquanto o teclado compõe, nem com o editor destruído', () => {
  let despachos = 0
  const base = estado([p('x')])
  const visao = (extra) => ({ state: base, dispatch: () => despachos++, composing: false, isDestroyed: false, ...extra })
  redesenharSePronto(visao({ composing: true }))
  redesenharSePronto(visao({ isDestroyed: true }))
  assert.equal(despachos, 0)
  let tr = null
  redesenharSePronto({ ...visao({}), dispatch: (t) => { tr = t } })
  assert.deepEqual(tr.getMeta(chaveRedesenho), { redesenhar: true })
  assert.equal(tr.getMeta('addToHistory'), false)
})
